from __future__ import annotations

from dataclasses import dataclass

START_DAY = 23
END_DAY = 31
TARGET_MONTH = 12


@dataclass(frozen=True)
class Reward:
    code: str
    title: str
    category: str
    cost: int
    description: str
    limit_per_user: int = 1


REWARDS: tuple[Reward, ...] = (
    Reward(
        code="rink_date",
        title="Вылазка на каток",
        category="Разминка",
        cost=2,
        description="Совместный поход на каток без лишнего пафоса.",
        limit_per_user=1,
    ),
    Reward(
        code="marketplace_trifle",
        title="Мелочь с маркетплейса",
        category="Разминка",
        cost=2,
        description="Небольшой полезный или забавный предмет с маркетплейса.",
        limit_per_user=2,
    ),
    Reward(
        code="trifle_kaifl",
        title="Трайфл-кайф",
        category="База",
        cost=4,
        description="Порция вкусного десерта/трайфла.",
        limit_per_user=2,
    ),
    Reward(
        code="dinner_delivery",
        title="Доставка ужина",
        category="База",
        cost=4,
        description="Ужин с доставкой на выбор.",
        limit_per_user=2,
    ),
    Reward(
        code="pig_cafe",
        title="Кафе с поросятами",
        category="Крупное",
        cost=8,
        description="Поход в кафе с мини-пигами.",
        limit_per_user=1,
    ),
    Reward(
        code="planetarium_dinner",
        title="Планетарий + ужин",
        category="Крупное",
        cost=8,
        description="Вечерний сеанс в планетарии и ужин после.",
        limit_per_user=1,
    ),
    Reward(
        code="gold_apple_cart",
        title="Корзина в Золотом Яблоке",
        category="Топ",
        cost=10,
        description="Подборка средств/мелочей из Золотого Яблока на согласованный лимит.",
        limit_per_user=1,
    ),
    Reward(
        code="ski_resort",
        title="Вечер на горнолыжке",
        category="Топ",
        cost=10,
        description="Выезд на склон/базу отдыха на вечер.",
        limit_per_user=1,
    ),
)

REWARDS_BY_CODE: dict[str, Reward] = {r.code: r for r in REWARDS}


QUESTS: dict[int, dict[str, str]] = {
    23: {
        "title": "День 23 — Музыкальное задание",
        "prompt": (
            "Сегодня музыкальное задание! Включи по дороге на работу любимый "
            "новогодний трек. За название 1 балл, за фото трека в машине "
            "+1 дополнительный балл."
        ),
    },
    24: {
        "title": "День 24 — Фотозадание",
        "prompt": (
            "Фотозадание! Покажи мне, как украсила своё рабочее место. "
            "За выполнение +2 балла."
        ),
    },
    25: {
        "title": "День 25 — Угадай фильм/сериал по эмодзи",
        "prompt": (
            "Угадай фильм/сериал по эмодзи\n"
            "1.🎄🐈🧣🎸\n"
            "2.🏠👦🪤🎄\n"
            "3. 🪖🏕️🫡📺"
        ),
    },
    26: {
        "title": "День 26 — День угощений!",
        "prompt": (
            "Угости кошек чем-то вкусным, а сама скушай пару мандаринок!"
            "Если их нет, то могу заказать тебе доставку"
            "За участие +2 балла."
        ),
    },
    27: {
        "title": "День 27 — Доброе дело!",
        "prompt": (
            "Хочу подарить коту со стоянки тёплую лежанку, "
            "чтобы у него было своё место, но я не справлюсь без твоей помощи! "
            "За участие +3 балла."
        ),
    },
    28: {
        "title": "День 28 — Свободный день",
        "prompt": (
            ""
        ),
    },
    29: {
        "title": "День 29 — Свободный день",
        "prompt": (
            ""
        ),
    },
    30: {
        "title": "День 30 — Свободный день",
        "prompt": (
            ""
        ),
    },
    31: {
        "title": "День 31 — Финал",
        "prompt": (
            "Сегодня задание простое: выбрать подарки из магазина и хорошо "
            "провести новогоднюю ночь!"
        ),
    },
}


def get_reward(code: str) -> Reward | None:
    return REWARDS_BY_CODE.get(code)


def format_shop_text(points: int) -> str:
    lines = [f"Магазин призов (твой баланс: {points} б.):\n"]
    for reward in REWARDS:
        mark = "✅" if points >= reward.cost else "🔒"
        lines.append(
            f"{mark} <b>{reward.title}</b> [{reward.category}] — {reward.cost} б.\n"
            f"    {reward.description}"
        )
    return "\n".join(lines)
