from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bot_token: str = ""
    ai_api_key: str = ""
    ai_provider: str = "openai"
    ai_model: str = "gpt-4o-mini"
    gemini_model: str = "gemini-2.0-flash"

    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = "21m00Tcm4TlvDq8ikWAM"
    elevenlabs_model_id: str = "eleven_multilingual_v2"

    image_api_key: str = ""
    image_provider: str = "openai"
    image_model: str = "dall-e-3"

    admin_chat_id: str = ""

    edge_tts_voice: str = "ru-RU-DmitryNeural"
    work_dir: Path = Field(default=Path("/tmp/shorts-factory"))
    log_level: str = "INFO"
    ffmpeg_bin: str = "ffmpeg"
    ffprobe_bin: str = "ffprobe"
    use_whisper: bool = False
    whisper_model: str = "tiny"

    @property
    def has_ai(self) -> bool:
        return bool(self.ai_api_key.strip())

    @property
    def has_elevenlabs(self) -> bool:
        return bool(self.elevenlabs_api_key.strip())

    @property
    def has_image_api(self) -> bool:
        return bool(self.image_api_key.strip())

    @property
    def admin_chat_id_int(self) -> int | None:
        raw = self.admin_chat_id.strip()
        if not raw:
            return None
        try:
            return int(raw)
        except ValueError:
            return None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reload_settings() -> Settings:
    get_settings.cache_clear()
    return get_settings()
