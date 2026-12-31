"""User-facing strings.

Exact spec texts are used as given. Any other user-facing line is marked
[ТРЕБУЕТСЯ ТЕКСТ] with a short functional placeholder so the bot can run.
"""

START_TEXT = (
    "Пришли тему для Shorts одной фразой — я соберу готовое вертикальное видео 9:16 "
    "(сценарий, озвучка, визуал, субтитры)."
)

STATUS_SCRIPT = "1/4 Генерирую сценарий..."
STATUS_TTS = "2/4 Озвучиваю текст..."
STATUS_VISUAL = "3/4 Готовлю визуал..."
STATUS_EDIT = "4/4 Монтирую видео и субтитры..."

# [ТРЕБУЕТСЯ ТЕКСТ]
NEED_TOPIC = "[ТРЕБУЕТСЯ ТЕКСТ] Пришлите тему одним текстовым сообщением."

# [ТРЕБУЕТСЯ ТЕКСТ]
TOPIC_TOO_LONG = "[ТРЕБУЕТСЯ ТЕКСТ] Тема слишком длинная. Сократите до 500 символов."

# [ТРЕБУЕТСЯ ТЕКСТ]
ERROR_STATUS = "[ТРЕБУЕТСЯ ТЕКСТ] Ошибка: {detail}"

# [ТРЕБУЕТСЯ ТЕКСТ]
RESULT_CAPTION = "[ТРЕБУЕТСЯ ТЕКСТ]\n{title}\n\n{description}"

# [ТРЕБУЕТСЯ ТЕКСТ]
ADMIN_JOB_ERROR = "[ТРЕБУЕТСЯ ТЕКСТ] Ошибка задачи user={user_id} chat={chat_id}: {detail}"
