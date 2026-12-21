from dataclasses import dataclass


@dataclass(frozen=True)
class Quest:
    day: int
    title: str
    points: int
    body: str


@dataclass(frozen=True)
class Reward:
    code: str
    title: str
    cost: int


TARGET_MONTH = 12
START_DAY = 21
END_DAY = 31

MONTHS_RU = (
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)

QUESTS: dict[int, Quest] = {
    21: Quest(
        day=21,
        title="Начинаем подготовку",
        points=1,
        body=(
            "Напиши 3 вещи: 1. Самое хорошее воспоминание в этом году "
            "2. То, что хотела бы забрать с собой в следующий год "
            "3. То, что хотела бы оставить в этом году"
        ),
    ),
    22: Quest(day=22, title="Подготовка к празднику", points=2, body="Сфотографируй главную вещь, которая создает новогоднее настроение в этому году"),
    23: Quest(day=23, title="", points=1, body=""),
    24: Quest(day=24, title="", points=1, body=""),
    25: Quest(day=25, title="", points=1, body=""),
    26: Quest(day=26, title="", points=1, body=""),
    27: Quest(day=27, title="", points=1, body=""),
    28: Quest(day=28, title="", points=1, body=""),
    29: Quest(day=29, title="", points=1, body=""),
    30: Quest(day=30, title="", points=1, body=""),
    31: Quest(day=31, title="", points=1, body=""),
}

REWARDS: dict[str, Reward] = {}
