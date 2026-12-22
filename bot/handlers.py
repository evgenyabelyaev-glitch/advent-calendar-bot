from __future__ import annotations

import logging
from datetime import datetime

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from bot.config import Config
from bot.content import END_DAY, QUESTS, REWARDS, START_DAY, TARGET_MONTH
from bot.db import Database
from bot.keyboards import approval_kb, main_menu_kb, shop_kb


def _is_admin(user_id: int | None, admin_id: int) -> bool:
    return user_id is not None and user_id == admin_id


def _format_user_label(event: Message | CallbackQuery) -> str:
    actor = event.from_user
    if not actor:
        return "unknown"
    username = f"@{actor.username}" if actor.username else "без username"
    return f"{actor.full_name} ({username}, id={actor.id})"


def build_router(config: Config, db: Database) -> Router:
    router = Router()

    async def _ensure_approved(event: Message | CallbackQuery, bot: Bot) -> bool:
        actor = event.from_user
        if not actor:
            return False

        if _is_admin(actor.id, config.admin_id):
            return True

        status = await db.get_user_status(actor.id)
        if status == "approved":
            return True

        await db.upsert_user(actor.id, actor.full_name, actor.username)
        text_denied = (
            "Доступ к боту закрыт. Заявка отправлена администратору."
            if status != "rejected"
            else "Доступ отклонён администратором."
        )

        if isinstance(event, Message):
            await event.answer(text_denied)
        else:
            await event.answer(text_denied, show_alert=True)

        if status != "rejected":
            try:
                await bot.send_message(
                    config.admin_id,
                    (
                        "Новая заявка на доступ:\n"
                        f"Пользователь: {actor.full_name}\n"
                        f"Username: @{actor.username if actor.username else '—'}\n"
                        f"ID: <code>{actor.id}</code>"
                    ),
                    parse_mode="HTML",
                    reply_markup=approval_kb(actor.id),
                )
            except Exception as exc:
                logging.warning("Не удалось уведомить админа о заявке %s: %s", actor.id, exc)

        return False

    @router.message(Command("start"))
    async def cmd_start(message: Message, bot: Bot) -> None:
        if not message.from_user:
            return

        actor = message.from_user
        await db.upsert_user(actor.id, actor.full_name, actor.username)

        if not _is_admin(actor.id, config.admin_id):
            status = await db.get_user_status(actor.id)
            if status != "approved":
                await _ensure_approved(message, bot)
                return

        await message.answer(
            "Добро пожаловать в Адвент-календарь! Выбери действие в меню.",
            reply_markup=main_menu_kb(),
        )

    @router.message(Command("allow"))
    async def cmd_allow(message: Message, bot: Bot) -> None:
        if not message.from_user or not _is_admin(message.from_user.id, config.admin_id):
            return

        parts = (message.text or "").split()
        if len(parts) != 2:
            await message.answer("Формат: <code>/allow &lt;user_id&gt;</code>", parse_mode="HTML")
            return

        try:
            target_id = int(parts[1])
        except ValueError:
            await message.answer("<code>user_id</code> должен быть числом.", parse_mode="HTML")
            return

        await db.set_user_status(target_id, "approved")
        await message.answer(f"Доступ выдан пользователю <code>{target_id}</code>.", parse_mode="HTML")
        try:
            await bot.send_message(
                target_id,
                "Администратор одобрил доступ к боту. Нажми /start или выбери кнопку меню.",
                reply_markup=main_menu_kb(),
            )
        except Exception as exc:
            logging.warning("Не удалось уведомить пользователя %s: %s", target_id, exc)

    @router.message(Command("deny"))
    async def cmd_deny(message: Message, bot: Bot) -> None:
        if not message.from_user or not _is_admin(message.from_user.id, config.admin_id):
            return

        parts = (message.text or "").split()
        if len(parts) != 2:
            await message.answer("Формат: <code>/deny &lt;user_id&gt;</code>", parse_mode="HTML")
            return

        try:
            target_id = int(parts[1])
        except ValueError:
            await message.answer("<code>user_id</code> должен быть числом.", parse_mode="HTML")
            return

        await db.set_user_status(target_id, "rejected")
        await message.answer(f"Доступ отклонён для <code>{target_id}</code>.", parse_mode="HTML")
        try:
            await bot.send_message(target_id, "Доступ к боту отклонён администратором.")
        except Exception as exc:
            logging.warning("Не удалось уведомить пользователя %s: %s", target_id, exc)

    @router.message(Command("points", "add_points"))
    async def cmd_adjust_points(message: Message, bot: Bot) -> None:
        if not message.from_user or not _is_admin(message.from_user.id, config.admin_id):
            return

        parts = (message.text or "").split()
        if len(parts) != 3:
            await message.answer(
                "Формат: <code>/points &lt;user_id&gt; &lt;delta&gt;</code>\n"
                "Пример: <code>/points 7891228883 2</code> или <code>/points 7891228883 -1</code>",
                parse_mode="HTML",
            )
            return

        try:
            target_id = int(parts[1])
            delta = int(parts[2])
        except ValueError:
            await message.answer(
                "<code>user_id</code> и <code>delta</code> должны быть целыми числами.",
                parse_mode="HTML",
            )
            return

        if delta == 0:
            await message.answer("Изменение баллов не может быть равно 0.")
            return

        new_balance = await db.add_points(target_id, delta)
        await message.answer(
            f"Готово: пользователю <code>{target_id}</code> изменено на <b>{delta:+d}</b>.\n"
            f"Текущий баланс пользователя: <b>{new_balance}</b>",
            parse_mode="HTML",
        )

        try:
            await bot.send_message(
                target_id,
                f"Администратор изменил твой баланс на {delta:+d}. Твой баланс: {new_balance}",
                reply_markup=main_menu_kb(),
            )
        except Exception as exc:
            logging.warning("Не удалось уведомить пользователя %s о баллах: %s", target_id, exc)

    @router.message(Command("set_points"))
    async def cmd_set_points(message: Message, bot: Bot) -> None:
        if not message.from_user or not _is_admin(message.from_user.id, config.admin_id):
            return

        parts = (message.text or "").split()
        if len(parts) != 3:
            await message.answer(
                "Формат: <code>/set_points &lt;user_id&gt; &lt;value&gt;</code>",
                parse_mode="HTML",
            )
            return

        try:
            target_id = int(parts[1])
            value = int(parts[2])
        except ValueError:
            await message.answer(
                "<code>user_id</code> и <code>value</code> должны быть целыми числами.",
                parse_mode="HTML",
            )
            return

        if value < 0:
            await message.answer("Баланс не может быть отрицательным.")
            return

        current = await db.get_points(target_id)
        delta = value - current
        new_balance = await db.add_points(target_id, delta) if delta != 0 else current
        await message.answer(
            f"Баланс пользователя <code>{target_id}</code> установлен в <b>{new_balance}</b>.",
            parse_mode="HTML",
        )

        try:
            await bot.send_message(
                target_id,
                f"Администратор обновил баланс. Твой баланс: {new_balance}",
                reply_markup=main_menu_kb(),
            )
        except Exception as exc:
            logging.warning("Не удалось уведомить пользователя %s о новом балансе: %s", target_id, exc)

    @router.callback_query(F.data.startswith("auth:"))
    async def cb_auth_decision(callback: CallbackQuery, bot: Bot) -> None:
        if not callback.from_user or not _is_admin(callback.from_user.id, config.admin_id):
            await callback.answer("Недостаточно прав.", show_alert=True)
            return

        _, action, raw_id = (callback.data or "").split(":", 2)
        target_id = int(raw_id)

        if action == "allow":
            await db.set_user_status(target_id, "approved")
            if callback.message:
                await callback.message.edit_text(
                    f"Доступ выдан пользователю <code>{target_id}</code>.",
                    parse_mode="HTML",
                )
            await callback.answer("Доступ выдан")
            try:
                await bot.send_message(
                    target_id,
                    "Доступ одобрен! Нажми /start или выбери кнопку меню.",
                    reply_markup=main_menu_kb(),
                )
            except Exception as exc:
                logging.warning("Не удалось уведомить пользователя %s: %s", target_id, exc)
        else:
            await db.set_user_status(target_id, "rejected")
            if callback.message:
                await callback.message.edit_text(
                    f"Доступ отклонён для <code>{target_id}</code>.",
                    parse_mode="HTML",
                )
            await callback.answer("Доступ отклонён")
            try:
                await bot.send_message(target_id, "Доступ к боту отклонён администратором.")
            except Exception as exc:
                logging.warning("Не удалось уведомить пользователя %s: %s", target_id, exc)

    @router.message(F.text == "Задание дня")
    async def btn_quest(message: Message, bot: Bot) -> None:
        if not await _ensure_approved(message, bot):
            return

        now = datetime.now(config.tz)
        day = now.day
        is_active = (
            now.month == TARGET_MONTH
            and START_DAY <= day <= END_DAY
            and day in QUESTS
            and QUESTS[day].body.strip()
        )
        if not is_active:
            await message.answer("Сегодня активного задания нет.", reply_markup=main_menu_kb())
            return

        quest = QUESTS[day]
        await message.answer(
            f"<b>День {day} — {quest.title}</b>\n\n{quest.body}",
            parse_mode="HTML",
            reply_markup=main_menu_kb(),
        )

    @router.message(F.text == "Сдать задание")
    async def btn_submit_quest(message: Message, bot: Bot) -> None:
        if not await _ensure_approved(message, bot) or not message.from_user:
            return

        now = datetime.now(config.tz)
        day = now.day
        await db.mark_submitted(message.from_user.id, now.month, day)
        await message.answer(
            f"Отметка за {day}.{now.month:02d} отправлена администратору на проверку.",
            reply_markup=main_menu_kb(),
        )
        try:
            await bot.send_message(
                config.admin_id,
                (
                    f"Сдача задания: {_format_user_label(message)}\n"
                    f"Дата: {day}.{now.month:02d}\n"
                    f"Начислить балл: <code>/points {message.from_user.id} 1</code>"
                ),
                parse_mode="HTML",
            )
        except Exception as exc:
            logging.warning("Не удалось отправить уведомление админу: %s", exc)

    @router.message(F.text == "Баланс")
    async def btn_balance(message: Message, bot: Bot) -> None:
        if not await _ensure_approved(message, bot) or not message.from_user:
            return

        points = await db.get_points(message.from_user.id)
        await message.answer(f"Твой баланс: {points}", reply_markup=main_menu_kb())

    @router.message(F.text == "Магазин")
    async def btn_shop(message: Message, bot: Bot) -> None:
        if not await _ensure_approved(message, bot):
            return

        await message.answer("Магазин наград:", reply_markup=shop_kb(REWARDS))

    @router.callback_query(F.data.startswith("buy:"))
    async def cb_buy_reward(callback: CallbackQuery, bot: Bot) -> None:
        if not await _ensure_approved(callback, bot) or not callback.from_user:
            return

        code = (callback.data or "").split(":", 1)[1]
        reward = REWARDS.get(code)
        if not reward:
            await callback.answer("Награда не найдена.", show_alert=True)
            return

        ok, balance = await db.redeem_reward(callback.from_user.id, code, reward.cost)
        if not ok:
            await callback.answer(f"Недостаточно баллов. Твой баланс: {balance}", show_alert=True)
            return

        await callback.answer("Куплено!")
        if callback.message:
            await callback.message.answer(
                f"Ты обменял баллы на «{reward.title}». Твой баланс: {balance}",
                reply_markup=main_menu_kb(),
            )
        try:
            await bot.send_message(
                config.admin_id,
                f"Покупка в магазине: {_format_user_label(callback)} -> {reward.title} (-{reward.cost})",
            )
        except Exception as exc:
            logging.warning("Не удалось уведомить админа о покупке: %s", exc)

    return router
