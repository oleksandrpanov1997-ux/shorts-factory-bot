from aiogram import Router

from handlers.start import router as start_router
from handlers.topic import router as topic_router


def setup_routers() -> Router:
    root = Router()
    root.include_router(start_router)
    root.include_router(topic_router)
    return root
