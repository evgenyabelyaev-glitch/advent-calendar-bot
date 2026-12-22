from __future__ import annotations

import logging
from typing import Any

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot import config as bot_config
from bot import db
from bot.content import (
    END_DAY,
    QUESTS,
    REWARDS,
    START_DAY,
    TARGET_MONTH,
    format_shop_text,
    get_reward,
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
    result = _extract_ids_from_source(config)
    if result:
        return result

    result = _extract_ids_from_source(bot_config)
    if result:
        return result

    for attr in ("config", "settings"):
        nested = getattr(bot_config, attr, None)
        result = _extract_ids_from_source(nested)
        if result:
            return result

    return set()


ADMIN_IDS: set[int] = _load_admin_ids()


def _is_admin(user_id: int | None) -> bool:
    return user_id is not None and user_id in ADMIN_IDS


def _main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Задания", callback_data="menu:quests")],
            [InlineKeyboardButton(text="Магазин", callback_data="menu:shop")],
            [InlineKeyboardButton(text="Мои покупки", callback_data="menu:orders")],
        ]
    )


def _shop_kb(points: int) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for code, reward in REWARDS.items():
        mark = "✅" if points >= reward.cost else "🔒"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{mark} {reward.title} — {reward.cost} б.",
                    callback_data=f"shop_ask:{code}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="Назад", callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _confirm_buy_kb(code: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Подтвердить покупку", callback_data=f"shop_buy:{code}"),
                InlineKeyboardButton(text="Отмена", callback_data="menu:shop"),
            ]
        ]
    )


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

        points = await active_db.get_user_points(user.id)
        await message.answer(
            f"Адвент-календарь ({START_DAY}–{END_DAY}.{TARGET_MONTH:02d}).\n"
            f"Твой баланс: {points} б.",
            reply_markup=_main_menu_kb(),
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
            await message.bot.send_message(target_id, "Доступ открыт! Нажми /start.")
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

    @router.callback_query(F.data == "menu:main")
    async def cb_main(callback: CallbackQuery) -> None:
        if callback.from_user is None or callback.message is None:
            return
        points = await active_db.get_user_points(callback.from_user.id)
        await callback.message.edit_text(
            f"Адвент-календарь ({START_DAY}–{END_DAY}.{TARGET_MONTH:02d}).\n"
            f"Твой баланс: {points} б.",
            reply_markup=_main_menu_kb(),
        )
        await callback.answer()

    @router.callback_query(F.data == "menu:quests")
    async def cb_quests(callback: CallbackQuery) -> None:
        if callback.from_user is None or callback.message is None:
            return
        lines = ["Задания (текст — 1 б., фото/видео/гс — 2 б. по решению админа):"]
        for day, info in QUESTS.items():
            lines.append(f"• {info['title']} ({day}.{TARGET_MONTH:02d})")
        await callback.message.edit_text(
            "\n".join(lines),
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="Назад", callback_data="menu:main")]]
            ),
        )
        await callback.answer()

    @router.callback_query(F.data == "menu:shop")
    async def cb_shop(callback: CallbackQuery) -> None:
        if callback.from_user is None or callback.message is None:
            return
        points = await active_db.get_user_points(callback.from_user.id)
        await callback.message.edit_text(format_shop_text(points), reply_markup=_shop_kb(points))
        await callback.answer()

    @router.callback_query(F.data == "menu:orders")
    async def cb_orders(callback: CallbackQuery) -> None:
        if callback.from_user is None or callback.message is None:
            return
        orders = await active_db.get_user_redemptions(callback.from_user.id)
        if not orders:
            text = "Покупок пока нет."
        else:
            lines = ["Твои покупки:"]
            for row in orders:
                reward = get_reward(row["reward_code"])
                title = reward.title if reward else row["reward_code"]
                lines.append(f"• {title} — {row['cost']} б.")
            text = "\n".join(lines)
        await callback.message.edit_text(
            text,
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="Назад", callback_data="menu:main")]]
            ),
        )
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

        points = await active_db.get_user_points(callback.from_user.id)
        if points < reward.cost:
            await callback.answer(f"Не хватает баллов (нужно {reward.cost})", show_alert=True)
            return

        bought_count = await active_db.count_user_redemptions(callback.from_user.id, reward.code)
        if bought_count >= reward.limit_per_user:
            await callback.answer("Лимит покупок для этого приза исчерпан", show_alert=True)
            return

        await callback.message.edit_text(
            f"Подтвердить покупку?\n\n"
            f"<b>{reward.title}</b> ({reward.category}) — {reward.cost} б.\n"
            f"{reward.description}\n\n"
            f"Баланс после покупки: {points - reward.cost} б.",
            parse_mode="HTML",
            reply_markup=_confirm_buy_kb(reward.code),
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
            reply_markup=_main_menu_kb(),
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
        if user is None or (message.text and message.text.startswith("/")):
            return
        status = await active_db.get_user_status(user.id)
        if status != "approved":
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

    return router
