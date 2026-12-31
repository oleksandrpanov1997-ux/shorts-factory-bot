from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import httpx

from config import Settings
from services.ffmpeg_utils import probe_duration, run_cmd
from services.script import Scene

logger = logging.getLogger(__name__)


class TTSError(RuntimeError):
    pass


@dataclass(frozen=True)
class SceneAudio:
    path: Path
    duration: float
    backend: str


def select_tts_backend(settings: Settings) -> str:
    if settings.has_elevenlabs:
        return "elevenlabs"
    return "edge-tts"


async def synthesize_scenes(
    scenes: list[Scene],
    out_dir: Path,
    settings: Settings,
) -> list[SceneAudio]:
    out_dir.mkdir(parents=True, exist_ok=True)
    backend = select_tts_backend(settings)
    if backend != "elevenlabs":
        logger.warning("TEST MODE: ELEVENLABS_API_KEY is empty, using edge-tts")
    results: list[SceneAudio] = []
    for index, scene in enumerate(scenes, start=1):
        dest = out_dir / f"scene_{index:02d}.mp3"
        used = backend
        try:
            if backend == "elevenlabs":
                await _elevenlabs(scene.voiceover, dest, settings)
            else:
                await _edge_tts(scene.voiceover, dest, settings)
        except Exception as exc:
            if backend == "elevenlabs":
                raise TTSError(f"ElevenLabs failed for scene {index}: {exc}") from exc
            logger.warning(
                "TEST MODE: edge-tts unavailable (%s), using sine audio fallback",
                exc,
            )
            dest = out_dir / f"scene_{index:02d}.wav"
            await _sine_fallback(scene.voiceover, dest, settings)
            used = "sine"
        duration = await probe_duration(dest, settings.ffprobe_bin)
        results.append(SceneAudio(path=dest, duration=duration, backend=used))
    return results


async def _elevenlabs(text: str, dest: Path, settings: Settings) -> None:
    voice_id = settings.elevenlabs_voice_id.strip() or "21m00Tcm4TlvDq8ikWAM"
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": settings.elevenlabs_api_key,
        "Accept": "audio/mpeg",
        "Content-Type": "application/json",
    }
    body = {
        "text": text,
        "model_id": settings.elevenlabs_model_id,
        "voice_settings": {"stability": 0.4, "similarity_boost": 0.75},
    }
    async with httpx.AsyncClient(timeout=90.0) as client:
        response = await client.post(url, headers=headers, json=body)
        response.raise_for_status()
        dest.write_bytes(response.content)
    if dest.stat().st_size < 100:
        raise TTSError("ElevenLabs returned an empty audio file")


async def _edge_tts(text: str, dest: Path, settings: Settings) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text, settings.edge_tts_voice)
    await communicate.save(str(dest))
    if not dest.exists() or dest.stat().st_size < 100:
        raise TTSError("edge-tts produced an empty file")


def estimate_speech_seconds(text: str) -> float:
    chars = max(len(text.strip()), 1)
    return max(3.0, min(12.0, chars / 14.0))


async def _sine_fallback(text: str, dest: Path, settings: Settings) -> None:
    duration = estimate_speech_seconds(text)
    await run_cmd(
        [
            settings.ffmpeg_bin,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:sample_rate=44100:duration={duration:.3f}",
            "-ac",
            "1",
            str(dest),
        ],
        timeout=30,
    )
