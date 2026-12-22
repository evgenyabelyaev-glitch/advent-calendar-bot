from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from bot.content import REWARDS

BTN_DAILY_QUEST = "Задание дня"
BTN_SUBMIT_QUEST = "Сдать задание"
BTN_BALANCE = "Баланс"
BTN_SHOP = "Магазин"

MENU_BUTTONS: frozenset[str] = frozenset(
    {
        BTN_DAILY_QUEST,
        BTN_SUBMIT_QUEST,
        BTN_BALANCE,
        BTN_SHOP,
    }
)


def main_reply_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=BTN_DAILY_QUEST),
                KeyboardButton(text=BTN_SUBMIT_QUEST),
            ],
            [
                KeyboardButton(text=BTN_BALANCE),
                KeyboardButton(text=BTN_SHOP),
            ],
        ],
        resize_keyboard=True,
    )


def main_menu_inline_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Задания", callback_data="menu:quests")],
            [InlineKeyboardButton(text="Магазин", callback_data="menu:shop")],
            [InlineKeyboardButton(text="Мои покупки", callback_data="menu:orders")],
        ]
    )


def back_to_main_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Назад", callback_data="menu:main")],
        ]
    )


def shop_kb(points: int) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for reward in REWARDS:
        mark = "✅" if points >= reward.cost else "🔒"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{mark} {reward.title} ({reward.cost} б.)",
                    callback_data=f"shop_ask:{reward.code}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="Назад", callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def confirm_buy_kb(reward_code: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Подтвердить покупку",
                    callback_data=f"shop_buy:{reward_code}",
                )
            ],
            [InlineKeyboardButton(text="Назад в магазин", callback_data="menu:shop")],
        ]
    )
