from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class FFmpegError(RuntimeError):
    pass


async def run_cmd(args: list[str], *, timeout: float = 180.0) -> str:
    logger.debug("run: %s", " ".join(args))
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except TimeoutError as exc:
        proc.kill()
        await proc.communicate()
        raise FFmpegError(f"timeout: {' '.join(args[:4])}") from exc
    if proc.returncode != 0:
        err = stderr.decode("utf-8", errors="replace")[-2000:]
        raise FFmpegError(err or f"exit {proc.returncode}")
    return stdout.decode("utf-8", errors="replace")


async def probe_duration(path: Path, ffprobe_bin: str = "ffprobe") -> float:
    raw = await run_cmd(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(path),
        ],
        timeout=30,
    )
    data = json.loads(raw)
    duration = float(data["format"]["duration"])
    if duration <= 0:
        raise FFmpegError(f"non-positive duration for {path}")
    return duration


async def probe_video(path: Path, ffprobe_bin: str = "ffprobe") -> dict:
    raw = await run_cmd(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,r_frame_rate,codec_name,pix_fmt",
            "-show_entries",
            "format=duration,size,format_name",
            "-of",
            "json",
            str(path),
        ],
        timeout=30,
    )
    return json.loads(raw)


def escape_filter_path(path: Path) -> str:
    text = path.resolve().as_posix()
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
