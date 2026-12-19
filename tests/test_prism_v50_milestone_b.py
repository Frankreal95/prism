"""Prism v5.0 Milestone B tests: pack_spec schema, studio-pack card, 7-part asset-prompt,
pure-Pillow OKLab pack checks (ground/drift/safe-space/seam), diagnose integration, and lazy loading."""
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest
from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skill/scripts/prism.py"
SCHEMA_PATH = ROOT / "skill/schemas/pack-spec.v1.schema.json"
STUDIO_CARD = ROOT / "skill/cards/studio-pack.md"
SKILL_MD = ROOT / "skill/SKILL.md"


def _write_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _run_cli(*args, env=None):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=60,
        env=env,
    )


def _private_env(tmp_path):
    env = os.environ.copy()
    env["PRISM_HOME"] = str(tmp_path / "prism_home")
    return env


def _vera_manifest(edge_mode="solid", ground="#121316"):
    return {
        "pack_spec": {
            "schema_version": 1,
            "id": "vera-dark-studio",
            "ground": ground,
            "edge_mode": edge_mode,
            "identity": "VERA S1 over-ear headphones with unified headband and earcup geometry",
            "materials": ["warm brushed titanium", "burnished copper accents"],
            "lighting": {
                "key": "upper-left softbox",
                "temperature_k": 4300,
                "rim": "subtle warm edge light",
            },
            "camera": {
                "projection": "perspective",
                "lens_mm": 85,
            },
            "canvas": {
                "ratio": "16:9",
                "width": 2400,
                "height": 1350,
            },
            "constraints": {
                "no_text": True,
                "no_watermark": True,
                "no_ui": True,
            },
        },
        "assets": [
            {
                "id": "s1-hero",
                "kind": "generated",
                "role": "stage",
                "caption": "示意",
                "src": "s1-hero.png",
                "shot": "assembled three-quarter hero view",
                "subject_box": [0.42, 0.14, 0.88, 0.86],
                "safe_rect": [0.06, 0.20, 0.36, 0.76],
            },
            {
                "id": "s1-exploded",
                "kind": "generated",
                "role": "stage",
                "caption": "示意",
                "src": "s1-exploded.png",
                "shot": "precision exploded assembly along one mechanical axis",
                "subject_box": [0.12, 0.14, 0.58, 0.86],
                "safe_rect": [0.66, 0.20, 0.94, 0.76],
                "reference_assets": ["s1-hero"],
                "layers": [{"id": "driver", "role": "foreground"}],
            },
        ],
    }


def _hex_to_rgb(hex_color):
    hx = hex_color.lstrip("#")
    return tuple(int(hx[i:i + 2], 16) for i in (0, 2, 4))


def _make_solid_png(path, bg_hex, size=(240, 160), subject_rect=None, subject_hex="#B87333"):
    im = Image.new("RGB", size, _hex_to_rgb(bg_hex))
    if subject_rect is not None:
        w, h = size
        draw = ImageDraw.Draw(im)
        box = (
            int(round(subject_rect[0] * w)),
            int(round(subject_rect[1] * h)),
            int(round(subject_rect[2] * w)),
            int(round(subject_rect[3] * h)),
        )
        draw.rectangle(box, fill=_hex_to_rgb(subject_hex))
    im.save(path, format="PNG")
    return path


