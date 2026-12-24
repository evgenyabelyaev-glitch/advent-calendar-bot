from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, Message

from bot import config as bot_config
from bot import db
from bot.content import (
    END_DAY,
    QUESTS,
    START_DAY,
    TARGET_MONTH,
    format_shop_text,
    get_reward,
)
from bot.keyboards import (
    BTN_BALANCE,
    BTN_DAILY_QUEST,
    BTN_SHOP,
    BTN_SUBMIT_QUEST,
    MENU_BUTTONS,
    back_to_main_kb,
    confirm_buy_kb,
    main_menu_inline_kb,
    main_reply_kb,
    shop_kb,
)

logger = logging.getLogger(__name__)


def _extract_ids_from_source(source: Any) -> set[int]:
    if source is None:
        return set()

    raw = None
    for attr in ("ADMIN_IDS", "admin_ids", "ADMIN_ID", "admin_id"):
        if hasattr(source, attr):
            raw = getattr(source, attr)
            break

    if raw is None and isinstance(source, dict):
        for key in ("ADMIN_IDS", "admin_ids", "ADMIN_ID", "admin_id"):
            if key in source:
                raw = source[key]
                break

    if raw is None:
        return set()

    if isinstance(raw, (int, str)):
        items = [raw]
    elif isinstance(raw, (list, tuple, set, frozenset)):
        items = list(raw)
    else:
        return set()

    result: set[int] = set()
    for item in items:
        if item is None:
            continue
        for part in str(item).split(","):
            part = part.strip()
            if part.lstrip("-").isdigit():
                result.add(int(part))
    return result


def _load_admin_ids(config: Any = None) -> set[int]:
    for candidate in (
        config,
        bot_config,
        getattr(bot_config, "config", None),
        getattr(bot_config, "settings", None),
    ):
        ids = _extract_ids_from_source(candidate)
        if ids:
            return ids
    return set()


ADMIN_IDS: set[int] = _load_admin_ids()


def _is_admin(user_id: int | None) -> bool:
    return user_id is not None and user_id in ADMIN_IDS


def _current_quest() -> dict[str, str] | None:
    now = datetime.now(ZoneInfo("Europe/Moscow"))
    if now.month == TARGET_MONTH:
        day = max(START_DAY, min(END_DAY, now.day))
    else:
        day = START_DAY
    return QUESTS.get(day) or next(iter(QUESTS.values()), None)


async def _get_points(database: Any, user_id: int) -> int:
    for attr in ("get_user_points", "get_points", "get_balance"):
        fn = getattr(database, attr, None)
        if callable(fn):
            val = await fn(user_id)
            return int(val or 0)
    return 0


async def _get_redemptions(database: Any, user_id: int) -> list[dict[str, Any]]:
    fn = getattr(database, "get_user_redemptions", None)
    if callable(fn):
        rows = await fn(user_id)
        return list(rows or [])
    return []


async def _count_redemptions(database: Any, user_id: int, reward_code: str) -> int:
    fn = getattr(database, "count_user_redemptions", None)
    if callable(fn):
        val = await fn(user_id, reward_code)
        return int(val or 0)
    return 0


async def _notify_admins(bot: Any, text: str) -> None:
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, text)
        except Exception:
            logger.exception("Failed to notify admin %s", admin_id)


