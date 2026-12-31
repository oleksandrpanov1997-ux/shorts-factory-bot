import pytest
from pydantic import ValidationError

from services.script import ScriptError, extract_json_object, local_script, parse_script

VALID = {
    "title": "Почему заявки теряются",
    "description": "Короткий разбор без ИИ-бота.",
    "scenes": [
        {"voiceover": "Первая сцена.", "image_prompt": "scene one vertical"},
        {"voiceover": "Вторая сцена.", "image_prompt": "scene two vertical"},
        {"voiceover": "Третья сцена.", "image_prompt": "scene three vertical"},
        {"voiceover": "Четвёртая сцена.", "image_prompt": "scene four vertical"},
    ],
}


def test_parse_valid_script() -> None:
    script = parse_script(VALID)
    assert script.title.startswith("Почему")
    assert len(script.scenes) == 4


def test_parse_markdown_fenced_json() -> None:
    raw = """```json
{
  "title": "Тема",
  "description": "Описание",
  "scenes": [
    {"voiceover": "A.", "image_prompt": "a"},
    {"voiceover": "B.", "image_prompt": "b"},
    {"voiceover": "C.", "image_prompt": "c"},
    {"voiceover": "D.", "image_prompt": "d"},
    {"voiceover": "E.", "image_prompt": "e"}
  ]
}
```"""
    script = parse_script(raw)
    assert len(script.scenes) == 5


def test_extract_json_from_surrounding_text() -> None:
    raw = 'noise {"title": "T", "description": "D", "scenes": []} tail'
    data = extract_json_object(raw)
    assert data["title"] == "T"


def test_reject_too_few_scenes() -> None:
    payload = dict(VALID)
    payload["scenes"] = VALID["scenes"][:3]
    with pytest.raises(ValidationError):
        parse_script(payload)


def test_reject_too_many_scenes() -> None:
    payload = dict(VALID)
    extra = {"voiceover": "Ещё.", "image_prompt": "extra"}
    payload["scenes"] = VALID["scenes"] + [extra, extra, extra]
    with pytest.raises(ValidationError):
        parse_script(payload)


def test_reject_missing_json() -> None:
    with pytest.raises((ScriptError, ValueError)):
        parse_script("not a json object")


def test_local_script_has_four_to_six_scenes() -> None:
    script = local_script("Почему бизнес теряет 40% заявок без ИИ-бота")
    assert 4 <= len(script.scenes) <= 6
    assert script.title
    assert all(scene.voiceover and scene.image_prompt for scene in script.scenes)
