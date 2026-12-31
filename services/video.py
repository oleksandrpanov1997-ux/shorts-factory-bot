from __future__ import annotations

import logging
import math
from pathlib import Path

from config import Settings
from services.ffmpeg_utils import escape_filter_path, probe_duration, run_cmd
from services.subtitles import find_subtitle_font

logger = logging.getLogger(__name__)

WIDTH = 1080
HEIGHT = 1920
FPS = 30
MAX_BYTES = 49 * 1024 * 1024


class VideoError(RuntimeError):
    pass


async def assemble_video(
    frames: list[Path],
    audios: list[Path],
    durations: list[float],
    ass_path: Path,
    out_path: Path,
    work_dir: Path,
    settings: Settings,
) -> Path:
    if not (len(frames) == len(audios) == len(durations)):
        raise VideoError("frames, audios and durations must have the same length")

    clips_dir = work_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    clip_paths: list[Path] = []
    wav_paths: list[Path] = []

    for index, (frame, audio, _duration) in enumerate(
        zip(frames, audios, durations, strict=True),
        start=1,
    ):
        wav = clips_dir / f"scene_{index:02d}.wav"
        await _to_wav(audio, wav, settings)
        wav_duration = await probe_duration(wav, settings.ffprobe_bin)
        clip = clips_dir / f"scene_{index:02d}.mp4"
        await _ken_burns_clip(frame, wav, wav_duration, clip, settings, index)
        clip_paths.append(clip)
        wav_paths.append(wav)

    concat_video = work_dir / "concat_video.mp4"
    concat_audio = work_dir / "concat_audio.wav"
    await _concat_videos(clip_paths, concat_video, work_dir, settings)
    await _concat_audio(wav_paths, concat_audio, work_dir, settings)
    await _mux_with_subtitles(concat_video, concat_audio, ass_path, out_path, settings)

    size = out_path.stat().st_size
    if size > MAX_BYTES:
        logger.warning("output is %s bytes, re-encoding with higher CRF", size)
        smaller = out_path.with_name("shorts_small.mp4")
        await _reencode_smaller(out_path, smaller, settings)
        smaller.replace(out_path)
        size = out_path.stat().st_size
        if size > MAX_BYTES:
            raise VideoError(f"output exceeds Telegram 50 MB limit: {size} bytes")
    return out_path


async def _to_wav(src: Path, dest: Path, settings: Settings) -> None:
    await run_cmd(
        [
            settings.ffmpeg_bin,
            "-y",
            "-i",
            str(src),
            "-ac",
            "2",
            "-ar",
            "44100",
            "-c:a",
            "pcm_s16le",
            str(dest),
        ],
        timeout=60,
    )


async def _ken_burns_clip(
    frame: Path,
    audio: Path,
    duration: float,
    dest: Path,
    settings: Settings,
    index: int,
) -> None:
    frames = max(int(math.ceil(duration * FPS)), FPS)
    # Upscale first so zoompan integer rounding does not jitter.
    # Alternate a slow zoom-in and a slight pan so consecutive scenes are not identical.
    if index % 2 == 0:
        z_expr = f"min(1.0+0.10*on/{frames},1.10)"
        x_expr = f"(iw-iw/zoom)/2+((iw-iw/zoom)/8)*on/{frames}"
        y_expr = "(ih-ih/zoom)/2"
    else:
        z_expr = f"min(1.0+0.12*on/{frames},1.12)"
        x_expr = "(iw-iw/zoom)/2"
        y_expr = "(ih-ih/zoom)/2"
    vf = (
        f"scale={WIDTH * 4}:{HEIGHT * 4}:force_original_aspect_ratio=increase,"
        f"crop={WIDTH * 4}:{HEIGHT * 4},"
        f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},"
        f"trim=duration={duration:.3f},setpts=PTS-STARTPTS,fps={FPS},format=yuv420p"
    )
    await run_cmd(
        [
            settings.ffmpeg_bin,
            "-y",
            "-loop",
            "1",
            "-i",
            str(frame),
            "-i",
            str(audio),
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(dest),
        ],
        timeout=180,
    )


async def _concat_videos(
    clips: list[Path],
    dest: Path,
    work_dir: Path,
    settings: Settings,
) -> None:
    list_file = work_dir / "video_concat.txt"
    list_file.write_text(
        "".join(f"file '{path.resolve().as_posix()}'\n" for path in clips),
        encoding="utf-8",
    )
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
            "-c",
            "copy",
            str(dest),
        ],
        timeout=60,
    )


async def _concat_audio(
    wavs: list[Path],
    dest: Path,
    work_dir: Path,
    settings: Settings,
) -> None:
    list_file = work_dir / "audio_concat.txt"
    list_file.write_text(
        "".join(f"file '{path.resolve().as_posix()}'\n" for path in wavs),
        encoding="utf-8",
    )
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
            "-c",
            "copy",
            str(dest),
        ],
        timeout=60,
    )


async def _mux_with_subtitles(
    video: Path,
    audio: Path,
    ass_path: Path,
    dest: Path,
    settings: Settings,
) -> None:
    font = find_subtitle_font()
    ass_escaped = escape_filter_path(ass_path)
    if font:
        fonts_dir = escape_filter_path(font.parent)
        vf = f"subtitles='{ass_escaped}':fontsdir='{fonts_dir}'"
    else:
        vf = f"subtitles='{ass_escaped}'"
    await run_cmd(
        [
            settings.ffmpeg_bin,
            "-y",
            "-i",
            str(video),
            "-i",
            str(audio),
            "-vf",
            vf,
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "21",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(FPS),
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(dest),
        ],
        timeout=180,
    )


async def _reencode_smaller(src: Path, dest: Path, settings: Settings) -> None:
    await run_cmd(
        [
            settings.ffmpeg_bin,
            "-y",
            "-i",
            str(src),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "28",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(dest),
        ],
        timeout=180,
    )


__all__ = ["VideoError", "assemble_video"]
