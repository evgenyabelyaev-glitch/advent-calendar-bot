from dataclasses import dataclass
from datetime import timezone, timedelta
import os
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_id: int
    tz: timezone
    db_path: str
    webhook_url: str | None
    webhook_path: str
    port: int


def load_config() -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Не задан BOT_TOKEN в переменных окружения")

    admin_raw = os.getenv("ADMIN_ID", "").strip()
    if not admin_raw.isdigit():
        raise RuntimeError("ADMIN_ID должен быть числовым Telegram ID")

    tz_hours = int(os.getenv("TZ_OFFSET_HOURS", "3"))
    webhook_url = os.getenv("WEBHOOK_URL", "").strip() or None
    webhook_path = os.getenv("WEBHOOK_PATH", "/webhook").strip()
    if not webhook_path.startswith("/"):
        webhook_path = "/" + webhook_path

    return Config(
        bot_token=token,
        admin_id=int(admin_raw),
        tz=timezone(timedelta(hours=tz_hours), name=f"UTC{tz_hours:+d}"),
        db_path=os.getenv("DB_PATH", "data/advent.db"),
        webhook_url=webhook_url,
        webhook_path=webhook_path,
        port=int(os.getenv("PORT", "8080")),
    )
