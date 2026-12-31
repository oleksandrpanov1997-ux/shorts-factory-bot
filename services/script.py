from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator

from config import Settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You write short vertical YouTube Shorts scripts.
Return ONLY valid JSON with this shape:
{
  "title": "short YouTube title",
  "description": "YouTube description, 1-3 sentences",
  "scenes": [
    {"voiceover": "spoken text for this scene", "image_prompt": "English 9:16 image prompt"}
  ]
}
Rules:
- 4 to 6 scenes.
- Total spoken duration about 30-50 seconds (roughly 70-120 words depending on language).
- voiceover is in the same language as the user topic.
- image_prompt is English, cinematic, vertical 9:16, no text overlay, no watermark.
- No markdown, no extra keys.
"""

JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class Scene(BaseModel):
    voiceover: str = Field(min_length=1)
    image_prompt: str = Field(min_length=1)

    @field_validator("voiceover", "image_prompt")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("empty field")
        return cleaned


class Script(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=2000)
    scenes: list[Scene] = Field(min_length=4, max_length=6)

    @field_validator("title", "description")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("empty field")
        return cleaned


class ScriptError(RuntimeError):
    pass


def extract_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    text = JSON_FENCE_RE.sub("", text).strip()
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        raise ScriptError("no JSON object in model output")
    data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ScriptError("JSON root is not an object")
    return data


def parse_script(raw: str | dict[str, Any]) -> Script:
    payload = extract_json_object(raw) if isinstance(raw, str) else raw
    return Script.model_validate(payload)


def local_script(topic: str) -> Script:
    topic = topic.strip() or "тема"
    short = topic[:90]
    scenes = [
        Scene(
            voiceover=f"{short}. Разберём тему по шагам и зафиксируем главную мысль.",
            image_prompt=f"cinematic vertical 9:16 opening shot about {topic}, no text",
        ),
        Scene(
            voiceover="Сначала контекст: почему вопрос возникает именно сейчас и кого он касается.",
            image_prompt=f"cinematic vertical 9:16 context scene about {topic}, no text",
        ),
        Scene(
            voiceover=(
                "Затем суть: один конкретный механизм, "
                "из-за которого ситуация складывается именно так."
            ),
            image_prompt=f"cinematic vertical 9:16 explanation scene about {topic}, no text",
        ),
        Scene(
            voiceover="Дальше практический вывод: что можно сделать сразу, без лишней теории.",
            image_prompt=f"cinematic vertical 9:16 practical takeaway about {topic}, no text",
        ),
        Scene(
            voiceover=f"Итог по теме «{short}»: коротко, ясно и с понятным следующим шагом.",
            image_prompt=f"cinematic vertical 9:16 closing shot about {topic}, no text",
        ),
    ]
    return Script(
        title=short[:100],
        description=f"{short}. Тестовый сценарий без AI_API_KEY.",
        scenes=scenes,
    )


async def generate_script(topic: str, settings: Settings) -> Script:
    if not settings.has_ai:
        logger.warning("TEST MODE: AI_API_KEY is empty, using local deterministic script")
        return local_script(topic)

    last_error: Exception | None = None
    repair_hint = ""
    for attempt in range(1, 4):
        try:
            raw = await _call_llm(topic, settings, repair_hint=repair_hint)
            return parse_script(raw)
        except (ScriptError, ValidationError, json.JSONDecodeError, httpx.HTTPError) as exc:
            last_error = exc
            logger.warning("script generation attempt %s failed: %s", attempt, exc)
            repair_hint = (
                "Previous output was invalid. Return ONLY a JSON object with keys "
                "title, description, scenes (4-6 items with voiceover and image_prompt). "
                f"Error: {exc}"
            )
    raise ScriptError(f"failed to obtain a valid script: {last_error}")


async def _call_llm(topic: str, settings: Settings, repair_hint: str = "") -> str:
    provider = settings.ai_provider.strip().lower() or "openai"
    user_prompt = f"Topic: {topic.strip()}"
    if repair_hint:
        user_prompt = f"{user_prompt}\n\n{repair_hint}"
    if provider == "gemini":
        return await _call_gemini(user_prompt, settings)
    if provider == "openai":
        return await _call_openai(user_prompt, settings)
    raise ScriptError(f"unsupported AI_PROVIDER: {provider}")


async def _call_openai(user_prompt: str, settings: Settings) -> str:
    headers = {
        "Authorization": f"Bearer {settings.ai_api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": settings.ai_model,
        "response_format": {"type": "json_object"},
        "temperature": 0.7,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers=headers,
            json=body,
        )
        response.raise_for_status()
        data = response.json()
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ScriptError("unexpected OpenAI response shape") from exc


async def _call_gemini(user_prompt: str, settings: Settings) -> str:
    model = settings.gemini_model
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent"
    )
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7},
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            url,
            params={"key": settings.ai_api_key},
            json=body,
        )
        response.raise_for_status()
        data = response.json()
    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ScriptError("unexpected Gemini response shape") from exc
