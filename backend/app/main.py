"""FastAPI application: one backend shared by the React website and the Java Android app.

Run (from the backend folder):  uvicorn app.main:app --host 0.0.0.0 --port 8000
Interactive API docs:          http://localhost:8000/docs
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import inspect, text

from . import models  # noqa: F401  (registers tables)
from .config import settings
from .database import Base, engine
from .routers import (absences, announcements, assignments, attendance, auth, charts, insights, leaves, sessions,
                      student_app, student_import, student_reports, students, synthetic_data, teacher, timetable)
from .security import _secret
from .services.certificate import ocr_status as _ocr_status
from .services.face_engine import get_engine
from .services.passive_liveness import get_engine as get_liveness_engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


def ensure_timetable_columns() -> None:
    """Idempotently add additive timetable_slots / timetable_versions columns on existing MySQL/SQLite schemas."""
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    if "timetable_slots" in tables:
        cols = {c["name"] for c in insp.get_columns("timetable_slots")}
        with engine.begin() as conn:
            if "class_type" not in cols:
                conn.execute(text("ALTER TABLE timetable_slots ADD COLUMN class_type VARCHAR(20) NOT NULL DEFAULT 'theory'"))
            if "version_id" not in cols:
                conn.execute(text("ALTER TABLE timetable_slots ADD COLUMN version_id INTEGER NULL"))
            if "teacher_label" not in cols:
                conn.execute(text("ALTER TABLE timetable_slots ADD COLUMN teacher_label VARCHAR(120) NULL"))
            if "topic_label" not in cols:
                conn.execute(text("ALTER TABLE timetable_slots ADD COLUMN topic_label VARCHAR(160) NULL"))
    if "timetable_versions" in tables:
        vcols = {c["name"] for c in insp.get_columns("timetable_versions")}
        with engine.begin() as conn:
            if "time_slots_json" not in vcols:
                text_t = "MEDIUMTEXT" if engine.dialect.name == "mysql" else "TEXT"
                conn.execute(text(f"ALTER TABLE timetable_versions ADD COLUMN time_slots_json {text_t} NULL"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _secret()  # fail fast with a clear message if SECRET_KEY is missing
    Base.metadata.create_all(engine)  # creates missing tables; never drops or alters existing ones
    ensure_timetable_columns()
    settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    face = get_engine()
    liveness = get_liveness_engine()
    log.info("Database: %s", engine.url.render_as_string(hide_password=True))
    log.info("Face engine: %s", face.status)
    log.info("Passive liveness: %s", liveness.status)
    from .services.certificate import ocr_status
    log.info("Certificate OCR: %s", ocr_status())
    yield


app = FastAPI(title=settings.APP_NAME, version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=False,
                   allow_methods=["*"], allow_headers=["Authorization", "Content-Type"])

for r in (auth, student_import, students, sessions, attendance, absences, insights, charts, assignments, teacher,
          timetable, leaves, student_app, announcements, student_reports, synthetic_data):
    app.include_router(r.router, prefix="/api")


@app.exception_handler(Exception)
async def unexpected_error(_request: Request, exc: Exception):
    # Log the details on the server; never send stack traces or SQL to the client.
    log.exception("Unhandled error: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error. Check the server log."})


@app.get("/api/health")
def health():
    db_ok = True
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": "connected" if db_ok else "unreachable",
            "face_engine": get_engine().status, "liveness_engine": get_liveness_engine().status,
            "certificate_ocr": _ocr_status()}


# Serve the built React website (web/dist) from the same server, if it has been built.
_dist = settings.WEB_DIST_DIR.resolve()
if (_dist / "index.html").exists():
    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        candidate = (_dist / full_path).resolve()
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        if full_path and _dist in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_dist / "index.html")
