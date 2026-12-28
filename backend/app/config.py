"""Application settings, read from environment variables (and backend/.env if present).

Nothing secret is hard-coded here. Copy `.env.example` to `.env` and fill in your own values.
"""
import os
from pathlib import Path

try:  # python-dotenv is optional; plain environment variables also work
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

BASE_DIR = Path(__file__).resolve().parent.parent  # .../backend

if load_dotenv is not None:
    load_dotenv(BASE_DIR / ".env")


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _path(name: str, default: str) -> Path:
    p = Path(os.getenv(name, default))
    return p if p.is_absolute() else BASE_DIR / p


class Settings:
    # --- core ---
    APP_NAME = os.getenv("APP_NAME", "ML Attendance System")
    COLLEGE_NAME = os.getenv("COLLEGE_NAME", "MIT Thandavapura")
    # The college's time zone. "Today" and all timestamps use it, even if the server runs in UTC (cloud hosting).
    TIMEZONE = os.getenv("TIMEZONE", "Asia/Kolkata")
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///" + str(BASE_DIR / "attendance.db"))
    SECRET_KEY = os.getenv("SECRET_KEY", "")
    TOKEN_HOURS = int(os.getenv("TOKEN_HOURS", "8"))
    CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]

    # --- files ---
    UPLOAD_DIR = _path("UPLOAD_DIR", "uploads")
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "5"))
    WEB_DIST_DIR = _path("WEB_DIST_DIR", "../web/dist")

    # --- face recognition (OpenCV YuNet + SFace) ---
    FACE_DETECTOR_MODEL = _path("FACE_DETECTOR_MODEL", "models/face_detection_yunet_2023mar.onnx")
    FACE_RECOGNIZER_MODEL = _path("FACE_RECOGNIZER_MODEL", "models/face_recognition_sface_2021dec.onnx")
    LIVENESS_MODEL_PATH = _path("LIVENESS_MODEL_PATH", "models/MiniFASNetV2.onnx")
    LIVENESS_LIVE_THRESHOLD = float(os.getenv("LIVENESS_LIVE_THRESHOLD", "0.90"))
    LIVENESS_TIMEOUT_SECONDS = float(os.getenv("LIVENESS_TIMEOUT_SECONDS", "5"))

    # --- OCR for leave certificates (Tesseract). Leave empty to find it automatically.
    TESSERACT_CMD = os.getenv("TESSERACT_CMD", "")

    # --- ML model for risk prediction (optional, see ml/train_model.py) ---
    RISK_MODEL_PATH = _path("RISK_MODEL_PATH", "ml/risk_model.joblib")

    # --- SMS ---
    SMS_PROVIDER = os.getenv("SMS_PROVIDER", "mock").strip().lower()  # mock | fast2sms | twilio
    SMS_LIVE = _bool("SMS_LIVE", False)  # must be explicitly true to send real SMS
    FAST2SMS_API_KEY = os.getenv("FAST2SMS_API_KEY", "")
    FAST2SMS_ROUTE = os.getenv("FAST2SMS_ROUTE", "q")  # q (Quick SMS) or dlt
    FAST2SMS_SENDER_ID = os.getenv("FAST2SMS_SENDER_ID", "")
    FAST2SMS_DLT_TEMPLATE_ID = os.getenv("FAST2SMS_DLT_TEMPLATE_ID", "")
    TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
    TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
    TWILIO_FROM_NUMBER = os.getenv("TWILIO_FROM_NUMBER", "")


settings = Settings()

# Defaults for values an admin can change at runtime (stored in the app_settings table).
DEFAULT_APP_SETTINGS = {
    "attendance_threshold": "75",        # percent required
    "risk_margin": "5",                  # projected % within this margin above threshold = medium risk
    "min_sessions_before_alert": "3",    # don't alert parents after only 1-2 classes
    "alert_cooldown_days": "7",          # at most one alert per student per N days
    "recognition_threshold": "0.363",    # SFace cosine-similarity threshold (OpenCV recommended value)
    "recognition_margin": "0.05",        # best match must beat the next student by this much
    "min_face_size": "60",               # pixels; smaller faces are rejected as low quality
    "excused_counts_as": "excluded",     # excluded = excused absences removed from classes held
    "leave_max_days": "30",              # longest leave one certificate may cover
    "leave_deadline_days": "30",         # certificate must be submitted within N days after the leave ends
}
