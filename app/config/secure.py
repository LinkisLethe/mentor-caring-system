"""Central configuration values loaded from environment and demo defaults."""

import os


DEMO_SMTP_HOST = "smtp.example.com"
DEMO_SMTP_PORT = 587
DEMO_SMTP_USER = ""      # TODO: fill your demo sender email, for example: sender@example.com
DEMO_SMTP_PASSWORD = ""  # TODO: fill the SMTP authorization code, not the login password
DEMO_SMTP_USE_TLS = True
DEMO_SMTP_USE_SSL = False
DEMO_MAIL_FROM = ""      # TODO: usually the same as DEMO_SMTP_USER


def _int_env(name, default):
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _env_or_demo(name, demo_value):
    return os.getenv(name) or demo_value


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "mcs-stage-1-dev-secret")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH", str(8 * 1024 * 1024)))

    DB_MODE = os.getenv("DB_MODE", "sqlite")
    MYSQL_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "mysql+pymysql://root:@localhost:3306/mcs_db?charset=utf8mb4",
    )

    if DB_MODE == "sqlite":
        SQLALCHEMY_DATABASE_URI = "sqlite:///mcs_demo.db"
    else:
        SQLALCHEMY_DATABASE_URI = MYSQL_DATABASE_URI

    INSTANCE_FOLDER = os.path.abspath(
        os.getenv("MCS_INSTANCE_FOLDER", os.path.join(os.getcwd(), "instance"))
    )
    UPLOAD_FOLDER = os.getenv(
        "UPLOAD_FOLDER",
        os.path.join(INSTANCE_FOLDER, "uploads"),
    )
    EXPORT_FOLDER = os.getenv(
        "EXPORT_FOLDER",
        os.path.join(INSTANCE_FOLDER, "exports"),
    )
    ALLOWED_EXCEL_EXTENSIONS = {"xlsx"}

    SMTP_HOST = _env_or_demo("SMTP_HOST", DEMO_SMTP_HOST)
    SMTP_PORT = _int_env("SMTP_PORT", DEMO_SMTP_PORT)
    SMTP_USER = _env_or_demo("SMTP_USER", DEMO_SMTP_USER)
    SMTP_PASSWORD = _env_or_demo("SMTP_PASSWORD", DEMO_SMTP_PASSWORD)
    SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", str(DEMO_SMTP_USE_TLS)).lower() in {"1", "true", "yes", "on"}
    SMTP_USE_SSL = os.getenv("SMTP_USE_SSL", str(DEMO_SMTP_USE_SSL)).lower() in {"1", "true", "yes", "on"}
    MAIL_FROM = _env_or_demo("MAIL_FROM", DEMO_MAIL_FROM or DEMO_SMTP_USER)
    SMTP_DELIVERY_DOMAIN = os.getenv("SMTP_DELIVERY_DOMAIN", "student.example.edu")
    STUDENT_EMAIL_DOMAIN = os.getenv("MCS_STUDENT_EMAIL_DOMAIN") or "student.example.edu"

    # The local demo uses 10-digit real student IDs. Override with MCS_STUDENT_ID_LENGTH
    # if the real demo account IDs use a different length. Use 0 to disable
    # length checking while keeping the digits-only rule.
    STUDENT_ID_LENGTH = _int_env("MCS_STUDENT_ID_LENGTH", 10)
