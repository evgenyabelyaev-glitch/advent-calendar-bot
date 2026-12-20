from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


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
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Назад", callback_data="menu:home")],
        ]
    )
