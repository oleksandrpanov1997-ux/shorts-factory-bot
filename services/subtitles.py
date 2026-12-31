from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from services.script import Scene

logger = logging.getLogger(__name__)

SENTENCE_RE = re.compile(r"(?<=[.!?…])\s+")

FONT_CANDIDATES = [
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
    Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
    Path("/Library/Fonts/Arial Unicode.ttf"),
    Path("C:/Windows/Fonts/arial.ttf"),
]


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str


def split_sentences(text: str) -> list[str]:
    parts = [part.strip() for part in SENTENCE_RE.split(text.strip()) if part.strip()]
    return parts or ([text.strip()] if text.strip() else [])


def find_subtitle_font() -> Path | None:
    for candidate in FONT_CANDIDATES:
        if candidate.exists():
            return candidate
    return None


def build_cues_from_durations(scenes: list[Scene], durations: list[float]) -> list[Cue]:
    if len(scenes) != len(durations):
        raise ValueError("scenes and durations length mismatch")
    cues: list[Cue] = []
    cursor = 0.0
    for scene, duration in zip(scenes, durations, strict=True):
        duration = max(float(duration), 0.4)
        sentences = split_sentences(scene.voiceover)
        weights = [max(len(sentence), 1) for sentence in sentences]
        total_weight = sum(weights)
        local = 0.0
        for sentence, weight in zip(sentences, weights, strict=True):
            piece = duration * (weight / total_weight)
            start = cursor + local
            end = cursor + local + piece
            cues.append(Cue(start=start, end=end, text=sentence))
            local += piece
        cursor += duration
    return _normalize_cues(cues)


def _normalize_cues(cues: list[Cue]) -> list[Cue]:
    if not cues:
        return []
    fixed: list[Cue] = []
    for index, cue in enumerate(cues):
        start = max(cue.start, 0.0)
        end = max(cue.end, start + 0.2)
        if index + 1 < len(cues):
            end = min(end, max(cues[index + 1].start, start + 0.2))
        if fixed and start < fixed[-1].end:
            start = fixed[-1].end
            end = max(end, start + 0.2)
        fixed.append(Cue(start=start, end=end, text=cue.text))
    return fixed


def format_srt_timestamp(seconds: float) -> str:
    millis = int(round(max(seconds, 0.0) * 1000))
    hours, rem = divmod(millis, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def format_ass_timestamp(seconds: float) -> str:
    centis = int(round(max(seconds, 0.0) * 100))
    hours, rem = divmod(centis, 360_000)
    minutes, rem = divmod(rem, 6_000)
    secs, cs = divmod(rem, 100)
    return f"{hours:d}:{minutes:02d}:{secs:02d}.{cs:02d}"


def write_srt(cues: list[Cue], path: Path) -> None:
    lines: list[str] = []
    for index, cue in enumerate(cues, start=1):
        lines.append(str(index))
        lines.append(f"{format_srt_timestamp(cue.start)} --> {format_srt_timestamp(cue.end)}")
        lines.append(cue.text)
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def write_ass(cues: list[Cue], path: Path, font_name: str = "DejaVu Sans") -> None:
    style_format = (
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, "
        "ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding"
    )
    style_line = (
        f"Style: Default,{font_name},72,&H00FFFFFF,&H000000FF,&H00000000,"
        "&H80000000,-1,0,0,0,100,100,0,0,1,5,0,5,70,70,80,1"
    )
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1080\n"
        "PlayResY: 1920\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        f"{style_format}\n"
        f"{style_line}\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    events = []
    for cue in cues:
        text = cue.text.replace("\n", "\\N").replace("{", "(").replace("}", ")")
        events.append(
            f"Dialogue: 0,{format_ass_timestamp(cue.start)},{format_ass_timestamp(cue.end)},"
            f"Default,,0,0,0,,{text}"
        )
    path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def try_whisper_cues(audio_path: Path, model_name: str = "tiny") -> list[Cue] | None:
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        logger.info("faster-whisper is not installed, using duration-based subtitles")
        return None
    try:
        model = WhisperModel(model_name, device="cpu", compute_type="int8")
        segments, _info = model.transcribe(str(audio_path), word_timestamps=False)
        cues = [
            Cue(start=float(seg.start), end=float(seg.end), text=seg.text.strip())
            for seg in segments
            if seg.text and seg.text.strip()
        ]
        return cues or None
    except Exception as exc:
        logger.warning("faster-whisper failed, falling back to duration timings: %s", exc)
        return None
