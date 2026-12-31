# shorts-factory-bot

Telegram-бот на Aiogram 3: по одной фразе-теме собирает вертикальный ролик 9:16 (сценарий, озвучка, визуал, субтитры) и присылает `.mp4` плюс title/description для YouTube Shorts.

## Структура

```
.
├── main.py                 # точка входа бота
├── config.py               # pydantic-settings
├── texts.py                # пользовательские тексты
├── worker.py               # asyncio-очередь фоновых задач
├── handlers/               # /start и приём темы
├── keyboards/              # заготовка под клавиатуры
├── states/                 # заготовка под FSM
├── services/
│   ├── script.py           # LLM (OpenAI/Gemini) + локальный fallback
│   ├── tts.py              # ElevenLabs / edge-tts / sine fallback
│   ├── media.py            # image API или градиентные кадры 1080×1920
│   ├── subtitles.py        # SRT/ASS, тайминги по сценам, optional faster-whisper
│   ├── video.py            # ffmpeg: Ken Burns, субтитры, H.264/AAC
│   └── pipeline.py         # полный прогон одной задачи
├── tests/
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

Один пользовательский job не блокирует polling: задача ставится в очередь, статус редактируется в одном сообщении, временная папка чистится после отправки или ошибки.

## Переменные окружения

| Переменная | Обязательна | Назначение |
|---|---|---|
| `BOT_TOKEN` | да, для бота | Токен Telegram-бота |
| `AI_API_KEY` | нет | Ключ OpenAI или Gemini. Пусто → локальный тестовый сценарий |
| `ELEVENLABS_API_KEY` | нет | Ключ ElevenLabs. Пусто → `edge-tts` |
| `ELEVENLABS_VOICE_ID` | нет | ID голоса ElevenLabs |
| `IMAGE_API_KEY` | нет | Ключ image API. Пусто → локальные градиентные фоны 1080×1920 |
| `ADMIN_CHAT_ID` | нет | Chat id для коротких уведомлений об ошибках задач |
| `AI_PROVIDER` | нет | `openai` (по умолчанию) или `gemini` |
| `AI_MODEL` | нет | Модель OpenAI, по умолчанию `gpt-4o-mini` |
| `GEMINI_MODEL` | нет | Модель Gemini |
| `IMAGE_PROVIDER` | нет | Провайдер картинок, по умолчанию `openai` |
| `IMAGE_MODEL` | нет | Модель изображений, по умолчанию `dall-e-3` |
| `EDGE_TTS_VOICE` | нет | Голос edge-tts, по умолчанию `ru-RU-DmitryNeural` |
| `WORK_DIR` | нет | Каталог временных файлов задач |
| `LOG_LEVEL` | нет | Уровень логов |

Секреты в код не зашиваются. Скопируйте `.env.example` в `.env` и заполните нужные ключи.

## Fallback без платных ключей

- нет `AI_API_KEY` → детерминированный локальный сценарий, в логах пометка `TEST MODE`
- нет `ELEVENLABS_API_KEY` → бесплатный `edge-tts`
- нет `IMAGE_API_KEY` → однотонные/градиентные кадры 1080×1920
- если `edge-tts` недоступен (нет сети) → тестовая синусоида нужной длительности, чтобы проверить FFmpeg

## Локальный запуск

Нужны Python 3.11+ и системный `ffmpeg` (`ffmpeg` и `ffprobe` в `PATH`).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# заполните BOT_TOKEN в .env; остальные ключи можно оставить пустыми
python main.py
```

Прогон пайплайна без Telegram:

```bash
python -m services.pipeline --topic "Почему бизнес теряет 40% заявок без ИИ-бота" --out output/shorts.mp4
```

Проверки:

```bash
python -m compileall .
ruff check .
pytest
```

## Docker

```bash
cp .env.example .env
# заполните BOT_TOKEN
docker compose up -d --build
```

В образ ставятся `ffmpeg` и шрифты для субтитров (`fonts-dejavu-core`, `fonts-liberation`).

Остановка:

```bash
docker compose down
```
