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


def user_access_kb(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Одобрить", callback_data=f"access:allow:{user_id}"),
                InlineKeyboardButton(text="Отклонить", callback_data=f"access:deny:{user_id}"),
            ]
        ]
    )


def shop_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Назад", callback_data="menu:home")],
        ]
    )
