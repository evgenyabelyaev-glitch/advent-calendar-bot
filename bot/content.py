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


TARGET_MONTH = 3
START_DAY = 2
END_DAY = 8

MONTHS_RU = (
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)

QUESTS: dict[int, Quest] = {
    2: Quest(
        day=2,
        title="Мини-викторина",
        points=30,
        body=(
            "1. Чем пахла кошка, когда её только взяли?\n"
            "2. Какое самое первое колечко я тебе подарил?\n"
            "3. Какой у тебя был телефон, когда мы познакомились?"
        ),
    ),
    3: Quest(
        day=3,
        title="Фото-охота",
        points=50,
        body="Найди в галерее самое смешное или милое фото нас двоих и пришли сюда.",
    ),
    4: Quest(
        day=4,
        title="Кулинарный интуитив",
        points=40,
        body="Угадай, какое блюдо в твоём исполнении я считаю самым любимым.",
    ),
    5: Quest(
        day=5,
        title="Музыкальная пауза",
        points=30,
        body="Пришли песню, которая ассоциируется со мной или началом наших отношений.",
    ),
    6: Quest(
        day=6,
        title="Минутка планов",
        points=60,
        body="Придумай одно занятие, которое мы обязательно сделаем вместе этой весной.",
    ),
    7: Quest(
        day=7,
        title="Предвкушение",
        points=20,
        body="Напиши, что считаешь своей самой сильной стороной.",
    ),
    8: Quest(
        day=8,
        title="С праздником!",
        points=0,
        body="Магазин подарков открыт — выбирай награду за накопленные баллы.",
    ),
}

REWARDS: dict[str, Reward] = {
    "breakfast": Reward("breakfast", "Завтрак в постель", 80),
    "movie": Reward("movie", "Вечер кино с выбором фильма", 100),
    "spa": Reward("spa", "Домашний SPA-вечер", 150),
    "gift": Reward("gift", "Сюрприз-подарок из списка", 220),
}