def _paint_checker(draw, box, c1="#08090B", c2="#F0F0F0", cell=4):
    x0, y0, x1, y1 = box
    rgb1, rgb2 = _hex_to_rgb(c1), _hex_to_rgb(c2)
    for y in range(y0, y1, cell):
        for x in range(x0, x1, cell):
            color = rgb1 if (((x - x0) // cell) + ((y - y0) // cell)) % 2 == 0 else rgb2
            draw.rectangle((x, y, min(x + cell - 1, x1 - 1), min(y + cell - 1, y1 - 1)), fill=color)


# =============================================================================
# Schema, Backward Compatibility & Budgets
# =============================================================================

def test_v50b_schema_valid_and_accepts_legacy_manifests():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    validator = jsonschema.Draft202012Validator(schema)

    validator.validate(_vera_manifest())

    # Legacy object manifest without pack_spec
    legacy_obj = {
        "assets": [
            {"id": "p1", "kind": "licensed", "role": "evidence", "license": "CC BY 4.0", "credit": "Photo A"}
        ]
    }
    validator.validate(legacy_obj)

    # Legacy bare array manifest
    legacy_arr = [
        {"id": "c1", "kind": "generated", "role": "concept", "caption": "示意"}
    ]
    validator.validate(legacy_arr)


def test_v50b_schema_rejects_invalid_pack_spec_and_bad_coords():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)

    bad_version = _vera_manifest()
    bad_version["pack_spec"]["schema_version"] = 2
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(bad_version)

    bad_ground = _vera_manifest()
    bad_ground["pack_spec"]["ground"] = "121316"
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(bad_ground)

    bad_edge = _vera_manifest()
    bad_edge["pack_spec"]["edge_mode"] = "feather"
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(bad_edge)

    bad_box = _vera_manifest()
    bad_box["assets"][0]["subject_box"] = [0.1, 0.2, 1.4, 0.8]
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(bad_box)

    bad_extra = _vera_manifest()
    bad_extra["pack_spec"]["seed"] = 42
    with pytest.raises(jsonschema.ValidationError):
        validator.validate(bad_extra)


def test_v50b_read_manifest_legacy_and_extended_fields(tmp_path):
    from skill.scripts import prism_assets

    legacy_path = _write_json(tmp_path / "legacy.json", [
        {"id": "p1", "kind": "licensed", "role": "evidence", "license": "CC0", "credit": "Author"}
    ])
    entries = prism_assets.read_manifest(legacy_path)
    assert len(entries) == 1 and entries[0]["id"] == "p1"

    ext_path = _write_json(tmp_path / "ext.json", _vera_manifest())
    ext_entries = prism_assets.read_manifest(ext_path)
    assert len(ext_entries) == 2
    assert ext_entries[1]["reference_assets"] == ["s1-hero"]
    assert ext_entries[1]["layers"] == [{"id": "driver", "role": "foreground"}]

    # Reversed coordinates must fail validation
    reversed_manifest = _vera_manifest()
    reversed_manifest["assets"][0]["safe_rect"] = [0.7, 0.2, 0.3, 0.8]
    bad_path = _write_json(tmp_path / "bad_rect.json", reversed_manifest)
    with pytest.raises(ValueError, match="x0 < x1"):
        prism_assets.read_manifest(bad_path)


def test_v50b_doc_budgets_and_studio_card_content():
    assert STUDIO_CARD.is_file()
    card_bytes = STUDIO_CARD.read_bytes()
    assert len(card_bytes) <= 4_096, f"studio-pack.md too large: {len(card_bytes)} B"
    text = card_bytes.decode("utf-8")
    for token in ("身份", "材质", "光照", "环境", "构图", "媒介", "reference_assets", "prompt_only", "safe_rect", "solid", "transparent"):
        assert token in text, token
    assert len(SKILL_MD.read_bytes()) <= 12_198


# =============================================================================
# 7-Segment Prompt Compilation
# =============================================================================

def test_v50b_asset_prompt_seven_segments_and_shot_delta(tmp_path):
    assets_path = _write_json(tmp_path / "assets.json", _vera_manifest())

    hero_proc = _run_cli("asset-prompt", "--assets", str(assets_path), "--id", "s1-hero", "--provider", "host")
    assert hero_proc.returncode == 0, hero_proc.stderr
    hero = json.loads(hero_proc.stdout)

    exp_proc = _run_cli("asset-prompt", "--assets", str(assets_path), "--id", "s1-exploded", "--provider", "host")
    assert exp_proc.returncode == 0, exp_proc.stderr
    exploded = json.loads(exp_proc.stdout)

    expected_headers = [
        "[IDENTITY LOCK]",
        "[MATERIAL LOCK]",
        "[STUDIO LIGHTING LOCK]",
        "[GROUND LOCK]",
        "[SHOT DELTA]",
        "[COMPOSITION]",
        "[NEGATIVE CONSTRAINTS]",
    ]
    for payload in (hero, exploded):
        assert payload["pack_id"] == "vera-dark-studio"
        assert payload["provider"] == "host"
        assert payload["post_checks"] == ["ground_match", "edge_blend", "safe_rect", "identity_review"]
        assert "typography" in payload["avoid"]
        assert "watermark" in payload["avoid"]
        assert "interface" in payload["avoid"]
        positions = [payload["prompt"].index(h) for h in expected_headers]
        assert positions == sorted(positions)

    # Shared studio anchors are reused identically across shots
    for anchor in ("warm brushed titanium", "burnished copper accents", "upper-left softbox", "#121316"):
        assert anchor in hero["prompt"]
        assert anchor in exploded["prompt"]

    # Shot deltas differ clearly
    assert "assembled three-quarter hero view" in hero["prompt"]
    assert "precision exploded assembly along one mechanical axis" in exploded["prompt"]

    # Hero has no reference_assets -> prompt_only boundary; exploded references s1-hero on host
    assert hero["reference_assets"] == []
    assert hero["identity_lock"] == "prompt_only"
    assert hero["identity_verification"] == "manual_required"
    assert exploded["reference_assets"] == ["s1-hero"]
    assert "identity_lock" not in exploded


def test_v50b_asset_prompt_text_only_provider_marks_prompt_only(tmp_path):
    assets_path = _write_json(tmp_path / "assets.json", _vera_manifest())
    proc = _run_cli("asset-prompt", "--assets", str(assets_path), "--id", "s1-exploded", "--provider", "local-image")
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert out["provider"] == "local-image"
    assert out["reference_assets"] == ["s1-hero"]
    assert out["identity_lock"] == "prompt_only"
    assert out["identity_verification"] == "manual_required"
    assert "verify structural identity manually" in out["prompt"]


def test_v50b_asset_prompt_invalid_args_and_aliasing(tmp_path):
    assets_path = _write_json(tmp_path / "assets.json", _vera_manifest())
    out_alias = _run_cli("asset-prompt", "--assets", str(assets_path), "--id", "s1-hero", "--out", str(assets_path))
    assert out_alias.returncode == 2
    assert "refusing to overwrite" in out_alias.stderr

    missing_pack = _write_json(tmp_path / "legacy.json", {"assets": [{"id": "p1", "kind": "generated", "role": "stage", "caption": "示意"}]})
    no_pack = _run_cli("asset-prompt", "--assets", str(missing_pack), "--check-pack")
    assert no_pack.returncode == 2


# =============================================================================
# Pixel Checks: D-pack-ground, D-pack-drift, D-pack-safe-space
# =============================================================================

def test_v50b_pack_ground_matching_passes(tmp_path):
    manifest = _vera_manifest()
    _make_solid_png(tmp_path / "s1-hero.png", "#121316", subject_rect=manifest["assets"][0]["subject_box"])
    _make_solid_png(tmp_path / "s1-exploded.png", "#121316", subject_rect=manifest["assets"][1]["subject_box"])
    assets_path = _write_json(tmp_path / "assets.json", manifest)

    proc = _run_cli("asset-prompt", "--assets", str(assets_path), "--check-pack")
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert out["pack_id"] == "vera-dark-studio"
    assert out["assets_checked"] == 2
    assert out["unverified"] == []
    assert out["findings"] == []
    assert out["drift"]["status"] == "ok"
    assert out["drift"]["max_pair_delta"] == 0.0
    assert out["per_asset"]["s1-hero"]["ground"]["status"] == "good"


def test_v50b_pack_ground_minor_and_major(tmp_path):
    # #1C1E23 vs #121316 -> delta_ok ~ 0.0483 (minor)
    manifest_minor = _vera_manifest()
    manifest_minor["assets"] = manifest_minor["assets"][:1]
    _make_solid_png(tmp_path / "s1-hero.png", "#1C1E23", subject_rect=manifest_minor["assets"][0]["subject_box"])
    minor_path = _write_json(tmp_path / "minor.json", manifest_minor)
    minor_proc = _run_cli("asset-prompt", "--assets", str(minor_path), "--check-pack")
    assert minor_proc.returncode == 0
    minor_out = json.loads(minor_proc.stdout)
    g_minor = [f for f in minor_out["findings"] if f["id"] == "D-pack-ground"]
    assert len(g_minor) == 1 and g_minor[0]["severity"] == "minor", g_minor

    # #2A2D35 vs #121316 -> delta_ok ~ 0.1109 across all 4 sides (major)
    manifest_major = _vera_manifest()
    manifest_major["assets"] = manifest_major["assets"][:1]
    _make_solid_png(tmp_path / "s1-hero.png", "#2A2D35", subject_rect=manifest_major["assets"][0]["subject_box"])
    major_path = _write_json(tmp_path / "major.json", manifest_major)
    major_proc = _run_cli("asset-prompt", "--assets", str(major_path), "--check-pack")
    assert major_proc.returncode == 0
    major_out = json.loads(major_proc.stdout)
    g_major = [f for f in major_out["findings"] if f["id"] == "D-pack-ground"]
    assert len(g_major) == 1 and g_major[0]["severity"] == "major", g_major


def test_v50b_pack_ground_transparent_alpha_composite(tmp_path):
    from skill.scripts.prism_lib import asset_pack

    manifest = _vera_manifest(edge_mode="transparent", ground="#F6F3ED")
    manifest["assets"] = manifest["assets"][:1]

    # Transparent outer perimeter with black underlying RGB (0,0,0,0) must composite cleanly onto #F6F3ED.
    im = Image.new("RGBA", (240, 160), (0, 0, 0, 0))
    draw = ImageDraw.Draw(im)
    draw.rectangle((100, 30, 200, 130), fill=(184, 115, 51, 255))
    im.save(tmp_path / "s1-hero.png", format="PNG")
    assets_path = _write_json(tmp_path / "assets.json", manifest)

    res = asset_pack.check_pack(assets_path)
    assert res["unverified"] == []
    assert res["findings"] == []
    assert res["per_asset"]["s1-hero"]["ground"]["status"] == "good"
    assert res["per_asset"]["s1-hero"]["ground"]["delta_ok"] == 0.0


def test_v50b_pack_ground_inconclusive_when_subject_covers_edges(tmp_path):
    from skill.scripts.prism_lib import asset_pack

    manifest = _vera_manifest()
    manifest["assets"] = manifest["assets"][:1]
    manifest["assets"][0]["subject_box"] = [0.0, 0.0, 1.0, 1.0]
    _make_solid_png(tmp_path / "s1-hero.png", "#121316")
    assets_path = _write_json(tmp_path / "assets.json", manifest)

    res = asset_pack.check_pack(assets_path)
    assert res["per_asset"]["s1-hero"]["ground"]["status"] == "inconclusive"
    assert res["unverified"] == [{"id": "s1-hero", "reason": "insufficient_background_samples"}]
    assert res["findings"] == []


def test_v50b_pack_ground_excludes_high_texture_edges_and_returns_inconclusive(tmp_path):
    from skill.scripts.prism_lib import asset_pack

    manifest = _vera_manifest()
    manifest["assets"] = manifest["assets"][:1]
    manifest["assets"][0].pop("subject_box")
    im = Image.new("RGB", (240, 160), _hex_to_rgb("#121316"))
    draw = ImageDraw.Draw(im)
    _paint_checker(draw, (0, 0, 240, 160), c1="#121316", c2="#E0E0E0", cell=3)
    im.save(tmp_path / "s1-hero.png", format="PNG")
    assets_path = _write_json(tmp_path / "assets.json", manifest)

    res = asset_pack.check_pack(assets_path)
    assert res["per_asset"]["s1-hero"]["ground"]["status"] == "inconclusive"
    assert res["per_asset"]["s1-hero"]["ground"]["excluded_texture_tiles"] > 0


def test_v50b_pack_drift_minor_and_major(tmp_path):
    from skill.scripts.prism_lib import asset_pack

    # Minor drift: #121316 vs #1C1E23 (~0.0483)
    manifest = _vera_manifest()
    _make_solid_png(tmp_path / "s1-hero.png", "#121316", subject_rect=manifest["assets"][0]["subject_box"])
    _make_solid_png(tmp_path / "s1-exploded.png", "#1C1E23", subject_rect=manifest["assets"][1]["subject_box"])
    minor_path = _write_json(tmp_path / "drift_minor.json", manifest)
    minor_res = asset_pack.check_pack(minor_path)
    drift_minor = [f for f in minor_res["findings"] if f["id"] == "D-pack-drift"]
    assert len(drift_minor) == 1 and drift_minor[0]["severity"] == "minor", drift_minor

    # Major drift: #121316 vs #2A2D35 (~0.1109) with adequate samples
    _make_solid_png(tmp_path / "s1-exploded.png", "#2A2D35", subject_rect=manifest["assets"][1]["subject_box"])
    major_res = asset_pack.check_pack(minor_path)
    drift_major = [f for f in major_res["findings"] if f["id"] == "D-pack-drift"]
    assert len(drift_major) == 1 and drift_major[0]["severity"] == "major", drift_major


def test_v50b_pack_safe_space_clean_vs_busy(tmp_path):
    from skill.scripts.prism_lib import asset_pack

    manifest = _vera_manifest()
    manifest["assets"] = manifest["assets"][:1]
    safe = manifest["assets"][0]["safe_rect"]

    # Clean safe_rect passes
    _make_solid_png(tmp_path / "s1-hero.png", "#121316", subject_rect=manifest["assets"][0]["subject_box"])
    assets_path = _write_json(tmp_path / "assets.json", manifest)
    clean_res = asset_pack.check_pack(assets_path)
    assert clean_res["per_asset"]["s1-hero"]["safe_space"]["status"] == "clean"
    assert not any(f["id"] == "D-pack-safe-space" for f in clean_res["findings"])

    # Busy high-contrast checkerboard inside safe_rect triggers minor D-pack-safe-space
    im = Image.new("RGB", (240, 160), _hex_to_rgb("#121316"))
    draw = ImageDraw.Draw(im)
    w, h = im.size
    box = (int(safe[0] * w), int(safe[1] * h), int(safe[2] * w), int(safe[3] * h))
    _paint_checker(draw, box, c1="#101114", c2="#ECEEF2", cell=2)
    im.save(tmp_path / "s1-hero.png", format="PNG")
    busy_res = asset_pack.check_pack(assets_path)
    assert busy_res["per_asset"]["s1-hero"]["safe_space"]["status"] == "busy"
    ss = [f for f in busy_res["findings"] if f["id"] == "D-pack-safe-space"]
    assert len(ss) == 1 and ss[0]["severity"] == "minor", ss


# =============================================================================
# Rendered Seam Helper
# =============================================================================

def test_v50b_check_rendered_seam_positive_and_negative():
    from skill.scripts.prism_lib import asset_pack

    # Seamless box blends into ground -> passes
    seamless = Image.new("RGB", (320, 220), _hex_to_rgb("#121316"))
    res_ok = asset_pack.check_rendered_seam(
        seamless,
        [{"id": "s1-hero", "box": [60, 40, 240, 180], "blend_with_ground": True}],
        "#121316",
    )
    assert res_ok["passed"] is True
    assert res_ok["findings"] == []

    # Distinct mismatched box (>= 80 px edges) triggers D-pack-seam minor
    seamed = Image.new("RGB", (320, 220), _hex_to_rgb("#121316"))
    draw = ImageDraw.Draw(seamed)
    draw.rectangle((60, 40, 240, 180), fill=_hex_to_rgb("#262932"))
    res_bad = asset_pack.check_rendered_seam(
        seamed,
        [{"id": "s1-hero", "box": [60, 40, 240, 180], "blend_with_ground": True}],
        "#121316",
    )
    assert res_bad["passed"] is False
    assert all(f["id"] == "D-pack-seam" and f["severity"] == "minor" for f in res_bad["findings"])
    assert len(res_bad["seams"]) == 4

    # Short box (< 80 CSS px on all sides) is not flagged
    short_box = Image.new("RGB", (320, 220), _hex_to_rgb("#121316"))
    ImageDraw.Draw(short_box).rectangle((60, 40, 120, 100), fill=_hex_to_rgb("#262932"))
    res_short = asset_pack.check_rendered_seam(
        short_box,
        [{"id": "thumb", "box": [60, 40, 120, 100]}],
        "#121316",
    )
    assert res_short["passed"] is True


# =============================================================================
# Diagnose Integration, Waiver & Lazy Loading
# =============================================================================

def test_v50b_diagnose_integrates_pack_spec_and_waive(tmp_path):
    manifest = _vera_manifest()
    manifest["assets"] = manifest["assets"][:1]
    manifest["assets"][0]["selector"] = "#hero-img"
    _make_solid_png(tmp_path / "s1-hero.png", "#23252C", subject_rect=manifest["assets"][0]["subject_box"])
    assets_path = _write_json(tmp_path / "assets.json", manifest)

    page = tmp_path / "stage.html"
    page.write_text(
        "<!doctype html><html><head><meta charset='utf-8'></head>"
        "<body style='margin:0;padding:32px;background:#121316;color:#E5E7EB'>"
        "<img id='hero-img' data-asset='s1-hero' src='s1-hero.png' alt='示意' width='240' height='160'>"
        "<p>示意</p></body></html>",
        encoding="utf-8",
    )

    proc = _run_cli(
        "diagnose", str(page),
        "--assets", str(assets_path),
        "--medium", "static",
        "--viewports", "1440x900",
        env=_private_env(tmp_path),
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    out = json.loads(proc.stdout)
    assert out["asset_pack"]["pack_id"] == "vera-dark-studio"
    assert out["asset_pack"]["ground"] == "#121316"
    assert out["asset_pack"]["assets_checked"] == 1
    assert "D-pack-ground" in {f["id"] for f in out["findings"]}

    waived_proc = _run_cli(
        "diagnose", str(page),
        "--assets", str(assets_path),
        "--medium", "static",
        "--viewports", "1440x900",
        "--waive", "D-pack-ground:Approved studio vignette test",
        env=_private_env(tmp_path),
    )
    assert waived_proc.returncode == 0, waived_proc.stderr
    waived_out = json.loads(waived_proc.stdout)
    assert "D-pack-ground" not in {f["id"] for f in waived_out["findings"]}
    assert any(w["id"] == "D-pack-ground" for w in waived_out["waived"])


def test_v50b_diagnose_without_pack_spec_omits_asset_pack_key(tmp_path):
    img = _make_solid_png(tmp_path / "photo.png", "#121316")
    legacy_assets = _write_json(tmp_path / "legacy_assets.json", {
        "assets": [{"id": "p1", "kind": "generated", "role": "stage", "caption": "示意", "selector": "#p1"}]
    })
    page = tmp_path / "plain.html"
    page.write_text(
        f"<!doctype html><html><head><meta charset='utf-8'></head>"
        f"<body style='margin:0;padding:32px;background:#FFFFFF;color:#111827'>"
        f"<img id='p1' src='{img.name}' alt='示意' width='240' height='160'><p>示意</p></body></html>",
        encoding="utf-8",
    )
    proc = _run_cli(
        "diagnose", str(page),
        "--assets", str(legacy_assets),
        "--medium", "static",
        "--viewports", "1440x900",
        env=_private_env(tmp_path),
    )
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert "asset_pack" not in out


def test_v50b_palette_and_lookup_do_not_import_asset_pack(tmp_path):
    probe = (
        "import importlib.util, json, os, sys; "
        f"os.environ['PRISM_HOME'] = {str(tmp_path / 'st')!r}; "
        f"spec = importlib.util.spec_from_file_location('prism_cli_probe_b', {str(SCRIPT)!r}); "
        "mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); "
        "mod.main(['lookup', '--surface', 'html', '--axes', 'task=decide,medium=static']); "
        "mod.main(['palette', '--axes', 'task=decide,medium=static']); "
        "loaded = sorted(k for k in sys.modules if 'asset_pack' in k); "
        "print('__LOADED__=' + json.dumps(loaded))"
    )
    proc = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, timeout=40)
    assert proc.returncode == 0, proc.stderr
    marker = next(line for line in proc.stdout.splitlines() if line.startswith("__LOADED__="))
    assert json.loads(marker.split("=", 1)[1]) == []


def test_v50b_explain_supports_pack_rules():
    proc = _run_cli("lookup", "--explain", "D-pack-ground")
    assert proc.returncode == 0, proc.stderr
    info = json.loads(proc.stdout)
    assert info["id"] == "D-pack-ground"
    assert info["kind"] == "diagnostic"
    assert info["waivable"] is True
