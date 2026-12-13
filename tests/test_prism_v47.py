"""v4.7 action states, tinted elevations and in-place swatch previews."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skill/scripts/prism.py"
spec = importlib.util.spec_from_file_location("prism_v47_engine", SCRIPT)
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)
color = engine.companion("prism_color")


@pytest.fixture(params=("fresh", "remaster"))
def palette_args(request, tmp_path, monkeypatch):
    monkeypatch.setenv("PRISM_HOME", str(tmp_path / "state"))
    if request.param == "fresh":
        return ["--intent", "Hospital admissions and discharge"]
    source = tmp_path / "source.html"
    source.write_text(
        '<div style="background:#0F766E;color:#FFFFFF">Admissions</div>'
        '<p style="color:#B45309">Discharged</p>',
        encoding="utf-8",
    )
    return ["--from", str(source)]


def run_palette(args, medium, *extra):
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), "palette", *args, "--medium", medium, *extra],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@pytest.mark.parametrize("medium", ["live", "print", "projector"])
def test_action_and_shadow_tokens(palette_args, medium):
    if palette_args[0] == "--intent":
        result = color.generate(palette_args[1], {"medium": medium})
    else:
        result = run_palette(palette_args, medium)
        assert result["mode"] == "remaster"
    assert [s["id"] for s in result["schemes"]] == ["A", "B", "C"]
    channels = color.hex_rgb(color.oklch_hex(.18, .035, result["h0"]))
    for s in result["schemes"]:
        tokens = s["css_vars"]
        action, ink = tokens["--p-action"], tokens["--p-action-ink"]
        lightness, _, hue = color.hex_oklch(action)
        assert color.hue_gap(hue, color.hex_oklch(s["focal"])[2]) < 1
        assert ink == color._on_fill(action)
        assert color.contrast(ink, action) >= 4.5
        shifts = (-.06, -.11) if s["polarity"] == "light" else (.07, .12)
        for state, shift in zip(("hover", "active"), shifts):
            fill = tokens[f"--p-action-{state}"]
            assert color.hex_oklch(fill)[0] - lightness == pytest.approx(shift, abs=.003)
            assert color.contrast(ink, fill) >= 4.5
        for ground in ("--p-bg", "--p-surface"):
            assert color.contrast(tokens["--p-focus-ring"], tokens[ground]) >= 3
        disabled = [tokens[key] for key in ("--p-disabled-bg", "--p-disabled-ink")]
        assert all(color.hex_oklch(fill)[1] < .03 for fill in disabled)
        assert color.contrast(*disabled) >= 4.5
        for size in ("sm", "md"):
            shadow = tokens[f"--p-shadow-{size}"]
            if medium == "print":
                assert shadow == "none"
            else:
                r, g, b = channels
                assert f"rgba({r}, {g}, {b}, " in shadow and "rgba(0, 0, 0," not in shadow
        if medium != "print":
            assert tokens["--p-shadow-sm"] != tokens["--p-shadow-md"]


@pytest.mark.parametrize("intent", ["Hospital admissions", "Industrial battery production"])
def test_fresh_a_tints_secondary_surface_on_screen_and_keeps_white_for_print(intent):
    screen = color.generate(intent, {"medium": "live"}, count=1)
    a = screen["schemes"][0]
    assert a["ground"] == "#FFFFFF"
    assert a["surface"] == a["css_vars"]["--p-surface"] == color.oklch_hex(.976, .005, screen["h0"])
    printed = color.generate(intent, {"medium": "print"}, count=1)["schemes"][0]
    assert printed["ground"] == printed["surface"] == printed["css_vars"]["--p-surface"] == "#FFFFFF"


def test_swatch_contains_a_micro_ui_in_each_scheme(palette_args, tmp_path):
    swatch = tmp_path / "swatch.html"
    result = run_palette(palette_args, "live", "--swatch", str(swatch))
    page = swatch.read_text(encoding="utf-8")
    for panel, scheme in zip(page.split('<section class="plan"')[1:], result["schemes"]):
        assert 'class="sample mini-ui"' in panel
        assert "<h3>" in panel and 'class="muted"' in panel
        assert panel.count("<button ") == 3 and " disabled>" in panel
        assert f'popover id="ui-preview-{scheme["id"]}"' in panel
    assert page.count('class="sample mini-ui"') == 3
    assert "box-shadow:var(--p-shadow-md)" in page
    for token in ("surface", "line", "muted", "action", "action-ink", "action-hover", "action-active",
                  "focus-ring", "disabled-bg", "disabled-ink"):
        assert f"var(--p-{token})" in page


def test_skill_v47_documents_action_states_within_budget():
    skill = ROOT / "skill/SKILL.md"
    assert skill.stat().st_size <= 12288
    content = skill.read_text(encoding="utf-8")
    for term in ("--p-action", "--p-focus-ring", "--p-disabled-", "--p-shadow-"):
        assert term in content
