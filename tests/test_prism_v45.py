"""v4.5 Context-Routed Craft Lexicon: catalog shape, surface/medium routing, track routing, wire budget, explain."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skill/scripts/prism.py"
LEXICON = ROOT / "skill/cards/craft-lexicon.yaml"
spec = importlib.util.spec_from_file_location("prism_v45_engine", SCRIPT)
prism = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prism)

FAMILIES = {"Spatial & Figure-Ground": 5, "Optical Typography & Micro-Craft": 6,
            "Perceptual Signal & Information Scent": 4, "Tactile Continuity & State Physics": 6}
LIVE_ONLY = {"hermetic-sticky-seal", "object-constancy-zero-shift", "idempotent-url-state",
             "fitts-forgiveness-and-hysteresis", "interruptible-damped-motion", "layered-drawer-disclosure"}
REMASTER = {"oklch-jewel-calibration", "figure-ground-elevation", "gravity-anchor-counterweight",
            "semantic-recession", "inline-micro-evidence", "cjk-latin-dual-run"}
ENTRIES = yaml.safe_load(LEXICON.read_text(encoding="utf-8"))["entries"]


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("PRISM_HOME", str(tmp_path / "state"))


def lookup(*args):
    proc = subprocess.run([sys.executable, "-B", str(SCRIPT), "lookup", *map(str, args)], capture_output=True, timeout=60)
    assert proc.returncode == 0, proc.stderr.decode()
    assert len(proc.stdout) < 2048 and proc.stdout.endswith(b"\n")
    return json.loads(proc.stdout)


def craft_ids(result):
    return [c["id"] for c in result.get("craft_directives", [])]


def test_catalog_has_twenty_one_complete_entries_across_four_families():
    assert len(ENTRIES) == 21 and len({e["id"] for e in ENTRIES}) == 21
    assert {f: sum(e["family"] == f for e in ENTRIES) for f in FAMILIES} == FAMILIES
    for e in ENTRIES:
        assert all(e.get(k) for k in ("id", "family", "term_zh", "surfaces", "axes", "directive", "observable_gate")), e["id"]
        assert 3 <= len(e["term_zh"]) <= 6 and e["directive"].isascii() and 32 <= len(e["directive"]) <= 52, e["id"]
        if e["family"] == "Tactile Continuity & State Physics":
            assert e["surfaces"] == ["html"] and e["media"] == ["live"], e["id"]
        else:
            assert e["surfaces"] == ["ppt", "html"] and "media" not in e, e["id"]
    assert {e["id"] for e in ENTRIES if e.get("media") == ["live"]} == LIVE_ONLY


def test_bare_interpreter_reader_matches_pyyaml():
    # Unbranded lookups run without PyYAML; the fallback reader must see exactly what PyYAML sees.
    assert prism.craft_entries_subset(LEXICON.read_text(encoding="utf-8")) == ENTRIES


def test_ppt_lookup_returns_five_or_six_without_live_html_directives():
    result = lookup("--surface", "ppt")
    assert 5 <= len(craft_ids(result)) <= 6 and not LIVE_ONLY & set(craft_ids(result))
    assert all(set(c) == {"id", "term", "directive"} for c in result["craft_directives"])
    # Even when the reader asks for a live medium, a deck never receives live-HTML directives.
    live_axes = craft_ids(lookup("--surface", "ppt", "--axes", "medium=live,density=dense"))
    assert live_axes and not LIVE_ONLY & set(live_axes)


@pytest.mark.parametrize("medium", ["print", "static", "projector"])
def test_static_html_media_exclude_live_directives(medium):
    ids = craft_ids(lookup("--surface", "html", "--axes", f"medium={medium}"))
    assert ids and not LIVE_ONLY & set(ids)


def test_live_dense_html_routes_tactile_directives():
    result = lookup("--surface", "html", "--axes", "medium=live,density=dense")
    ids = craft_ids(result)
    assert 5 <= len(ids) <= 6 and {"hermetic-sticky-seal", "object-constancy-zero-shift"} <= set(ids)
    assert len(LIVE_ONLY & set(ids)) >= 3 and "omitted" not in result and len(result["lenses"]) == 2


def test_elevate_in_place_track_routes_remaster_primitives(tmp_path):
    fresh = set(craft_ids(lookup("--surface", "ppt", "--track", "fresh")))
    flag = craft_ids(lookup("--surface", "ppt", "--track", "elevate_in_place"))
    assert len(REMASTER & set(flag)) >= 5 and len(REMASTER & set(flag)) > len(REMASTER & fresh)
    reader = {"action": "approve", "success": "decision", "decision_basis": "evidence"}
    for extra in ({"track": "elevate_in_place"}, {"baseline_triage": {"recommended_track": "elevate_in_place"}}):
        brief = tmp_path / "brief.json"
        brief.write_text(json.dumps({"reader": reader, **extra}))
        assert len(REMASTER & set(craft_ids(lookup("--surface", "ppt", "--brief", brief)))) >= 4


def test_bad_brief_track_is_refused(tmp_path):
    brief = tmp_path / "brief.json"
    brief.write_text(json.dumps({"reader": {"action": "a", "success": "b", "decision_basis": "c"}, "track": "redo"}))
    proc = subprocess.run([sys.executable, str(SCRIPT), "lookup", "--surface", "ppt", "--brief", brief], capture_output=True)
    assert proc.returncode == 2 and b"track" in proc.stderr


def test_ruling_notes_yield_to_craft_directives_but_stay_explainable():
    result = prism.lookup_axes("html", {"medium": "live", "density": "dense"})
    assert all("note" not in r for r in result["resolved"]) and len(result["craft_directives"]) >= 5
    noted = next(r["rule"] for r in result["resolved"] if r.get("winner"))
    assert any("note" in case for case in prism.explain(noted)["cases"])


@pytest.mark.parametrize("craft", [e["id"] for e in ENTRIES])
def test_explain_returns_full_craft_card(craft):
    card = lookup("--explain", craft)
    entry = next(e for e in ENTRIES if e["id"] == craft)
    assert card == {"kind": "craft", **entry}


def test_skill_documents_craft_lexicon_within_budget():
    skill = ROOT / "skill/SKILL.md"
    assert skill.stat().st_size <= 12288
    content = skill.read_text(encoding="utf-8")
    assert "v4.5" in content and "craft_directives" in content and "--track" in content
