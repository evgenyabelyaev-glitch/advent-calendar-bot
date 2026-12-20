from datetime import datetime
import html
from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from bot.config import Config
from bot.content import MONTHS_RU, QUESTS, REWARDS, TARGET_MONTH, START_DAY, END_DAY
from bot.db import Database
from bot.keyboards import main_menu_kb, approve_quest_kb, shop_kb


def build_router(config: Config, db: Database) -> Router:
    router = Router()

    def today_in_tz() -> datetime:
        return datetime.now(config.tz)

    @router.message(Command("start"))
    async def cmd_start(message: Message) -> None:
        user = message.from_user
        await db.upsert_user(user.id, user.full_name, user.username)
        await message.answer(
            "Привет! Это адвент-календарь.\n"
            "Открывай задание дня, присылай ответ сюда — а я начислю баллы за выполнение.",
            reply_markup=main_menu_kb(),
        )

    @router.message(Command("balance"))
    async def cmd_balance(message: Message) -> None:
        points = await db.get_points(message.from_user.id)
        await message.answer(f"Твой баланс: <b>{points}</b> баллов", parse_mode="HTML")

    @router.message(Command("add_points"))
    async def cmd_add_points(message: Message) -> None:
        if message.from_user.id != config.admin_id:
            return
        parts = (message.text or "").split()
        if len(parts) != 3 or not parts[1].isdigit():
            await message.answer("Формат: /add_points <user_id> <delta>")
            return
        try:
            delta = int(parts[2])
        except ValueError:
            await message.answer("Delta должно быть целым числом")
            return
        uid = int(parts[1])
        balance = await db.add_points(uid, delta)
        await message.answer(f"Готово. Баланс {uid}: {balance}")

    @router.callback_query(F.data == "menu:home")
    async def cb_home(callback: CallbackQuery) -> None:
        await callback.message.edit_text("Главное меню:", reply_markup=main_menu_kb())
        await callback.answer()

    @router.callback_query(F.data == "points:show")
    async def cb_points(callback: CallbackQuery) -> None:
        points = await db.get_points(callback.from_user.id)
        await callback.answer(f"У тебя {points} баллов", show_alert=True)

    @router.callback_query(F.data == "quest:today")
    async def cb_quest_today(callback: CallbackQuery) -> None:
        now = today_in_tz()
        quest = QUESTS.get(now.day) if now.month == TARGET_MONTH and START_DAY <= now.day <= END_DAY else None

        if quest and quest.body.strip():
            date_str = f"{now.day} {MONTHS_RU[now.month - 1]}"
            title_part =
