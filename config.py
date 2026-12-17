import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"

# Create the instance directory for local SQLite development.
INSTANCE_DIR.mkdir(parents=True, exist_ok=True)

# Load local environment variables.
# Render environment variables are also available through os.environ.
load_dotenv(BASE_DIR / ".env")


def get_database_url():
    database_url = os.getenv("DATABASE_URL")

    # Local development: SQLite
    if not database_url:
        sqlite_path = INSTANCE_DIR / "smartlearn.db"
        return f"sqlite:///{sqlite_path.as_posix()}"

    # Render PostgreSQL URL compatibility.
    if database_url.startswith("postgres://"):
        database_url = database_url.replace(
            "postgres://",
            "postgresql+psycopg://",
            1
        )

    elif database_url.startswith("postgresql://"):
        database_url = database_url.replace(
            "postgresql://",
            "postgresql+psycopg://",
            1
        )

    return database_url


class Config:

    SECRET_KEY = os.getenv("SECRET_KEY")

    # Do not silently use a weak secret in production.
    if not SECRET_KEY:
        if os.getenv("RENDER"):
            raise RuntimeError(
                "SECRET_KEY must be configured in Render environment variables."
            )

        SECRET_KEY = "local-development-secret-key"

    SQLALCHEMY_DATABASE_URI = get_database_url()

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 300
    }

    MAX_CONTENT_LENGTH = 10 * 1024 * 1024

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # Enable secure cookies on HTTPS production hosting.
    SESSION_COOKIE_SECURE = bool(os.getenv("RENDER"))
