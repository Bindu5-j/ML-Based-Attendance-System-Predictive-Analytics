"""Face detection + recognition with OpenCV.

  Detection : YuNet   (face_detection_yunet_2023mar.onnx,   MIT licence)
  Recognition: SFace  (face_recognition_sface_2021dec.onnx, Apache-2.0 licence)
Both models come from the official OpenCV model zoo and run on a normal CPU - no GPU, no dlib,
no C++ compiler needed on Windows. Download them with backend/scripts/download_models.ps1.

How recognition works:
  1. YuNet finds each face and 5 landmarks (eyes, nose, mouth corners).
  2. The face is aligned to a standard 112x112 crop.
  3. SFace turns the crop into 128 numbers (an "embedding").
  4. Two embeddings from the same person point in a similar direction, so we compare them with
     cosine similarity. OpenCV recommends 0.363 as the "same person" threshold for SFace.
  5. We only compare against students of the session's class, and the best match must also beat
     the second-best student by `recognition_margin`, otherwise the face is reported as unknown.

LIMITATION: there is no liveness (anti-spoofing) check. A good photo or video of a student held up
to the camera could be accepted. Faculty should supervise live attendance.
"""
import base64
import binascii
import threading

import cv2
import numpy as np

from ..config import settings

MAX_IMAGE_BYTES = 4 * 1024 * 1024
MAX_SIDE = 1280


class FaceEngineError(Exception):
    pass


def decode_image(data: str) -> np.ndarray:
    """Base64 (optionally a data: URL) -> BGR image. Raises FaceEngineError on bad input."""
    if "," in data[:100] and data.strip().startswith("data:"):
        data = data.split(",", 1)[1]
    try:
        raw = base64.b64decode(data, validate=False)
    except (binascii.Error, ValueError):
        raise FaceEngineError("Image is not valid base64")
    if len(raw) > MAX_IMAGE_BYTES:
        raise FaceEngineError("Image is larger than 4 MB")
    img = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise FaceEngineError("Could not read the image (send a JPEG or PNG)")
    h, w = img.shape[:2]
    scale = MAX_SIDE / max(h, w)
    if scale < 1:
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    return img


