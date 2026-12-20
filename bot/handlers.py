from datetime import datetime
import html
from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from bot.config import Config
from bot.content import MONTHS_RU, QUESTS, REWARDS, TARGET_MONTH, START_DAY, END_DAY
from bot.db import Database
from bot.keyboards import main_menu_kb, approve_quest_kb, shop_kb, user_access_kb


def build_router(config: Config, db: Database) -> Router:
    router = Router()

    def today_in_tz() -> datetime:
        return datetime.now(config.tz)

    def is_admin(user_id: int) -> bool:
        return user_id == config.admin_id

    async def is_allowed(user_id: int) -> bool:
        if is_admin(user_id):
            return True
        return (await db.get_user_status(user_id)) == "approved"

    async def notify_admin_button(bot: Bot, callback: CallbackQuery, label: str) -> None:
        user = callback.from_user
        if is_admin(user.id):
            return
        now = today_in_tz()
        text = (
            f"🔔 Нажата кнопка <b>{html.escape(label)}</b>\n"
            f"Пользователь: {html.escape(user.full_name)} (<code>{user.id}</code>)\n"
            f"Время: {now.strftime('%d.%m %H:%M')}"
        )
        try:
            await bot.send_message(config.admin_id, text, parse_mode="HTML")
        except Exception:
            pass

    async def send_access_request(bot: Bot, user) -> None:
        username_part = f" (@{html.escape(user.username)})" if user.username else ""
        text = (
            f"🔐 Заявка на доступ к боту:\n"
            f"<b>{html.escape(user.full_name)}</b>{username_part}\n"
            f"ID: <code>{user.id}</code>"
        )
        try:
            await bot.send_message(
                config.admin_id,
                text,
                parse_mode="HTML",
                reply_markup=user_access_kb(user.id),
            )
        except Exception:
            pass

    @router.message(Command("start"))
    async def cmd_start(message: Message, bot: Bot) -> None:
        user = message.from_user
        existed_status = await db.get_user_status(user.id) if not is_admin(user.id) else "approved"
        await db.upsert_user(user.id, user.full_name, user.username)

        if not is_admin(user.id) and existed_status != "approved":
            if existed_status == "rejected":
                await message.answer("Доступ к боту закрыт.")
                return
            await send_access_request(bot, user)
            await message.answer("Заявка отправлена. Ожидай подтверждения администратора.")
            return

        await message.answer(
            "Привет! Это адвент-календарь.\n"
            "Открывай задание дня, присылай ответ сюда — а я начислю баллы за выполнение.",
            reply_markup=main_menu_kb(),
        )

    @router.message(Command("allow"))
    async def cmd_allow(message: Message, bot: Bot) -> None:
        if not is_admin(message.from_user.id):
            return
        parts = (message.text or "").split()
        if len(parts) != 2 or not parts[1].isdigit():
            await message.answer("Формат: /allow <user_id>")
            return
        uid = int(parts[1])
        await db.set_user_status(uid, "approved")
        await message.answer(f"Пользователь {uid} одобрен.")
        try:
            await bot.send_message(uid, "Доступ одобрен! Жми /start.", reply_markup=main_menu_kb())
        except Exception:
            pass

    @router.message(Command("deny"))
    async def cmd_deny(message: Message, bot: Bot) -> None:
        if not is_admin(message.from_user.id):
            return
        parts = (message.text or "").split()
        if len(parts) != 2 or not parts[1].isdigit():
            await message.answer("Формат: /deny <user_id>")
            return
        uid = int(parts[1])
        await db.set_user_status(uid, "rejected")
        await message.answer(f"Пользователю {uid} отказано.")
        try:
            await bot.send_message(uid, "Заявка на доступ отклонена.")
        except Exception:
            pass

    @router.callback_query(F.data.startswith("access:"))
    async def cb_access(callback: CallbackQuery, bot: Bot) -> None:
        if not is_admin(callback.from_user.id):
            await callback.answer("Только для администратора", show_alert=True)
            return

        _, action, uid_s = callback.data.split(":")
        uid = int(uid_s)

        if action == "allow":
            await db.set_user_status(uid, "approved")
            await callback.message.edit_reply_markup(reply_markup=None)
            await callback.answer("Одобрено")
            await callback.message.answer(f"Доступ выдан пользователю <code>{uid}</code>.", parse_mode="HTML")
            try:
                await bot.send_message(uid, "Доступ одобрен! Добро пожаловать.", reply_markup=main_menu_kb())
            except Exception:
                pass
        elif action == "deny":
            await db.set_user_status(uid, "rejected")
            await callback.message.edit_reply_markup(reply_markup=None)
            await callback.answer("Отклонено")
            await callback.message.answer(f"Доступ отклонён для <code>{uid}</code>.", parse_mode="HTML")
            try:
                await bot.send_message(uid, "Заявка на доступ отклонена.")
            except Exception:
                pass

    @router.message(Command("balance"))
    async def cmd_balance(message: Message) -> None:
        if not await is_allowed(message.from_user.id):
            await message.answer("Сначала дождитесь одобрения заявки через /start.")
            return
        points = await db.get_points(message.from_user.id)
        await message.answer(f"Твой баланс: <b>{points}</b> баллов", parse_mode="HTML")

    @router.message(Command("add_points"))
    async def cmd_add_points(message: Message) -> None:
        if not is_admin(message.from_user.id):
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
        if not await is_allowed(callback.from_user.id):
            await callback.answer("Доступ ещё не одобрен", show_alert=True)
            return
        await callback.message.edit_text("Главное меню:", reply_markup=main_menu_kb())
        await callback.answer()

    @router.callback_query(F.data == "points:show")
    async def cb_points(callback: CallbackQuery, bot: Bot) -> None:
        if not await is_allowed(callback.from_user.id):
            await callback.answer("Доступ ещё не одобрен", show_alert=True)
            return
        await notify_admin_button(bot, callback, "Мои баллы")
        points = await db.get_points(callback.from_user.id)
        await callback.answer(f"Твой баланс: {points}", show_alert=True)

    @router.callback_query(F.data == "quest:today")
    async def cb_quest_today(callback: CallbackQuery, bot: Bot) -> None:
        if not await is_allowed(callback.from_user.id):
            await callback.answer("Доступ ещё не одобрен", show_alert=True)
            return
        await notify_admin_button(bot, callback, "Задание на сегодня")
        now = today_in_tz()
        quest = QUESTS.get(now.day) if now.month == TARGET_MONTH and START_DAY <= now.day <= END_DAY else None

        if quest and quest.body.strip():
            date_str = f"{now.day} {MONTHS_RU[now.month - 1]}"
            title_part = f" — {html.escape(quest.title)}" if quest.title.strip() else ""
            text = (
                f"<b>{html.escape(date_str)}{title_part}</b> "
                f"(+{quest.points} баллов)\n\n{html.escape(quest.body)}\n\n"
                "Отправь ответ следующим сообщением (текст, фото или голос) — "
                "всё должно быть в одном сообщении, а не разбивкой на несколько."
            )
        elif now.month == TARGET_MONTH and now.day < START_DAY:
            text = f"Календарь стартует {START_DAY} {MONTHS_RU[TARGET_MONTH - 1]}."
        else:
            text = "Сегодня активного задания нет. Загляни завтра."

        await callback.message.answer(text, parse_mode="HTML", reply_markup=main_menu_kb())
        await callback.answer()

    @router.callback_query(F.data == "shop:open")
    async def cb_shop(callback: CallbackQuery, bot: Bot) -> None:
        if not await is_allowed(callback.from_user.id):
            await callback.answer("Доступ ещё не одобрен", show_alert=True)
            return
        await notify_admin_button(bot, callback, "Магазин")
        await callback.message.edit_text(
            "Магазин пока закрыт на учет",
            reply_markup=shop_kb(),
        )
        await callback.answer()

    @router.callback_query(F.data.startswith("buy:"))
    async def cb_buy(callback: CallbackQuery, bot: Bot) -> None:
        if not await is_allowed(callback.from_user.id):
            await callback.answer("Доступ ещё не одобрен", show_alert=True)
            return
        code = callback.data.split(":", 1)[1]
        reward = REWARDS.get(code)
        if not reward:
            await callback.answer("Награда не найдена", show_alert=True)
            return

        ok, balance = await db.redeem_reward(callback.from_user.id, reward.code, reward.cost)
        if not ok:
            await callback.answer(
                f"Не хватает баллов: нужно {reward.cost}, есть {balance}.",
                show_alert=True,
            )
            return

        await callback.answer("Награда оформлена!", show_alert=True)
        await callback.message.answer(
            f"Ты обменяла баллы на: <b>{html.escape(reward.title)}</b>. Остаток: <b>{balance}</b>.",
            parse_mode="HTML",
        )
        await bot.send_message(
            config.admin_id,
            f"Обмен награды: {callback.from_user.full_name} ({callback.from_user.id}) -> {reward.title} (-{reward.cost} б.)",
        )

    @router.callback_query(F.data.startswith("approve:"))
    async def cb_approve(callback: CallbackQuery, bot: Bot) -> None:
        if not is_admin(callback.from_user.id):
            await callback.answer("Только для администратора", show_alert=True)
            return

        _, uid_s, month_s, day_s, pts_s = callback.data.split(":")
        uid, month, day, pts = int(uid_s), int(month_s), int(day_s), int(pts_s)
        awarded, balance = await db.approve_day(uid, month, day, pts)
        if not awarded:
            await callback.answer("Баллы за этот день уже начислены", show_alert=True)
            return

        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.answer(f"Начислено +{pts} баллов")
        await bot.send_message(
            uid,
            f"Задание за {day} {MONTHS_RU[month - 1]} засчитано! +{pts} баллов (баланс: {balance}).",
        )

    @router.message()
    async def on_submission(message: Message, bot: Bot) -> None:
        user = message.from_user
        if is_admin(user.id):
            return

        await db.upsert_user(user.id, user.full_name, user.username)
        if not await is_allowed(user.id):
            await message.answer("Доступ к отправке ответов пока не открыт. Нажми /start.")
            return

        now = today_in_tz()
        day = now.day if now.month == TARGET_MONTH and now.day in QUESTS else START_DAY
        quest = QUESTS.get(day, QUESTS[START_DAY])
        await db.mark_submitted(user.id, TARGET_MONTH, quest.day)

        header = (
            f"Ответ от <b>{html.escape(user.full_name)}</b> "
            f"(id: <code>{user.id}</code>) по дню {quest.day}:"
        )
        await bot.send_message(
            config.admin_id,
            header,
            parse_mode="HTML",
            reply_markup=approve_quest_kb(user.id, TARGET_MONTH, quest.day, quest.points),
        )
        await bot.forward_message(config.admin_id, message.chat.id, message.message_id)
        await message.answer("Ответ отправлен на проверку. Как проверю — начислю баллы.")

    return router
