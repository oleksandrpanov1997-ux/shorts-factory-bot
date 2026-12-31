from config import Settings
from services.media import select_image_backend
from services.tts import select_tts_backend


def test_fallback_when_keys_missing() -> None:
    settings = Settings(
        ai_api_key="",
        elevenlabs_api_key="",
        image_api_key="",
    )
    assert settings.has_ai is False
    assert settings.has_elevenlabs is False
    assert settings.has_image_api is False
    assert select_tts_backend(settings) == "edge-tts"
    assert select_image_backend(settings) == "stub"


def test_paid_backends_when_keys_present() -> None:
    settings = Settings(
        ai_api_key="sk-test",
        elevenlabs_api_key="el-test",
        image_api_key="img-test",
        image_provider="openai",
    )
    assert settings.has_ai is True
    assert select_tts_backend(settings) == "elevenlabs"
    assert select_image_backend(settings) == "openai"


def test_whitespace_keys_count_as_missing() -> None:
    settings = Settings(
        ai_api_key="   ",
        elevenlabs_api_key="\n",
        image_api_key=" ",
    )
    assert settings.has_ai is False
    assert select_tts_backend(settings) == "edge-tts"
    assert select_image_backend(settings) == "stub"
