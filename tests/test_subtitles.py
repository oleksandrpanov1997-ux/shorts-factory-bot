from pathlib import Path

from services.script import Scene
from services.subtitles import (
    build_cues_from_durations,
    format_srt_timestamp,
    split_sentences,
    write_ass,
    write_srt,
)


def test_split_sentences() -> None:
    parts = split_sentences("Первая фраза. Вторая фраза! Третья?")
    assert parts == ["Первая фраза.", "Вторая фраза!", "Третья?"]


def test_subtitle_timings_follow_scene_durations() -> None:
    scenes = [
        Scene(voiceover="Раз. Два.", image_prompt="a"),
        Scene(voiceover="Три.", image_prompt="b"),
    ]
    durations = [4.0, 2.0]
    cues = build_cues_from_durations(scenes, durations)
    assert cues[0].start == 0.0
    assert cues[-1].end == 6.0
    assert cues[0].end <= cues[1].start + 1e-6
    assert cues[1].end <= 4.0 + 1e-6
    assert cues[2].start >= 4.0 - 1e-6
    total = sum(cue.end - cue.start for cue in cues)
    assert abs(total - 6.0) < 0.05


def test_write_srt_and_ass(tmp_path: Path) -> None:
    scenes = [Scene(voiceover="Привет мир.", image_prompt="x")]
    cues = build_cues_from_durations(scenes, [1.5])
    srt_path = tmp_path / "subs.srt"
    ass_path = tmp_path / "subs.ass"
    write_srt(cues, srt_path)
    write_ass(cues, ass_path)
    srt = srt_path.read_text(encoding="utf-8")
    ass = ass_path.read_text(encoding="utf-8")
    assert "00:00:00,000 -->" in srt
    assert "Привет мир." in srt
    assert "PlayResX: 1080" in ass
    assert "PlayResY: 1920" in ass
    assert "Alignment" in ass or ",5," in ass
    assert format_srt_timestamp(1.5) == "00:00:01,500"
