"""Runtime settings an administrator can change (threshold, cooldown, recognition strictness...)."""
from sqlalchemy.orm import Session

from ..config import DEFAULT_APP_SETTINGS
from ..models import AppSetting


def get_all(db: Session) -> dict[str, str]:
    values = dict(DEFAULT_APP_SETTINGS)
    for row in db.query(AppSetting).all():
        if row.key in values:
            values[row.key] = row.value
    return values


def get_float(db: Session, key: str) -> float:
    return float(get_all(db)[key])


def get_int(db: Session, key: str) -> int:
    return int(float(get_all(db)[key]))


def typed(db: Session) -> dict:
    raw = get_all(db)
    return {
        "attendance_threshold": float(raw["attendance_threshold"]),
        "risk_margin": float(raw["risk_margin"]),
        "min_sessions_before_alert": int(float(raw["min_sessions_before_alert"])),
        "alert_cooldown_days": int(float(raw["alert_cooldown_days"])),
        "recognition_threshold": float(raw["recognition_threshold"]),
        "recognition_margin": float(raw["recognition_margin"]),
        "min_face_size": int(float(raw["min_face_size"])),
        "excused_counts_as": raw["excused_counts_as"],
        "leave_max_days": int(float(raw["leave_max_days"])),
        "leave_deadline_days": int(float(raw["leave_deadline_days"])),
    }


def update(db: Session, changes: dict) -> dict:
    for key, value in changes.items():
        if value is None or key not in DEFAULT_APP_SETTINGS:
            continue
        row = db.get(AppSetting, key)
        if row is None:
            db.add(AppSetting(key=key, value=str(value)))
        else:
            row.value = str(value)
    db.commit()
    return typed(db)
