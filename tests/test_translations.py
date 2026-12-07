"""The texts the code refers to exist, in both languages."""

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).parent.parent / "custom_components" / "sonoff_r5"
EN = json.loads((ROOT / "translations" / "en.json").read_text(encoding="utf-8"))
RO = json.loads((ROOT / "translations" / "ro.json").read_text(encoding="utf-8"))


def _keys(node, prefix=""):
    if not isinstance(node, dict):
        return {prefix}
    return set().union(*(_keys(value, f"{prefix}.{key}") for key, value in node.items()))


def _source(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_both_languages_have_the_same_keys():
    assert _keys(EN) == _keys(RO)


def test_placeholders_match():
    def placeholders(node, prefix=""):
        if isinstance(node, str):
            return {prefix: sorted(re.findall(r"\{(\w+)\}", node))}
        found = {}
        for key, value in node.items():
            found.update(placeholders(value, f"{prefix}.{key}"))
        return found

    assert placeholders(EN) == placeholders(RO)


def test_abort_reasons_and_errors_have_a_text():
    flow = _source("config_flow.py")
    remote = EN["config_subentries"]["remote"]
    known = set(remote["abort"]) | set(EN["config"]["abort"])
    assert set(re.findall(r'reason="(\w+)"', flow)) <= known
    problems = set(re.findall(r'(?:return|problem =) "(\w+)"', _source("mappings.py")))
    assert problems == set(remote["error"])
    progress = set(re.findall(r'progress_action="(\w+)"', flow))
    assert progress == set(remote["progress"])


def test_every_action_has_a_name():
    kinds = re.findall(r'^KIND_\w+ = "(\w+)"', _source("const.py"), flags=re.M)
    assert sorted(kinds) == sorted(EN["selector"]["kind"]["options"])
    panel = _source("frontend/panel.js")
    for kind in kinds:
        assert len(re.findall(rf"^    {kind}: ", panel, flags=re.M)) == 2, kind


def test_panel_texts_exist_in_both_languages():
    panel = _source("frontend/panel.js")
    english, romanian = re.findall(r"^  (?:en|ro): \{\n(.*?)^  \},", panel, flags=re.M | re.S)
    keys_en = re.findall(r"^    (\w+): ", english, flags=re.M)
    keys_ro = re.findall(r"^    (\w+): ", romanian, flags=re.M)
    assert keys_en == keys_ro
    # every text is used, and nothing asks for a text that does not exist
    used = set(re.findall(r"\bt\.(\w+)", panel)) | set(
        re.findall(r"this\._t\.(\w+)", panel)
    )
    dynamic = {"short", "double", "hold", "shortS", "doubleS", "holdS"} | set(
        re.findall(r'^KIND_\w+ = "(\w+)"', _source("const.py"), flags=re.M)
    )
    assert used <= set(keys_en)
    assert set(keys_en) - used - dynamic == set()
