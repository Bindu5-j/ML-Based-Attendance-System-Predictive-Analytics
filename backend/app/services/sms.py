"""Parent SMS alerts.

Providers (choose with SMS_PROVIDER in backend/.env):
  mock     - default. Nothing is sent; the message is stored with status "mock".
  fast2sms - Indian gateway. POST https://www.fast2sms.com/dev/bulkV2, header "authorization: <key>".
             route "q" = Quick SMS (free text), route "dlt" = DLT template (needs sender id + template id).
  twilio   - POST https://api.twilio.com/2010-04-01/Accounts/<SID>/Messages.json (basic auth).

Real SMS is sent ONLY when SMS_LIVE=true as well. Otherwise every provider behaves like mock, so
a test run can never text a real parent by accident. API keys are read from the environment and
are never stored in the database, returned by the API, or written to logs.
"""
import logging
from datetime import timedelta

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Notification, Student, now
from ..schemas import mask_phone
from . import analytics, app_settings

log = logging.getLogger("sms")
TIMEOUT = 15


class SmsResult:
    def __init__(self, status: str, provider_ref: str | None = None, error: str | None = None):
        self.status, self.provider_ref, self.error = status, provider_ref, error


def build_message(student: Student, percent: float, threshold: float) -> str:
    return (f"Dear Parent, attendance of {student.full_name} ({student.usn}) is {percent:.1f}%, "
            f"below the required {threshold:.0f}%. Please ensure regular attendance. - {settings.COLLEGE_NAME}")


def active_provider() -> str:
    return settings.SMS_PROVIDER if settings.SMS_LIVE else "mock"


def provider_status() -> dict:
    """Safe summary for the UI - never includes keys."""
    configured = {
        "fast2sms": bool(settings.FAST2SMS_API_KEY),
        "twilio": bool(settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER),
        "mock": True,
    }.get(settings.SMS_PROVIDER, False)
    return {"configured_provider": settings.SMS_PROVIDER, "live": settings.SMS_LIVE,
            "active_provider": active_provider(), "credentials_present": configured}


def _send_fast2sms(phone: str, message: str, student: Student, percent: float, threshold: float) -> SmsResult:
    if not settings.FAST2SMS_API_KEY:
        return SmsResult("failed", error="FAST2SMS_API_KEY is not set")
    if settings.FAST2SMS_ROUTE == "dlt":
        body = {"route": "dlt", "sender_id": settings.FAST2SMS_SENDER_ID,
                "message": settings.FAST2SMS_DLT_TEMPLATE_ID,
                # template variables, in order: name|usn|percent|threshold  (match your approved template)
                "variables_values": f"{student.full_name}|{student.usn}|{percent:.1f}|{threshold:.0f}",
                "numbers": phone}
    else:
        body = {"route": "q", "message": message, "numbers": phone, "flash": 0}
    try:
        r = requests.post("https://www.fast2sms.com/dev/bulkV2", json=body, timeout=TIMEOUT,
                          headers={"authorization": settings.FAST2SMS_API_KEY})
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    except (requests.RequestException, ValueError) as e:
        return SmsResult("failed", error=f"Network error: {type(e).__name__}")
    if r.ok and data.get("return") is True:
        return SmsResult("sent", provider_ref=str(data.get("request_id", ""))[:100])
    msg = data.get("message") if isinstance(data, dict) else None
    if isinstance(msg, list):
        msg = "; ".join(map(str, msg))
    return SmsResult("failed", error=f"Fast2SMS HTTP {r.status_code}: {str(msg or r.text)[:200]}")


def _send_twilio(phone: str, message: str) -> SmsResult:
    sid, token, sender = settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN, settings.TWILIO_FROM_NUMBER
    if not (sid and token and sender):
        return SmsResult("failed", error="Twilio settings are incomplete")
    try:
        r = requests.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                          data={"To": "+91" + phone, "From": sender, "Body": message},
                          auth=(sid, token), timeout=TIMEOUT)
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        return SmsResult("failed", error=f"Network error: {type(e).__name__}")
    if r.status_code in (200, 201):
        return SmsResult("sent", provider_ref=str(data.get("sid", ""))[:100])
    return SmsResult("failed", error=f"Twilio HTTP {r.status_code}: {str(data.get('message', ''))[:200]}")


def deliver(phone: str, message: str, student: Student, percent: float, threshold: float) -> tuple[str, SmsResult]:
    provider = active_provider()
    if provider == "fast2sms":
        return provider, _send_fast2sms(phone, message, student, percent, threshold)
    if provider == "twilio":
        return provider, _send_twilio(phone, message)
    log.info("[MOCK SMS] to %s: %s", mask_phone(phone), message)
    return "mock", SmsResult("mock", provider_ref="mock")


def _recent_alert_exists(db: Session, student_id: int, cooldown_days: int) -> bool:
    if cooldown_days <= 0:
        return False
    since = now() - timedelta(days=cooldown_days)
    q = select(Notification.id).where(Notification.student_id == student_id, Notification.created_at >= since,
                                      Notification.status.in_(("sent", "mock", "pending")))
    return db.execute(q.limit(1)).first() is not None


def alert_student(db: Session, student: Student, percent: float, triggered_by: str = "auto",
                  ignore_cooldown: bool = False) -> Notification | None:
    cfg = app_settings.typed(db)
    if not ignore_cooldown and _recent_alert_exists(db, student.id, cfg["alert_cooldown_days"]):
        return None
    message = build_message(student, percent, cfg["attendance_threshold"])
    note = Notification(student_id=student.id, phone_masked=mask_phone(student.parent_phone), message=message,
                        attendance_percent=round(percent, 1), status="pending", provider=active_provider(),
                        triggered_by=triggered_by)
    db.add(note)
    db.commit()  # stored as "pending" first, so a crash mid-send still leaves a record
    provider, result = deliver(student.parent_phone, message, student, percent, cfg["attendance_threshold"])
    note.provider, note.status = provider, result.status
    note.provider_ref, note.error = result.provider_ref, result.error
    if result.status in ("sent", "mock"):
        note.sent_at = now()
    db.commit()
    return note


def check_and_alert(db: Session, student_ids: list[int] | None = None) -> dict:
    """Alert parents of every active student whose overall attendance is below the threshold."""
    cfg = app_settings.typed(db)
    q = db.query(Student).filter(Student.status == "active")
    if student_ids is not None:
        if not student_ids:
            return {"checked": 0, "below_threshold": 0, "alerted": 0, "skipped_cooldown": 0, "failed": 0}
        q = q.filter(Student.id.in_(student_ids))
    students = q.all()
    summary = {"checked": len(students), "below_threshold": 0, "alerted": 0, "skipped_cooldown": 0, "failed": 0}
    for report in analytics.student_reports(db, students):
        overall = report["overall"]
        pct = overall["percent"]
        if pct is None or overall["held"] < cfg["min_sessions_before_alert"] or pct >= cfg["attendance_threshold"]:
            continue
        summary["below_threshold"] += 1
        student = next(s for s in students if s.id == report["student_id"])
        note = alert_student(db, student, pct)
        if note is None:
            summary["skipped_cooldown"] += 1
        elif note.status == "failed":
            summary["failed"] += 1
        else:
            summary["alerted"] += 1
    return summary
