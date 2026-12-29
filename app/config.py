from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = BASE_DIR / "uploads"

DATA_DIR.mkdir(exist_ok=True)
UPLOADS_DIR.mkdir(exist_ok=True)


class Settings(BaseSettings):
    app_name: str = "Automacao Pos-Venda"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    dry_run: bool = True
    poll_interval_seconds: int = 300

    shopee_env: str = "sandbox"
    shopee_partner_id: str = ""
    shopee_partner_key: str = ""
    shopee_redirect_uri: str = "http://127.0.0.1:8000/api/shopee/callback"
    shopee_shop_id: str = ""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def shopee_base_url(self) -> str:
        if self.shopee_env.lower() == "production":
            return "https://partner.shopeemobile.com"
        return "https://partner.test-stable.shopeemobile.com"

    @property
    def db_path(self) -> Path:
        return DATA_DIR / "automation.db"


settings = Settings()