def build_router(config: Any = None, database: Any = None) -> Router:
    global ADMIN_IDS
    loaded_admins = _load_admin_ids(config)
    if loaded_admins:
        ADMIN_IDS = loaded_admins

    active_db = database if database is not None else db
    router = Router()

    @router.message(CommandStart())
    async def cmd_start(message: Message) -> None:
        user = message.from_user
        if user is None:
            return

        status = await active_db.upsert_user_and_get_status(
            user_id=user.id,
            username=user.username,
            full_name=user.full_name,
            default_status="approved" if _is_admin(user.id) else "pending",
        )

        if status == "pending":
            await message.answer("Заявка на доступ отправлена. Жди подтверждения.")
            await _notify_admins(
                message.bot,
                f"Новая заявка: {user.full_name} (@{user.username or '-'}) | ID: {user.id}\n"
                f"Одобрить: /allow {user.id}\nОтклонить: /deny {user.id}",
            )
            return

        if status == "rejected":
            await message.answer("Доступ закрыт.")
            return

        points = await _get_points(active_db, user.id)
        await message.answer(
            f"Адвент-календарь ({START_DAY}–{END_DAY}.{TARGET_MONTH:02d}).\n"
            f"Твой баланс: {points} б.",
            reply_markup=main_reply_kb(),
        )

    @router.message(Command("allow"))
    async def cmd_allow(message: Message) -> None:
        if not _is_admin(message.from_user.id if message.from_user else None):
            return
        parts = (message.text or "").split()
        if len(parts) < 2 or not parts[1].isdigit():
            await message.answer("Формат: /allow <user_id>")
            return
        target_id = int(parts[1])
        await active_db.set_user_status(target_id, "approved")
        await message.answer(f"Пользователь {target_id} одобрен.")
        try:
            await message.bot.send_message(
                target_id,
                "Доступ открыт! Нажми /start.",
                reply_markup=main_reply_kb(),
            )
        except Exception:
            logger.exception("Failed to notify user %s", target_id)

    @router.message(Command("deny"))
    async def cmd_deny(message: Message) -> None:
        if not _is_admin(message.from_user.id if message.from_user else None):
            return
        parts = (message.text or "").split()
        if len(parts) < 2 or not parts[1].isdigit():
            await message.answer("Формат: /deny <user_id>")
            return
        target_id = int(parts[1])
        await active_db.set_user_status(target_id, "rejected")
        await message.answer(f"Пользователь {target_id} отклонён.")

    @router.message(Command("points", "add_points"))
    async def cmd_add_points(message: Message) -> None:
        if not _is_admin(message.from_user.id if message.from_user else None):
            return
        parts = (message.text or "").split()
        if len(parts) < 3 or not parts[1].isdigit():
            await message.answer("Формат: /points <user_id> <delta>")
            return
        target_id = int(parts[1])
        try:
            delta = int(parts[2])
        except ValueError:
            await message.answer("Дельта должна быть целым числом.")
            return

        new_points = await active_db.adjust_user_points(target_id, delta)
        if new_points is None:
            await message.answer("Пользователь не найден.")
            return

        await message.answer(f"Баланс {target_id}: {new_points} б. (изменение {delta:+d}).")
        try:
            await message.bot.send_message(
                target_id,
                f"Начисление/корректировка баллов ({delta:+d}). Твой баланс: {new_points} б.",
            )
        except Exception:
            logger.exception("Failed to notify user %s", target_id)

    @router.message(Command("set_points"))
    async def cmd_set_points(message: Message) -> None:
        if not _is_admin(message.from_user.id if message.from_user else None):
            return
        parts = (message.text or "").split()
        if len(parts) < 3 or not parts[1].isdigit():
            await message.answer("Формат: /set_points <user_id> <value>")
            return
        target_id = int(parts[1])
        try:
            value = max(0, int(parts[2]))
        except ValueError:
            await message.answer("Значение должно быть целым числом.")
            return

        new_points = await active_db.set_user_points(target_id, value)
        if new_points is None:
            await message.answer("Пользователь не найден.")
            return

        await message.answer(f"Баланс {target_id} выставлен в {new_points} б.")
        try:
            await message.bot.send_message(target_id, f"Твой баланс обновлён: {new_points} б.")
        except Exception:
            logger.exception("Failed to notify user %s", target_id)

    @router.message(Command("broadcast"))
    async def cmd_broadcast(message: Message) -> None:
        if not _is_admin(message.from_user.id if message.from_user else None):
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            await message.answer("Формат: /broadcast <текст сообщения>")
            return

        text = f"От администратора:\n\n{parts[1].strip()}"
        user_ids = await active_db.get_user_ids(statuses=("approved",))
        if not user_ids:
            await message.answer("Нет одобренных пользователей для рассылки.")
            return

        sent = 0
        failed = 0
        for uid in user_ids:
            try:
                await message.bot.send_message(uid, text)
                sent += 1
            except Exception:
                failed += 1
                logger.exception("Broadcast failed for user %s", uid)
            await asyncio.sleep(0.05)

        await message.answer(f"Рассылка завершена. Доставлено: {sent}, ошибок: {failed}.")

    @router.message(F.text == BTN_DAILY_QUEST)
    async def msg_daily_quest(message: Message) -> None:
        user = message.from_user
        if user is None or await active_db.get_user_status(user.id) != "approved":
            return
        quest = _current_quest()
        if not quest:
            await message.answer("Заданий пока нет.")
            return
        await message.answer(
            f"<b>{quest['title']}</b>\n{quest['prompt']}",
            parse_mode="HTML",
        )

    @router.message(F.text == BTN_SUBMIT_QUEST)
    async def msg_submit_hint(message: Message) -> None:
        user = message.from_user
        if user is None or await active_db.get_user_status(user.id) != "approved":
            return
        await message.answer(
            "Отправь следующим сообщением ответ текстом (1 б.) "
            "или фото/видео/голосовое (2 б.) — я передам на проверку."
        )

    @router.message(F.text == BTN_BALANCE)
    async def msg_balance(message: Message) -> None:
        user = message.from_user
        if user is None or await active_db.get_user_status(user.id) != "approved":
            return
        points = await _get_points(active_db, user.id)
        orders = await _get_redemptions(active_db, user.id)
        lines = [f"Твой баланс: {points} б."]
        if orders:
            lines.append("\nПокупки:")
            for row in orders:
                reward = get_reward(row["reward_code"])
                title = reward.title if reward else row["reward_code"]
                lines.append(f"• {title} — {row['cost']} б.")
        await message.answer("\n".join(lines))

    @router.message(F.text == BTN_SHOP)
    async def msg_shop(message: Message) -> None:
        user = message.from_user
        if user is None or await active_db.get_user_status(user.id) != "approved":
            return
        points = await _get_points(active_db, user.id)
        await message.answer(
            format_shop_text(points),
            parse_mode="HTML",
            reply_markup=shop_kb(points),
        )

    @router.callback_query(F.data == "menu:main")
    async def cb_main(callback: CallbackQuery) -> None:
        if callback.from_user is None or callback.message is None:
            return
        points = await _get_points(active_db, callback.from_user.id)
        await callback.message.edit_text(
            f"Адвент-календарь ({START_DAY}–{END_DAY}.{TARGET_MONTH:02d}).\n"
            f"Твой баланс: {points} б.",
            reply_markup=main_menu_inline_kb(),
        )
        await callback.answer()

    @router.callback_query(F.data == "menu:quests")
    async def cb_quests(callback: CallbackQuery) -> None:
        if callback.from_user is None or callback.message is None:
            return
        quest = _current_quest()
        if not quest:
            text = "Заданий пока нет."
        else:
            text = f"<b>{quest['title']}</b>\n{quest['prompt']}"
        await callback.message.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=back_to_main_kb(),
        )
        await callback.answer()

    @router.callback_query(F.data == "menu:shop")
    async def cb_shop(callback: CallbackQuery) -> None:
        if callback.from_user is None or callback.message is None:
            return
        points = await _get_points(active_db, callback.from_user.id)
        await callback.message.edit_text(
            format_shop_text(points),
            parse_mode="HTML",
            reply_markup=shop_kb(points),
        )
        await callback.answer()

    @router.callback_query(F.data == "menu:orders")
    async def cb_orders(callback: CallbackQuery) -> None:
        if callback.from_user is None or callback.message is None:
            return
        orders = await _get_redemptions(active_db, callback.from_user.id)
        if not orders:
            text = "Покупок пока нет."
        else:
            lines = ["Твои покупки:"]
            for row in orders:
                reward = get_reward(row["reward_code"])
                title = reward.title if reward else row["reward_code"]
                lines.append(f"• {title} — {row['cost']} б.")
            text = "\n".join(lines)
        await callback.message.edit_text(text, reply_markup=back_to_main_kb())
        await callback.answer()

    @router.callback_query(F.data.startswith("shop_ask:"))
    async def cb_shop_ask(callback: CallbackQuery) -> None:
        if callback.from_user is None or callback.message is None:
            return
        code = callback.data.split(":", 1)[1]
        reward = get_reward(code)
        if reward is None:
            await callback.answer("Приз не найден", show_alert=True)
            return

        points = await _get_points(active_db, callback.from_user.id)
        if points < reward.cost:
            await callback.answer(f"Не хватает баллов (нужно {reward.cost})", show_alert=True)
            return

        bought_count = await _count_redemptions(active_db, callback.from_user.id, reward.code)
        if bought_count >= reward.limit_per_user:
            await callback.answer("Лимит покупок для этого приза исчерпан", show_alert=True)
            return

        await callback.message.edit_text(
            f"Подтвердить покупку?\n\n"
            f"<b>{reward.title}</b> ({reward.category}) — {reward.cost} б.\n"
            f"{reward.description}\n\n"
            f"Баланс после покупки: {points - reward.cost} б.",
            parse_mode="HTML",
            reply_markup=confirm_buy_kb(reward.code),
        )
        await callback.answer()

    @router.callback_query(F.data.startswith("shop_buy:"))
    async def cb_shop_buy(callback: CallbackQuery) -> None:
        if callback.from_user is None or callback.message is None:
            return
        code = callback.data.split(":", 1)[1]
        reward = get_reward(code)
        if reward is None:
            await callback.answer("Приз не найден", show_alert=True)
            return

        result = await active_db.redeem_reward(
            user_id=callback.from_user.id,
            reward_code=reward.code,
            cost=reward.cost,
            limit_per_user=reward.limit_per_user,
        )

        if result["status"] == "insufficient_funds":
            await callback.answer("Недостаточно баллов", show_alert=True)
            return
        if result["status"] == "limit_reached":
            await callback.answer("Этот приз уже куплен", show_alert=True)
            return
        if result["status"] != "ok":
            await callback.answer("Не удалось оформить покупку", show_alert=True)
            return

        new_points = result["new_points"]
        await callback.message.edit_text(
            f"Куплено: <b>{reward.title}</b> (-{reward.cost} б.).\n"
            f"Остаток на балансе: {new_points} б.\n"
            f"Напишу тебе, чтобы договориться о деталях.",
            parse_mode="HTML",
            reply_markup=main_menu_inline_kb(),
        )
        await callback.answer("Покупка оформлена!")

        user = callback.from_user
        await _notify_admins(
            callback.bot,
            f"Покупка в магазине!\n"
            f"Пользователь: {user.full_name} (@{user.username or '-'}, ID: {user.id})\n"
            f"Приз: {reward.title} [{reward.category}] — {reward.cost} б.\n"
            f"Остаток: {new_points} б.",
        )

    @router.message(F.text | F.photo | F.video | F.voice | F.audio)
    async def handle_submission(message: Message) -> None:
        user = message.from_user
        if user is None:
            return
        if message.text:
            stripped = message.text.strip()
            if stripped.startswith("/") or stripped in MENU_BUTTONS:
                return
        if await active_db.get_user_status(user.id) != "approved":
            return

        kind = "текст"
        suggested = 1
        if message.photo:
            kind, suggested = "фото", 2
        elif message.video:
            kind, suggested = "видео", 2
        elif message.voice or message.audio:
            kind, suggested = "голосовое", 2

        await message.answer("Отчёт принят, отправлю на проверку.")
        await _notify_admins(
            message.bot,
            f"Отчёт ({kind}) от {user.full_name} (@{user.username or '-'}, ID: {user.id}).\n"
            f"Начислить: /points {user.id} {suggested}",
        )
        for admin_id in ADMIN_IDS:
            try:
                await message.bot.copy_message(
                    chat_id=admin_id,
                    from_chat_id=message.chat.id,
                    message_id=message.message_id,
                )
            except Exception:
                logger.exception("Failed to copy submission to admin %s", admin_id)

    return router
