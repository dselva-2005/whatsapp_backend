
import os


class Config:
    # Webhook
    VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "dev_token")

    # Meta WhatsApp Cloud API
    META_ACCESS_TOKEN = os.getenv("META_ACCESS_TOKEN", "")
    # META_PHONE_NUMBER_ID = os.getenv("META_PHONE_NUMBER_ID", "")
    META_API_VERSION = os.getenv("META_API_VERSION", "")

    # Application
    PORT = int(os.getenv("PORT", 8000))
    BASE_URL = os.getenv("BASE_URL", "https://allspray.in")

    # Redis
    REDIS_HOST = os.getenv("REDIS_HOST", "redis")
    REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
