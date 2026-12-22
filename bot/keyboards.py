from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)


def main_menu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Задание дня"), KeyboardButton(text="Сдать задание")],
            [KeyboardButton(text="Баланс"), KeyboardButton(text="Магазин")],
        ],
        resize_keyboard=True,
    )


def approval_kb(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Одобрить", callback_data=f"auth:allow:{user_id}"),
                InlineKeyboardButton(text="Отклонить", callback_data=f"auth:deny:{user_id}"),
            ]
        ]
    )


def shop_kb(rewards: dict) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for code, reward in rewards.items():
        title = getattr(reward, "title", str(code))
        cost = getattr(reward, "cost", 0)
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{title} — {cost} б.",
                    callback_data=f"buy:{code}",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)
