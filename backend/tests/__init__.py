"""Test package. Imported before any test module, so every test - whatever order the files run in - uses a
temporary SQLite database, temporary uploads, mock SMS and no trained model. Tests can never touch the
real (MySQL) database configured in backend/.env."""
import os
import tempfile

TEST_DIR = tempfile.mkdtemp(prefix="attendance_test_")
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(TEST_DIR, "test.db")
os.environ["SECRET_KEY"] = "test-secret-key-that-is-long-enough-1234567890"
os.environ["UPLOAD_DIR"] = os.path.join(TEST_DIR, "uploads")
os.environ["SMS_PROVIDER"] = "mock"
os.environ["SMS_LIVE"] = "false"
os.environ["RISK_MODEL_PATH"] = os.path.join(TEST_DIR, "no_model.joblib")
os.environ["WEB_DIST_DIR"] = os.path.join(TEST_DIR, "no_dist")
