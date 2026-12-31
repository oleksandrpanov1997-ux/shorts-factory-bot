from __future__ import annotations

import argparse
import asyncio
import logging
import shutil
import tempfile
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

import texts
from config import Settings, get_settings
from services.ffmpeg_utils import run_cmd
from services.media import generate_frames
from services.script import Script, generate_script
from services.subtitles import (
    build_cues_from_durations,
    find_subtitle_font,
    try_whisper_cues,
    write_ass,
    write_srt,
)
from services.tts import synthesize_scenes
from services.video import assemble_video

logger = logging.getLogger(__name__)

StatusCallback = Callable[[str], Awaitable[None]]


@dataclass
class PipelineResult:
    video_path: Path
    script: Script
    work_dir: Path
    kept: bool = False

    def cleanup(self) -> None:
        if self.work_dir.exists():
            shutil.rmtree(self.work_dir, ignore_errors=True)


async def run_pipeline(
    topic: str,
    settings: Settings | None = None,
    on_status: StatusCallback | None = None,
    keep_work_dir: bool = False,
) -> PipelineResult:
    settings = settings or get_settings()
    settings.work_dir.mkdir(parents=True, exist_ok=True)
    work_dir = Path(tempfile.mkdtemp(prefix="job_", dir=settings.work_dir))
    logger.info("job work dir: %s", work_dir)

    async def status(text: str) -> None:
        logger.info("status: %s", text)
        if on_status:
            await on_status(text)

    try:
        await status(texts.STATUS_SCRIPT)
        script = await generate_script(topic, settings)

        await status(texts.STATUS_TTS)
        audios = await synthesize_scenes(script.scenes, work_dir / "audio", settings)
        durations = [item.duration for item in audios]
        audio_paths = [item.path for item in audios]

        await status(texts.STATUS_VISUAL)
        frames = await generate_frames(script.scenes, work_dir / "frames", settings)

        await status(texts.STATUS_EDIT)
        cues = None
        if settings.use_whisper:
            whisper_src = await _concat_for_whisper(audio_paths, work_dir, settings)
            cues = try_whisper_cues(whisper_src, settings.whisper_model)
        if not cues:
            cues = build_cues_from_durations(script.scenes, durations)
        write_srt(cues, work_dir / "subs.srt")
        font = find_subtitle_font()
        font_name = "DejaVu Sans" if font and "DejaVu" in font.name else "Liberation Sans"
        write_ass(cues, work_dir / "subs.ass", font_name=font_name)

        output = work_dir / "shorts.mp4"
        await assemble_video(
            frames=frames,
            audios=audio_paths,
            durations=durations,
            ass_path=work_dir / "subs.ass",
            out_path=output,
            work_dir=work_dir,
            settings=settings,
        )
        result = PipelineResult(
            video_path=output,
            script=script,
            work_dir=work_dir,
            kept=keep_work_dir,
        )
        if keep_work_dir:
            return result
        # Caller still needs the file; cleanup is the caller's job after send.
        result.kept = True
        return result
    except Exception:
        shutil.rmtree(work_dir, ignore_errors=True)
        raise


async def _concat_for_whisper(
    audio_paths: list[Path],
    work_dir: Path,
    settings: Settings,
) -> Path:
    list_file = work_dir / "whisper_concat.txt"
    list_file.write_text(
        "".join(f"file '{path.resolve().as_posix()}'\n" for path in audio_paths),
        encoding="utf-8",
    )
    dest = work_dir / "whisper_full.wav"
    await run_cmd(
        [
            settings.ffmpeg_bin,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-ac",
            "1",
            "-ar",
            "16000",
            str(dest),
        ],
        timeout=60,
    )
    return dest


async def _cli() -> None:
    parser = argparse.ArgumentParser(description="Run the Shorts pipeline once")
    parser.add_argument("--topic", required=True)
    parser.add_argument("--out", default="output/shorts.mp4")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = get_settings()
    result = await run_pipeline(args.topic, settings=settings, keep_work_dir=True)
    dest = Path(args.out)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(result.video_path, dest)
    result.cleanup()
    print(dest.resolve())
    print(result.script.title)
    print(result.script.description)


if __name__ == "__main__":
    asyncio.run(_cli())
