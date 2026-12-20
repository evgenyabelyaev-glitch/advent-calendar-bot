from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from bot.content import REWARDS


def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Задание на сегодня", callback_data="quest:today")],
            [
                InlineKeyboardButton(text="Мои баллы", callback_data="points:show"),
                InlineKeyboardButton(text="Магазин", callback_data="shop:open"),
            ],
        ]
    )


def approve_quest_kb(user_id: int, month: int, day: int, points: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"Засчитать +{points} баллов",
                    callback_data=f"approve:{user_id}:{month}:{day}:{points}",
                )
            ]
        ]
    )


def shop_kb() -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"{r.title} — {r.cost} б.",
                callback_data=f"buy:{r.code}",
            )
        ]
        for r in REWARDS.values()
    ]
    rows.append([InlineKeyboardButton(text="Назад", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
