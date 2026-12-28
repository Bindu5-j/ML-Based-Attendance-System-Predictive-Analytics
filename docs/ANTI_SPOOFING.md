# Passive face liveness

The staff Live Attendance page samples five consecutive frames from the selected browser camera.
The backend tracks each detected face across those frames, checks image quality, and runs MiniFASNetV2
on each face crop before it computes recognition embeddings. Only a stable, high-confidence live
decision reaches the existing SFace matching and attendance insertion code. Spoof, uncertain,
low-quality, untracked, missing-model, and inference-error cases do not mark attendance. No blink,
turn, or other prompted action is used.

The existing staff-only manual mark and correction endpoints remain manual workflows; they are not
camera recognition and have not been changed. Database schema and duplicate-record protection are
unchanged.

## Model, source, and license

- Model: MiniFASNetV2, 80x80 RGB-camera face presentation-attack classifier (three output classes;
  output class 1 is the live class in the publisher's reference inference code).
- Project and weights: [yakhyo/face-anti-spoofing](https://github.com/yakhyo/face-anti-spoofing),
  which documents the ONNX release and is based on
  [minivision-ai/Silent-Face-Anti-Spoofing](https://github.com/minivision-ai/Silent-Face-Anti-Spoofing).
- License: Apache-2.0 in the source projects. The published ONNX artifact is downloaded from the
  model repository's release; retain these attributions and the upstream license if redistributing it.
- Release asset: `MiniFASNetV2.onnx`; SHA-256
  `b32929adc2d9c34b9486f8c4c7bc97c1b69bc0ea9befefc380e4faae4e463907`.
- Inference: `onnxruntime` CPU provider; no PyTorch or GPU required. The model file is not committed
  and is ignored by the existing `backend/models/*.onnx` rule.

Install the Python dependencies and download/verify the weight:

```powershell
cd backend
pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File .\scripts\download_liveness_model.ps1
```

By default the backend expects `backend/models/MiniFASNetV2.onnx`. Override with
`LIVENESS_MODEL_PATH` in `backend/.env` if needed. The attendance recognition endpoint returns
HTTP 503 when the model or inference runtime is unavailable; there is no fallback to recognition-only.
`GET /api/health` reports `liveness_engine`.

## Threshold and operating limits

`LIVENESS_LIVE_THRESHOLD` defaults to `0.90`, and `LIVENESS_TIMEOUT_SECONDS` defaults to `5`.
These are conservative initial gates, **not locally calibrated thresholds**. A score from a neural
network is not a calibrated probability. Before deployment, collect consented live and presentation-
attack samples from both webcams and the actual lighting/room setup, choose a threshold against a
held-out set, and report genuine-user rejection rate (APCER/BPCER or equivalent) with sample counts.
Do not treat the upstream project metrics as results for this application.

The model is RGB-only and its upstream project explicitly notes sensitivity to camera model and
scene. It may fail to recognize new attack media, masks, replay methods, or unusual conditions.
Multi-frame agreement and face tracking reduce single-frame noise and association errors; they do not
make the classifier proof of physical presence. Use supervised attendance and a documented manual
process when the camera or model is unavailable.

## Verification checklist

Automated tests cover fail-closed API behavior, frame validation, liveness/identity ordering,
tracking ambiguity, and unchanged duplicate protection. The model asset is smoke-tested for loading
and finite inference output. Hardware and spoof acceptance-rate tests still need to be run locally:

1. A consenting genuine volunteer on the built-in webcam, then the USB webcam, in good and poor light.
2. Printed photo, phone photo, laptop-displayed photo, and prerecorded video on a phone.
3. Multiple faces, a face entering/leaving, camera switching, and camera disconnection.
4. Record each attempt's outcome without retaining face images; calculate false reject and spoof
   acceptance rates with denominators. Do not claim 100% accuracy.
