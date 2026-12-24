from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="APP_", env_file=BACKEND_DIR / ".env", extra="ignore"
    )

    secret_key: str = "dev-only-secret-change-me-in-backend-dot-env"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'app.db').as_posix()}"
    data_dir: Path = BACKEND_DIR / "data"
    timezone: str = "Asia/Bangkok"
    duplicate_scan_seconds: int = 60
    jwt_expire_minutes: int = 720
    cookie_secure: bool = False
    student_code_prefix: str = "KM-"
    school_name: str = "รร.สอนพิเศษครูหมวย"
    card_font_path: str = ""
    card_font_bold_path: str = ""
    card_logo_path: str = ""  # optional fixed logo file; the owner normally uploads one in Settings
    frontend_dist: Path = BACKEND_DIR.parent / "frontend" / "dist"
    # set by the Docker build (CI): the git tag (v1.1.0) or master-<sha>; "dev" when run from source
    version: str = "dev"

    @property
    def photos_dir(self) -> Path:
        return Path(self.data_dir) / "photos"


settings = Settings()
