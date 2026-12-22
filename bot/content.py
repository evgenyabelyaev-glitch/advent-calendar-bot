from __future__ import annotations

from dataclasses import dataclass

TARGET_MONTH = 12
START_DAY = 20
END_DAY = 31


@dataclass(frozen=True)
class Reward:
    code: str
    category: str
    title: str
    cost: int
    description: str
    limit_per_user: int = 1


REWARDS: dict[str, Reward] = {
    "rink_date": Reward(
        code="rink_date",
        category="Мелочь",
        title="Поход на каток",
        cost=2,
        description="Сопровождается вкусным напитком и каким-нибудь угощением",
        limit_per_user=1,
    ),
    "marketplace_trifle": Reward(
        code="marketplace_trifle",
        category="Мелочь",
        title="Мелочь с WB/OZON/YM",
        cost=2,
        description="Если ты давно хотела какую-нибудь фигню, но было жалко денег",
        limit_per_user=1,
    ),
    "trifle_kaifl": Reward(
        code="trifle_kaifl",
        category="Средний",
        title="Все вкусы трайфл-кайфл",
        cost=4,
        description="Ты заказываешь у меня трайфл и я привожу тебе тогда, когда захотелось",
        limit_per_user=1,
    ),
    "dinner_delivery": Reward(
        code="dinner_delivery",
        category="Средний",
        title="Ужин без повода",
        cost=4,
        description="Закажу тебе любую доставку на ужин",
        limit_per_user=1,
    ),
    "pig_cafe": Reward(
        code="pig_cafe",
        category="Крупный",
        title="Поход в пиг-кафе",
        cost=8,
        description="Сходим к твоим друзьям в гости и покормим их чем-то вкусным",
        limit_per_user=1,
    ),
    "planetarium_dinner": Reward(
        code="planetarium_dinner",
        category="Крупный",
        title="Планетарий + ужин",
        cost=8,
        description="Посмотрим на звезды, а потом покушаем где ты захочешь",
        limit_per_user=1,
    ),
    "gold_apple_cart": Reward(
        code="gold_apple_cart",
        category="ТОП",
        title="Корзина в Золотом яблоке",
        cost=10,
        description="Оплачу тебе корзину до 5 000 руб.",
        limit_per_user=1,
    ),
    "ski_resort": Reward(
        code="ski_resort",
        category="ТОП",
        title="Горнолыжный курорт",
        cost=10,
        description="Вечер на лыжах",
        limit_per_user=1,
    ),
}

QUESTS: dict[int, dict[str, str]] = {
    day: {
        "title": f"День {day}",
        "prompt": (
            f"Задание на {day} декабря. Напиши короткий ответ (1 балл) "
            f"или пришли фото/видео/голосовое (2 балла)."
        ),
    }
    for day in range(START_DAY, END_DAY + 1)
}


def get_reward(code: str) -> Reward | None:
    return REWARDS.get(code)


def list_rewards_grouped() -> list[tuple[str, list[Reward]]]:
    order = ["Мелочь", "Средний", "Крупный", "ТОП"]
    grouped: list[tuple[str, list[Reward]]] = []
    for cat in order:
        items = [r for r in REWARDS.values() if r.category == cat]
        if items:
            grouped.append((cat, items))
    return grouped


def format_shop_text(points: int) -> str:
    lines = [f"Магазин призов (твой баланс: {points} б.)\n"]
    for cat, items in list_rewards_grouped():
        lines.append(f"{cat}:")
        for r in items:
            lines.append(f"• {r.title} — {r.cost} б. ({r.description})")
        lines.append("")
    return "\n".join(lines).strip()