class FaceEngine:
    model_name = "sface_2021dec"

    def __init__(self, detector_path=None, recognizer_path=None):
        self.detector_path = str(detector_path or settings.FACE_DETECTOR_MODEL)
        self.recognizer_path = str(recognizer_path or settings.FACE_RECOGNIZER_MODEL)
        self._lock = threading.Lock()  # OpenCV DNN objects are not thread-safe
        self._detector = None
        self._recognizer = None
        self._error = None
        self._load()

    # ---------------------------------------------------------------- loading
    def _load(self):
        try:
            self._detector = cv2.FaceDetectorYN.create(self.detector_path, "", (320, 320), 0.9, 0.3, 5000)
        except cv2.error as e:
            self._error = f"Face detector model could not be loaded from {self.detector_path}: {e.msg if hasattr(e, 'msg') else e}"
            return
        self._load_recognizer()

    def _load_recognizer(self):
        try:
            self._recognizer = cv2.FaceRecognizerSF.create(self.recognizer_path, "")
        except cv2.error as e:
            self._error = f"Face recognition model could not be loaded from {self.recognizer_path}: {e}"

    @property
    def available(self) -> bool:
        return self._error is None and self._detector is not None and self._recognizer is not None

    @property
    def status(self) -> str:
        return "available" if self.available else (self._error or "not loaded")

    def require(self):
        if not self.available:
            raise FaceEngineError("Face recognition is not available: " + self.status +
                                  ". Run backend/scripts/download_models.ps1 and restart the server.")

    # ---------------------------------------------------------------- steps (overridable for tests)
    def _detect(self, img: np.ndarray) -> np.ndarray:
        h, w = img.shape[:2]
        self._detector.setInputSize((w, h))
        _, faces = self._detector.detect(img)
        return np.zeros((0, 15), dtype=np.float32) if faces is None else faces

    def _align(self, img: np.ndarray, face_row: np.ndarray) -> np.ndarray:
        return self._recognizer.alignCrop(img, face_row)

    def _embed_aligned(self, aligned: np.ndarray) -> np.ndarray:
        return self._recognizer.feature(aligned).reshape(-1)

    def _is_blurry(self, gray: np.ndarray) -> bool:
        return cv2.Laplacian(gray, cv2.CV_64F).var() < 20

    # ---------------------------------------------------------------- public API
    def detect_faces(self, img: np.ndarray, min_face_size: int = 60) -> list[dict]:
        """Detect faces and report capture-quality problems without computing identity embeddings."""
        self.require()
        results = []
        with self._lock:
            for row in self._detect(img):
                x, y, w, h = [int(round(v)) for v in row[:4]]
                box = [max(x, 0), max(y, 0), w, h]
                crop = img[box[1]:box[1] + max(h, 1), box[0]:box[0] + max(w, 1)]
                problem = None
                if min(w, h) < min_face_size:
                    problem = "Face too small - improve framing"
                elif crop.size == 0:
                    problem = "Face is cut off at the edge of the frame"
                else:
                    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
                    brightness = float(gray.mean())
                    if brightness < 45:
                        problem = "Too dark - improve the lighting"
                    elif brightness > 225:
                        problem = "Overexposed - reduce direct light"
                    elif self._is_blurry(gray):
                        problem = "Image is blurry - hold still"
                results.append({"box": box, "problem": problem})
        return results

    def analyze(self, img: np.ndarray, min_face_size: int = 60, check_blur: bool = False,
                allowed_boxes: set[tuple[int, int, int, int]] | None = None) -> list[dict]:
        """Detect every face; return box, quality problem (if any) and a unit-length embedding."""
        self.require()
        results = []
        with self._lock:
            faces = self._detect(img)
            for row in faces:
                x, y, w, h = [int(round(v)) for v in row[:4]]
                item = {"box": [max(x, 0), max(y, 0), w, h], "detection_score": round(float(row[14]), 3),
                        "problem": None, "embedding": None}
                if allowed_boxes is not None and tuple(item["box"]) not in allowed_boxes:
                    item["problem"] = "Liveness was not verified"
                    results.append(item)
                    continue
                crop = img[max(y, 0):max(y, 0) + max(h, 1), max(x, 0):max(x, 0) + max(w, 1)]
                if min(w, h) < min_face_size:
                    item["problem"] = "Face too small - move closer to the camera"
                elif crop.size == 0:
                    item["problem"] = "Face is cut off at the edge of the frame"
                else:
                    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
                    brightness = float(gray.mean())
                    if brightness < 45:
                        item["problem"] = "Too dark - improve the lighting"
                    elif brightness > 225:
                        item["problem"] = "Overexposed - reduce direct light"
                    elif check_blur and self._is_blurry(gray):
                        item["problem"] = "Image is blurry - hold still"
                if item["problem"] is None:
                    emb = self._embed_aligned(self._align(img, row)).astype(np.float32)
                    norm = float(np.linalg.norm(emb))
                    item["embedding"] = emb / norm if norm > 0 else emb
                results.append(item)
        return results


def match(embedding: np.ndarray, gallery: dict[int, np.ndarray], threshold: float, margin: float) -> dict:
    """Compare one embedding with every student's samples.

    gallery: {student_id: array of shape (n_samples, 128), rows unit-length}
    Returns {"student_id": id or None, "score": best, "second": second_best, "reason": str}
    """
    scores = []
    for student_id, samples in gallery.items():
        if len(samples):
            scores.append((float(np.max(samples @ embedding)), student_id))
    if not scores:
        return {"student_id": None, "score": None, "second": None, "reason": "No enrolled faces in this class"}
    scores.sort(reverse=True)
    best, best_id = scores[0]
    second = scores[1][0] if len(scores) > 1 else None
    if best < threshold:
        return {"student_id": None, "score": best, "second": second, "reason": "Unknown face"}
    if second is not None and best - second < margin:
        return {"student_id": None, "score": best, "second": second,
                "reason": "Ambiguous match - two students look similar, mark manually"}
    return {"student_id": best_id, "score": best, "second": second, "reason": "Matched"}


def to_bytes(embedding: np.ndarray) -> bytes:
    return np.asarray(embedding, dtype=np.float32).tobytes()


def from_bytes(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)


_engine = None
_engine_lock = threading.Lock()


def get_engine() -> FaceEngine:
    global _engine
    with _engine_lock:
        if _engine is None or not _engine.available:
            _engine = FaceEngine()
        return _engine


def set_engine(engine: FaceEngine) -> None:
    """Used by tests to plug in a different engine."""
    global _engine
    with _engine_lock:
        _engine = engine
