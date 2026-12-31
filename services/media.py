from __future__ import annotations

import base64
import logging
from pathlib import Path
from typing import Protocol

import httpx
from PIL import Image, ImageDraw

from config import Settings
from services.script import Scene

logger = logging.getLogger(__name__)

FRAME_W = 1080
FRAME_H = 1920

GRADIENTS = [
    ((18, 32, 64), (46, 92, 138)),
    ((48, 18, 52), (120, 42, 88)),
    ((16, 48, 42), (36, 110, 96)),
    ((52, 28, 16), (138, 78, 36)),
    ((22, 22, 28), (70, 74, 92)),
    ((28, 36, 18), (86, 112, 48)),
]


class MediaError(RuntimeError):
    pass


class ImageProvider(Protocol):
    name: str

    async def generate(self, prompt: str, dest: Path, index: int) -> None: ...


class StubImageProvider:
    name = "stub"

    async def generate(self, prompt: str, dest: Path, index: int) -> None:
        render_gradient(dest, index)


class OpenAIImageProvider:
    name = "openai"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def generate(self, prompt: str, dest: Path, index: int) -> None:
        headers = {
            "Authorization": f"Bearer {self.settings.image_api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": self.settings.image_model,
            "prompt": f"{prompt}. Vertical 9:16 composition, no text, no watermark.",
            "size": "1024x1792",
            "n": 1,
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                "https://api.openai.com/v1/images/generations",
                headers=headers,
                json=body,
            )
            response.raise_for_status()
            data = response.json()
        try:
            item = data["data"][0]
        except (KeyError, IndexError, TypeError) as exc:
            raise MediaError("unexpected image API response") from exc

        raw: bytes
        if item.get("b64_json"):
            raw = base64.b64decode(item["b64_json"])
        elif item.get("url"):
            async with httpx.AsyncClient(timeout=60.0) as client:
                img_resp = await client.get(item["url"])
                img_resp.raise_for_status()
                raw = img_resp.content
        else:
            raise MediaError("image API returned neither b64_json nor url")

        tmp = dest.with_suffix(".src.png")
        tmp.write_bytes(raw)
        fit_vertical_frame(tmp, dest)
        tmp.unlink(missing_ok=True)


def select_image_backend(settings: Settings) -> str:
    if not settings.has_image_api:
        return "stub"
    provider = settings.image_provider.strip().lower() or "openai"
    return provider


def get_image_provider(settings: Settings) -> ImageProvider:
    backend = select_image_backend(settings)
    if backend == "stub":
        logger.warning("TEST MODE: IMAGE_API_KEY is empty, using local gradient backgrounds")
        return StubImageProvider()
    if backend == "openai":
        return OpenAIImageProvider(settings)
    raise MediaError(f"unsupported IMAGE_PROVIDER: {backend}")


def render_gradient(dest: Path, index: int) -> None:
    top, bottom = GRADIENTS[index % len(GRADIENTS)]
    image = Image.new("RGB", (FRAME_W, FRAME_H), top)
    draw = ImageDraw.Draw(image)
    for y in range(FRAME_H):
        t = y / (FRAME_H - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.line([(0, y), (FRAME_W, y)], fill=color)
    dest.parent.mkdir(parents=True, exist_ok=True)
    image.save(dest, format="PNG")


def fit_vertical_frame(src: Path, dest: Path) -> None:
    with Image.open(src) as image:
        rgb = image.convert("RGB")
        src_w, src_h = rgb.size
        target_ratio = FRAME_W / FRAME_H
        src_ratio = src_w / src_h
        if src_ratio > target_ratio:
            new_w = int(src_h * target_ratio)
            left = (src_w - new_w) // 2
            rgb = rgb.crop((left, 0, left + new_w, src_h))
        elif src_ratio < target_ratio:
            new_h = int(src_w / target_ratio)
            top = (src_h - new_h) // 2
            rgb = rgb.crop((0, top, src_w, top + new_h))
        fitted = rgb.resize((FRAME_W, FRAME_H), Image.Resampling.LANCZOS)
        dest.parent.mkdir(parents=True, exist_ok=True)
        fitted.save(dest, format="PNG")


async def generate_frames(
    scenes: list[Scene],
    out_dir: Path,
    settings: Settings,
) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    provider = get_image_provider(settings)
    paths: list[Path] = []
    for index, scene in enumerate(scenes):
        dest = out_dir / f"scene_{index + 1:02d}.png"
        try:
            await provider.generate(scene.image_prompt, dest, index)
        except Exception as exc:
            raise MediaError(f"visual generation failed for scene {index + 1}: {exc}") from exc
        if not dest.exists():
            raise MediaError(f"missing frame {dest}")
        paths.append(dest)
    return paths
