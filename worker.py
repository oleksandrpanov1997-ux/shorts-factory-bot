from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import FSInputFile

import texts
from config import Settings
from services.pipeline import run_pipeline

logger = logging.getLogger(__name__)


@dataclass
class Job:
    chat_id: int
    user_id: int
    topic: str
    status_message_id: int


class JobQueue:
    def __init__(self, bot: Bot, settings: Settings) -> None:
        self.bot = bot
        self.settings = settings
        self.queue: asyncio.Queue[Job] = asyncio.Queue()
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run(), name="shorts-worker")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def enqueue(self, job: Job) -> None:
        await self.queue.put(job)

    async def _run(self) -> None:
        while True:
            job = await self.queue.get()
            try:
                await self._process(job)
            except Exception:
                logger.exception("unhandled worker error")
            finally:
                self.queue.task_done()

    async def _process(self, job: Job) -> None:
        async def on_status(text: str) -> None:
            await self._edit_status(job, text)

        result = None
        try:
            result = await run_pipeline(job.topic, settings=self.settings, on_status=on_status)
            caption = texts.RESULT_CAPTION.format(
                title=result.script.title,
                description=result.script.description,
            )
            await self.bot.send_video(
                chat_id=job.chat_id,
                video=FSInputFile(result.video_path),
                caption=caption[:1024],
                width=1080,
                height=1920,
                supports_streaming=True,
            )
        except Exception as exc:
            logger.exception("job failed for user %s", job.user_id)
            detail = str(exc).strip() or exc.__class__.__name__
            await self._edit_status(job, texts.ERROR_STATUS.format(detail=detail[:300]))
            await self._notify_admin(job, detail)
        finally:
            if result is not None:
                result.cleanup()

    async def _edit_status(self, job: Job, text: str) -> None:
        try:
            await self.bot.edit_message_text(
                chat_id=job.chat_id,
                message_id=job.status_message_id,
                text=text,
            )
        except TelegramAPIError as exc:
            logger.warning("failed to edit status message: %s", exc)

    async def _notify_admin(self, job: Job, detail: str) -> None:
        admin_id = self.settings.admin_chat_id_int
        if admin_id is None:
            return
        try:
            await self.bot.send_message(
                admin_id,
                texts.ADMIN_JOB_ERROR.format(
                    user_id=job.user_id,
                    chat_id=job.chat_id,
                    detail=detail[:500],
                ),
            )
        except TelegramAPIError as exc:
            logger.warning("failed to notify admin: %s", exc)
