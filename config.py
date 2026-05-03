import os
from dotenv import load_dotenv

load_dotenv()

VK_BOT_TOKEN = os.getenv("VK_BOT_TOKEN")          # Токен сообщества (для бота)
VK_USER_TOKEN = os.getenv("VK_USER_TOKEN")        # Токен пользователя (для поиска)
DB_URI = os.getenv("DB_URI", "postgresql://user:pass@localhost/vk_dating")

SEARCH_AGE_RANGE = 5          # Диапазон поиска по возрасту (±5 лет)
PHOTOS_COUNT = 3              # Количество фото для вывода
OFFSET_STEP = 200             # Шаг смещения для обхода лимита ВК
MAX_CANDIDATES = 1000         # Максимальное количество кандидатов (лимит ВК)