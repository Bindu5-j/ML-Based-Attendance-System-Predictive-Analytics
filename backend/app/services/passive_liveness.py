"""Passive multi-frame face presentation-attack detection."""
from __future__ import annotations

import itertools
import logging
import threading
import time
from pathlib import Path

import cv2
import numpy as np

from ..config import settings
from .face_engine import FaceEngine

log = logging.getLogger(__name__)

FRAME_COUNT = 5
MAX_TRACKED_FACES = 4
LIVE_CLASS_INDEX = 1
SPOOF_THRESHOLD = 0.90
MAX_SCORE_SPREAD = 0.25


class LivenessUnavailable(Exception):
    pass


class PassiveLiveness:
    model_name = "MiniFASNetV2"

    def __init__(self, model_path: str | Path | None = None):
        self.model_path = Path(model_path or settings.LIVENESS_MODEL_PATH)
        self.live_threshold = settings.LIVENESS_LIVE_THRESHOLD
        self.timeout_seconds = settings.LIVENESS_TIMEOUT_SECONDS
        self._session = None
        self._input_name = None
        self._output_name = None
        self._error = None
        self._lock = threading.Lock()
        if not 0.5 <= self.live_threshold < 1:
            self._error = "LIVENESS_LIVE_THRESHOLD must be at least 0.5 and less than 1"
            log.error("Passive liveness unavailable: invalid live threshold")
            return
        if self.timeout_seconds <= 0:
            self._error = "LIVENESS_TIMEOUT_SECONDS must be greater than zero"
            log.error("Passive liveness unavailable: invalid timeout")
            return
        self._load()

    def _load(self) -> None:
        if not self.model_path.is_file():
            self._error = f"Model file is missing: {self.model_path}"
            log.error("Passive liveness unavailable: model file is missing")
            return
        try:
            import onnxruntime as ort

            options = ort.SessionOptions()
            options.intra_op_num_threads = 2
            session = ort.InferenceSession(
                str(self.model_path),
                sess_options=options,
                providers=["CPUExecutionProvider"],
            )
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            self._error = f"Model could not be loaded: {exc}"
            log.error("Passive liveness unavailable: model initialization failed")
            return

        inputs = session.get_inputs()
        outputs = session.get_outputs()
        if (len(inputs) != 1 or len(outputs) != 1 or
                inputs[0].shape != [1, 3, 80, 80] or outputs[0].shape != [1, 3]):
            self._error = "Model has an unsupported input or output shape"
            log.error("Passive liveness unavailable: unsupported model shape")
            return
        self._session = session
        self._input_name = inputs[0].name
        self._output_name = outputs[0].name

    @property
    def available(self) -> bool:
        return self._session is not None and self._error is None

    @property
    def status(self) -> str:
        return "available" if self.available else (self._error or "not loaded")

    def require(self) -> None:
        if not self.available:
            raise LivenessUnavailable(
                "Passive liveness is unavailable: " + self.status +
                ". Run backend/scripts/download_liveness_model.ps1 and restart the server."
            )

    def _predict(self, image: np.ndarray, box: list[int]) -> tuple[float, float]:
        h, w = image.shape[:2]
        x, y, box_w, box_h = box
        if box_w <= 0 or box_h <= 0:
            raise LivenessUnavailable("Invalid face region")
        scale = min((h - 1) / box_h, (w - 1) / box_w, 2.7)
        crop_w, crop_h = box_w * scale, box_h * scale
        cx, cy = x + box_w / 2, y + box_h / 2
        x1, y1 = max(0, int(cx - crop_w / 2)), max(0, int(cy - crop_h / 2))
        x2, y2 = min(w - 1, int(cx + crop_w / 2)), min(h - 1, int(cy + crop_h / 2))
        crop = image[y1:y2 + 1, x1:x2 + 1]
        if crop.size == 0:
            raise LivenessUnavailable("Face region could not be cropped")
        crop = cv2.resize(crop, (80, 80)).astype(np.float32)
        tensor = np.expand_dims(np.transpose(crop, (2, 0, 1)), axis=0)
        try:
            with self._lock:
                logits = self._session.run(
                    [self._output_name], {self._input_name: tensor}
                )[0]
        except (RuntimeError, ValueError, OSError) as exc:
            raise LivenessUnavailable("Liveness model inference failed") from exc
        if logits.shape != (1, 3) or not np.isfinite(logits).all():
            raise LivenessUnavailable("Model returned an invalid score")
        logits = logits[0] - np.max(logits[0])
        probs = np.exp(logits)
        probs /= probs.sum()
        return float(probs[LIVE_CLASS_INDEX]), float(max(probs[0], probs[2]))

    @staticmethod
    def _track_faces(detections: list[list[dict]]) -> list[list[int]] | None:
        counts = [len(faces) for faces in detections]
        if not counts or len(set(counts)) != 1 or counts[0] == 0 or counts[0] > MAX_TRACKED_FACES:
            return None

        count = counts[0]
        tracks = [[i] for i in range(count)]
        track_ids_by_current_index = list(range(count))
        for frame_index in range(1, len(detections)):
            previous = detections[frame_index - 1]
            current = detections[frame_index]
            candidates = []
            for permutation in itertools.permutations(range(count)):
                distances = []
                for prev_index, curr_index in enumerate(permutation):
                    px, py, pw, ph = previous[prev_index]["box"]
                    cx, cy, _, _ = current[curr_index]["box"]
                    scale = max(pw, ph, 1)
                    distances.append((((px + pw / 2) - (cx + current[curr_index]["box"][2] / 2)) ** 2 +
                                      ((py + ph / 2) - (cy + current[curr_index]["box"][3] / 2)) ** 2) ** 0.5 / scale)
                candidates.append((sum(distances), permutation, max(distances)))
            candidates.sort(key=lambda item: item[0])
            if candidates[0][2] > 0.75:
                return None
            if len(candidates) > 1 and candidates[1][0] - candidates[0][0] < 0.10:
                return None
            next_track_ids = [None] * count
            for prev_index, curr_index in enumerate(candidates[0][1]):
                track_id = track_ids_by_current_index[prev_index]
                tracks[track_id].append(curr_index)
                next_track_ids[curr_index] = track_id
            track_ids_by_current_index = next_track_ids
        return tracks

    def verify(
        self,
        frames: list[np.ndarray],
        face_engine: FaceEngine,
        min_face_size: int = 60,
    ) -> list[dict]:
        self.require()
        if len(frames) != FRAME_COUNT:
            raise ValueError(f"Exactly {FRAME_COUNT} frames are required")

        detections = [
            face_engine.detect_faces(frame, min_face_size=min_face_size)
            for frame in frames
        ]
        final = detections[-1]
        if not final:
            return []

        tracks = self._track_faces(detections)
        if tracks is None:
            return [
                {"box": face["box"], "verdict": "uncertain", "reason": "Face tracking was not stable"}
                for face in final
            ]

        started = time.monotonic()
        results = []
        for track in tracks:
            boxes = [detections[i][track[i]] for i in range(len(frames))]
            quality_problem = next((face["problem"] for face in boxes if face["problem"]), None)
            if quality_problem:
                results.append({
                    "box": boxes[-1]["box"], "verdict": "low_quality", "reason": quality_problem,
                })
                continue

            live_scores, spoof_scores = [], []
            for frame, face in zip(frames, boxes):
                live_score, spoof_score = self._predict(frame, face["box"])
                live_scores.append(live_score)
                spoof_scores.append(spoof_score)
                if time.monotonic() - started > self.timeout_seconds:
                    return [
                        {"box": item["box"], "verdict": "uncertain", "reason": "Liveness timed out"}
                        for item in final
                    ]

            live_count = sum(score >= self.live_threshold for score in live_scores)
            if (live_count >= 4 and float(np.median(live_scores)) >= self.live_threshold and
                    max(live_scores) - min(live_scores) <= MAX_SCORE_SPREAD):
                verdict = "live"
                reason = "Liveness verified"
            elif sum(score >= SPOOF_THRESHOLD for score in spoof_scores) >= 3:
                verdict = "spoof"
                reason = "Presentation attack suspected"
            else:
                verdict = "uncertain"
                reason = "Liveness could not be verified"
            results.append({"box": boxes[-1]["box"], "verdict": verdict, "reason": reason})
        return results


_engine: PassiveLiveness | None = None
_engine_lock = threading.Lock()


def get_engine() -> PassiveLiveness:
    global _engine
    with _engine_lock:
        if _engine is None or not _engine.available:
            _engine = PassiveLiveness()
        return _engine


def set_engine(engine: PassiveLiveness | None) -> None:
    """Replace the engine in tests."""
    global _engine
    with _engine_lock:
        _engine = engine
