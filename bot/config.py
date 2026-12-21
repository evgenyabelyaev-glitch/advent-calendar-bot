from dataclasses import dataclass
from datetime import timezone, timedelta
import os
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_id: int
    db_path: str
    database_url: str | None
    tz: timezone
    webhook_url: str | None
    webhook_path: str
    port: int


def load_config() -> Config:
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise RuntimeError("Не задан BOT_TOKEN")

    admin_raw = os.getenv("ADMIN_ID", "").strip()
    if not admin_raw:
        raise RuntimeError("Не задан ADMIN_ID")
    admin_id = int(admin_raw)

    db_path = os.getenv("DB_PATH", "data/advent.db").strip() or "data/advent.db"

    database_url_raw = os.getenv("DATABASE_URL", "").strip()
    database_url = database_url_raw or None

    tz_offset = int(os.getenv("TZ_OFFSET_HOURS", "3").strip() or "3")
    tz = timezone(timedelta(hours=tz_offset))

    webhook_url_raw = os.getenv("WEBHOOK_URL", "").strip()
    webhook_url = webhook_url_raw or None

    webhook_path = os.getenv("WEBHOOK_PATH", "/webhook").strip() or "/webhook"
    if not webhook_path.startswith("/"):
        webhook_path = "/" + webhook_path

    port = int(os.getenv("PORT", "8000").strip() or "8000")

    return Config(
        bot_token=bot_token,
        admin_id=admin_id,
        db_path=db_path,
        database_url=database_url,
        tz=tz,
        webhook_url=webhook_url,
        webhook_path=webhook_path,
        port=port,
    )
