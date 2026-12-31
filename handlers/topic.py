from aiogram import F, Router
from aiogram.types import Message

import texts
from worker import Job, JobQueue

router = Router()

MAX_TOPIC_LEN = 500


@router.message(F.text)
async def on_topic(message: Message, job_queue: JobQueue) -> None:
    topic = (message.text or "").strip()
    if not topic or topic.startswith("/"):
        await message.answer(texts.NEED_TOPIC)
        return
    if len(topic) > MAX_TOPIC_LEN:
        await message.answer(texts.TOPIC_TOO_LONG)
        return

    status = await message.answer(texts.STATUS_SCRIPT)
    user_id = message.from_user.id if message.from_user else 0
    await job_queue.enqueue(
        Job(
            chat_id=message.chat.id,
            user_id=user_id,
            topic=topic,
            status_message_id=status.message_id,
        )
    )


@router.message()
async def on_non_text(message: Message) -> None:
    await message.answer(texts.NEED_TOPIC)
