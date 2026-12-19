"""Prism v5.0 Milestone A tests: storyboard contract, workflow lock, Track C routing, and lazy loading."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skill/scripts/prism.py"
SCHEMA_PATH = ROOT / "skill/schemas/storyboard.v1.schema.json"
LAUNCH_REF = ROOT / "skill/references/launch.md"
SKILL_MD = ROOT / "skill/SKILL.md"


def _vera_storyboard():
    return {
        "schema_version": 1,
        "profile": "launch",
        "driver": "native-scroll",
        "stage": {
            "root": "#journey",
            "pin": "#stage",
            "ground": "#121316",
            "polarity": "dark",
            "forbidden_polarity_flips": True,
        },
        "acts": [
            {
                "id": "opening",
                "end": 0.18,
                "hero": "headphones",
                "intent": "三秒识别产品轮廓与金属材质",
                "enter": "present",
                "assets": ["s1-hero"],
            },
            {
                "id": "explode",
                "end": 0.38,
                "hero": "driver-assembly",
                "intent": "拆开结构，建立内部层次",
                "enter": "separate",
                "assets": ["s1-exploded"],
            },
            {
                "id": "inject_tech",
                "end": 0.60,
                "hero": "acoustic-path",
                "intent": "沿结构解释降噪机制",
                "enter": "trace",
                "assets": ["s1-exploded"],
            },
            {
                "id": "reassemble",
                "end": 0.80,
                "hero": "headphones",
                "intent": "让技术细节回归完整产品",
                "enter": "converge",
                "assets": ["s1-hero"],
            },
            {
                "id": "climax",
                "end": 1.0,
                "hero": "product-pair",
                "intent": "以品牌字标与双耳轮廓形成最终记忆点",
                "enter": "rotate-split",
                "assets": ["s1-pair"],
            },
        ],
        "continuity": [
            "保持暖钛与焦铜材质",
            "主光始终来自左上方",
            "产品结构变化沿同一视觉轴展开",
        ],
        "reduced_motion": "static-summary",
    }


def _vera_assets():
    return {
        "pack_spec": {
            "schema_version": 1,
            "id": "vera-dark-studio",
            "ground": "#121316",
            "edge_mode": "solid",
        },
        "assets": [
            {"id": "s1-hero", "kind": "generated", "role": "stage", "caption": "示意", "src": "assets/s1-hero.webp"},
            {"id": "s1-exploded", "kind": "generated", "role": "stage", "caption": "示意", "src": "assets/s1-exploded.webp"},
            {"id": "s1-pair", "kind": "generated", "role": "stage", "caption": "示意", "src": "assets/s1-pair.webp", "layers": ["left-earcup", "right-earcup"]},
        ],
    }


def _ceramic_storyboard():
    return {
        "schema_version": 1,
        "profile": "launch",
        "driver": "static",
        "stage": {
            "root": "main.vessel-story",
            "pin": ".vessel-canvas",
            "ground": "#F6F3ED",
            "polarity": "light",
        },
        "acts": [
            {
                "id": "glaze_intro",
                "end": 0.34,
                "hero": "pour-over-dripper",
                "intent": "展现哑光釉面与手工肌理",
                "enter": "settle",
                "assets": ["ceramic-front"],
            },
            {
                "id": "rim_detail",
                "end": 0.68,
                "hero": "pouring-lip",
                "intent": "聚焦导流唇口弧度与壁厚",
                "enter": "focus",
                "assets": ["ceramic-detail"],
            },
            {
                "id": "table_scene",
                "end": 1.0,
                "hero": "tea-set",
                "intent": "回到明亮茶席建立比例参照",
                "enter": "frame",
                "assets": ["ceramic-table"],
            },
        ],
        "continuity": ["柔和自然窗光", "暖白石材台面"],
    }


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
    import os
    env = os.environ.copy()
    env["PRISM_HOME"] = str(tmp_path / "prism_home")
    return env


# =============================================================================
# Schema & Positive Fixtures
# =============================================================================

def test_v50_schema_valid_and_no_vera_enum():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    act_id_schema = schema["properties"]["acts"]["items"]["properties"]["id"]
    assert "enum" not in act_id_schema
    assert "const" not in act_id_schema
    enter_schema = schema["properties"]["acts"]["items"]["properties"]["enter"]
    assert enter_schema["type"] == "string"
    validator = jsonschema.Draft202012Validator(schema)
    validator.validate(_vera_storyboard())
    validator.validate(_ceramic_storyboard())


def test_v50_vera_fixture_passes_and_writes_lock(tmp_path):
    sb_path = _write_json(tmp_path / "storyboard.json", _vera_storyboard())
    assets_path = _write_json(tmp_path / "assets.json", _vera_assets())
    lock_path = tmp_path / "storyboard.lock.json"

    proc = _run_cli("storyboard", "check", str(sb_path), "--assets", str(assets_path), "--lock", str(lock_path))
    assert proc.returncode == 0, proc.stderr + proc.stdout
    out = json.loads(proc.stdout)
    assert out["all_passed"] is True
    assert out["errors"] == []
    assert out["advisories"] == []
    assert out["act_ids"] == ["opening", "explode", "inject_tech", "reassemble", "climax"]
    assert out["ground"] == "#121316"
    assert out["required_assets"] == ["s1-hero", "s1-exploded", "s1-pair"]
    assert out["lock"]["status"] == "written"

    assert lock_path.is_file()
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    assert lock["schema_version"] == 1
    assert lock["contract_digest"].startswith("sha256:")
    assert lock["act_ids"] == ["opening", "explode", "inject_tech", "reassemble", "climax"]
    assert lock["ground"] == "#121316"
    assert lock["required_assets"] == ["s1-hero", "s1-exploded", "s1-pair"]
    assert "pack_spec" in lock["locked_fields"]
    assert all("intent" not in act for act in lock["locked_fields"]["acts"])


def test_v50_non_vera_light_ceramic_fixture_passes(tmp_path):
    sb_path = _write_json(tmp_path / "ceramic.json", _ceramic_storyboard())
    lock_path = tmp_path / "ceramic.lock.json"
    proc = _run_cli("storyboard", "check", str(sb_path), "--lock", str(lock_path))
    assert proc.returncode == 0, proc.stderr + proc.stdout
    out = json.loads(proc.stdout)
    assert out["all_passed"] is True
    assert out["act_ids"] == ["glaze_intro", "rim_detail", "table_scene"]
    assert out["ground"] == "#F6F3ED"
    assert lock_path.is_file()


# =============================================================================
# 8 Hard Checks (Negative Samples -> exact ID, exit code 2, no lock written)
# =============================================================================

@pytest.mark.parametrize("mutator", [
    lambda d: d.update(schema_version=2),
    lambda d: d.pop("profile"),
    lambda d: d.update(acts=d["acts"][:1]),
    lambda d: d.update(acts=[
        {"id": f"a{i}", "end": round((i + 1) / 13, 4) if i < 12 else 1.0, "hero": "h", "intent": "i", "enter": "e"}
        for i in range(13)
    ]),
    lambda d: d.update(keyframes=[]),
])
def test_v50_hard_check_s_schema(tmp_path, mutator):
    sb = _vera_storyboard()
    mutator(sb)
    sb_path = _write_json(tmp_path / "bad_schema.json", sb)
    lock_path = tmp_path / "should_not_exist.lock.json"

    proc = _run_cli("storyboard", "check", str(sb_path), "--lock", str(lock_path))
    assert proc.returncode == 2
    assert not lock_path.exists()
    out = json.loads(proc.stdout)
    assert out["all_passed"] is False
    assert "S-schema" in {e["id"] for e in out["errors"]}


def test_v50_hard_check_s_schema_invalid_json(tmp_path):
    sb_path = tmp_path / "broken.json"
    sb_path.write_text("{not valid json", encoding="utf-8")
    lock_path = tmp_path / "no.lock.json"
    proc = _run_cli("storyboard", "check", str(sb_path), "--lock", str(lock_path))
    assert proc.returncode == 2
    assert not lock_path.exists()
    out = json.loads(proc.stdout)
    assert out["all_passed"] is False
    assert out["errors"][0]["id"] == "S-schema"


@pytest.mark.parametrize("field,value", [
    ("root", ""),
    ("pin", ">>>"),
    ("pin", "#journey"),
    ("ground", "121316"),
    ("ground", "#12345"),
    ("polarity", "neon"),
])
def test_v50_hard_check_s_stage(tmp_path, field, value):
    sb = _vera_storyboard()
    sb["stage"][field] = value
    sb_path = _write_json(tmp_path / "bad_stage.json", sb)
    lock_path = tmp_path / "no.lock.json"

    proc = _run_cli("storyboard", "check", str(sb_path), "--lock", str(lock_path))
    assert proc.returncode == 2
    assert not lock_path.exists()
    out = json.loads(proc.stdout)
    assert out["all_passed"] is False
    assert "S-stage" in {e["id"] for e in out["errors"]}


@pytest.mark.parametrize("bad_ids", [
    ["", "b", "c"],
    ["dup", "dup", "c"],
])
def test_v50_hard_check_s_act_id(tmp_path, bad_ids):
    sb = _ceramic_storyboard()
    for act, new_id in zip(sb["acts"], bad_ids):
        act["id"] = new_id
    sb_path = _write_json(tmp_path / "bad_id.json", sb)
    lock_path = tmp_path / "no.lock.json"

    proc = _run_cli("storyboard", "check", str(sb_path), "--lock", str(lock_path))
    assert proc.returncode == 2
    assert not lock_path.exists()
    out = json.loads(proc.stdout)
    assert "S-act-id" in {e["id"] for e in out["errors"]}


@pytest.mark.parametrize("ends", [
    ["0.5", 1.0],
    [0.0, 1.0],
    [0.6, 0.5, 1.0],
    [0.5, 0.5, 1.0],
    [0.4, 1.2],
    [0.4, 0.99],
])
def test_v50_hard_check_s_range(tmp_path, ends):
    sb = _ceramic_storyboard()
    sb["acts"] = [
        {"id": f"act_{i}", "end": end, "hero": "h", "intent": "i", "enter": f"e{i}"}
        for i, end in enumerate(ends)
    ]
    sb_path = _write_json(tmp_path / "bad_range.json", sb)
    lock_path = tmp_path / "no.lock.json"

    proc = _run_cli("storyboard", "check", str(sb_path), "--lock", str(lock_path))
    assert proc.returncode == 2
    assert not lock_path.exists()
    out = json.loads(proc.stdout)
    assert "S-range" in {e["id"] for e in out["errors"]}


@pytest.mark.parametrize("field,value", [
    ("hero", ""),
    ("intent", "   "),
    ("enter", {"scale": 0.84, "ease": "power3.inOut"}),
    ("enter", ""),
])
def test_v50_hard_check_s_hero(tmp_path, field, value):
    sb = _ceramic_storyboard()
    sb["acts"][0][field] = value
    sb_path = _write_json(tmp_path / "bad_hero.json", sb)
    lock_path = tmp_path / "no.lock.json"

    proc = _run_cli("storyboard", "check", str(sb_path), "--lock", str(lock_path))
    assert proc.returncode == 2
    assert not lock_path.exists()
    out = json.loads(proc.stdout)
    assert "S-hero" in {e["id"] for e in out["errors"]}


def test_v50_hard_check_s_asset_ref(tmp_path):
    sb = _vera_storyboard()
    sb["acts"][1]["assets"] = ["s1-missing"]
    sb_path = _write_json(tmp_path / "bad_ref.json", sb)
    assets_path = _write_json(tmp_path / "assets.json", _vera_assets())
    lock_path = tmp_path / "no.lock.json"

    proc = _run_cli("storyboard", "check", str(sb_path), "--assets", str(assets_path), "--lock", str(lock_path))
    assert proc.returncode == 2
    assert not lock_path.exists()
    out = json.loads(proc.stdout)
    assert "S-asset-ref" in {e["id"] for e in out["errors"]}


def test_v50_hard_check_s_ground_conflict_and_opt_out(tmp_path):
    sb = _vera_storyboard()
    sb["stage"].pop("forbidden_polarity_flips")  # defaults to True
    assets = _vera_assets()
    assets["pack_spec"]["ground"] = "#F6F3ED"
    sb_path = _write_json(tmp_path / "ground_conflict.json", sb)
    assets_path = _write_json(tmp_path / "assets.json", assets)
    lock_path = tmp_path / "no.lock.json"

    proc = _run_cli("storyboard", "check", str(sb_path), "--assets", str(assets_path), "--lock", str(lock_path))
    assert proc.returncode == 2
    assert not lock_path.exists()
    assert "S-ground-conflict" in {e["id"] for e in json.loads(proc.stdout)["errors"]}

    sb["stage"]["forbidden_polarity_flips"] = False
    _write_json(sb_path, sb)
    ok_proc = _run_cli("storyboard", "check", str(sb_path), "--assets", str(assets_path))
    assert ok_proc.returncode == 0
    assert json.loads(ok_proc.stdout)["all_passed"] is True


@pytest.mark.parametrize("rm_value", [None, "   "])
def test_v50_hard_check_s_motion_fallback(tmp_path, rm_value):
    sb = _vera_storyboard()
    if rm_value is None:
        sb.pop("reduced_motion")
    else:
        sb["reduced_motion"] = rm_value
    sb_path = _write_json(tmp_path / "bad_motion.json", sb)
    lock_path = tmp_path / "no.lock.json"

    proc = _run_cli("storyboard", "check", str(sb_path), "--lock", str(lock_path))
    assert proc.returncode == 2
    assert not lock_path.exists()
    assert "S-motion-fallback" in {e["id"] for e in json.loads(proc.stdout)["errors"]}


# =============================================================================
# 5 Soft Advisories (exit code 0, recorded in advisories)
# =============================================================================

def test_v50_soft_advisory_short_act(tmp_path):
    sb = _ceramic_storyboard()
    sb["acts"][0]["end"] = 0.05
    sb_path = _write_json(tmp_path / "short_act.json", sb)
    proc = _run_cli("storyboard", "check", str(sb_path))
    assert proc.returncode == 0
    out = json.loads(proc.stdout)
    assert out["all_passed"] is True
    assert "S-short-act" in {a["id"] for a in out["advisories"]}


def test_v50_soft_advisory_repeat_enter(tmp_path):
    sb = _ceramic_storyboard()
    for i, act in enumerate(sb["acts"]):
        act["enter"] = "fade"
        act["hero"] = f"hero-{i}"
    sb_path = _write_json(tmp_path / "repeat_enter.json", sb)
    proc = _run_cli("storyboard", "check", str(sb_path))
    assert proc.returncode == 0
    out = json.loads(proc.stdout)
    assert out["all_passed"] is True
    adv_ids = {a["id"] for a in out["advisories"]}
    assert "S-repeat-enter" in adv_ids
    assert "S-repeat-hero" not in adv_ids


def test_v50_soft_advisory_repeat_hero(tmp_path):
    sb = _ceramic_storyboard()
    for act in sb["acts"]:
        act["hero"] = "same-vessel"
        act["assets"] = ["ceramic-front"]
        act["enter"] = "hold"
    sb_path = _write_json(tmp_path / "repeat_hero.json", sb)
    proc = _run_cli("storyboard", "check", str(sb_path))
    assert proc.returncode == 0
    out = json.loads(proc.stdout)
    assert out["all_passed"] is True
    adv_ids = {a["id"] for a in out["advisories"]}
    assert "S-repeat-hero" in adv_ids
    assert "S-repeat-enter" in adv_ids


def test_v50_soft_advisory_act_count(tmp_path):
    sb = _ceramic_storyboard()
    sb["acts"] = [
        {"id": f"s{i}", "end": round((i + 1) / 8, 6) if i < 7 else 1.0, "hero": f"h{i}", "intent": f"i{i}", "enter": f"e{i}"}
        for i in range(8)
    ]
    sb_path = _write_json(tmp_path / "eight_acts.json", sb)
    proc = _run_cli("storyboard", "check", str(sb_path))
    assert proc.returncode == 0
    out = json.loads(proc.stdout)
    assert out["all_passed"] is True
    assert "S-act-count" in {a["id"] for a in out["advisories"]}


def test_v50_soft_advisory_no_continuity(tmp_path):
    sb = _ceramic_storyboard()
    sb.pop("continuity")
    sb_path = _write_json(tmp_path / "no_cont.json", sb)
    proc = _run_cli("storyboard", "check", str(sb_path))
    assert proc.returncode == 0
    out = json.loads(proc.stdout)
    assert out["all_passed"] is True
    assert "S-no-continuity" in {a["id"] for a in out["advisories"]}


# =============================================================================
# Workflow Lock Drift & Non-Locked Fields
# =============================================================================

def test_v50_verify_lock_detects_contract_drift_and_ignores_intent_and_src(tmp_path):
    from skill.scripts.prism_lib import storyboard as sb_mod

    sb = _vera_storyboard()
    assets = _vera_assets()
    sb_path = _write_json(tmp_path / "storyboard.json", sb)
    assets_path = _write_json(tmp_path / "assets.json", assets)
    lock_path = tmp_path / "storyboard.lock.json"

    res = sb_mod.check_storyboard(sb_path, assets_path=assets_path, lock_path=lock_path)
    assert res["all_passed"] is True
    lock_data = json.loads(lock_path.read_text(encoding="utf-8"))

    # Changing intent wording or asset src path must stay locked.
    reworded_sb = copy.deepcopy(sb)
    reworded_sb["acts"][0]["intent"] = "更凝练的新文案措辞，不改变叙事契约"
    moved_assets = copy.deepcopy(assets)
    moved_assets["assets"][0]["src"] = "cdn/renamed/hero-v2.webp"
    assert sb_mod.verify_lock(reworded_sb, lock_data, assets_data=moved_assets) == {
        "status": "locked",
        "contract_digest": lock_data["contract_digest"],
    }

    # Changing stage.ground and acts[2].hero must report exact changed fields.
    drifted_sb = copy.deepcopy(sb)
    drifted_sb["stage"]["ground"] = "#1A1C22"
    drifted_sb["acts"][2]["hero"] = "battery-pack"
    drift = sb_mod.verify_lock(drifted_sb, lock_data, assets_data=assets)
    assert drift == {
        "status": "contract_changed",
        "changed": ["stage.ground", "acts[2].hero"],
        "action": "review_and_relock",
    }

    # Changing pack_spec anchor must also report drift.
    drifted_assets = copy.deepcopy(assets)
    drifted_assets["pack_spec"]["ground"] = "#202226"
    pack_drift = sb_mod.verify_lock(sb, lock_data, assets_data=drifted_assets)
    assert pack_drift["status"] == "contract_changed"
    assert "pack_spec.ground" in pack_drift["changed"]


# =============================================================================
# Track C Budgets, Non-Triggering, Diagnose Integration & Lazy Loading
# =============================================================================

def test_v50_skill_and_launch_doc_budgets():
    skill_bytes = SKILL_MD.read_bytes()
    assert len(skill_bytes) <= 12_198
    assert len(skill_bytes) <= 12_288
    assert b"| **C Launch** |" in skill_bytes
    assert b"references/launch.md" in skill_bytes

    assert LAUNCH_REF.is_file()
    launch_bytes = LAUNCH_REF.read_bytes()
    assert len(launch_bytes) <= 6_144
    launch_text = launch_bytes.decode("utf-8")
    for heading in ("## 0.", "## 1.", "## 2.", "## 3.", "## 4.", "## 5.", "## 6.", "## 7."):
        assert heading in launch_text, heading
    for neg in ("task=persuade", "深色底", "Hero 图", "产品页", "sticky", "animation", "长页", "tone=precise", "发布会 PPT"):
        assert neg in launch_text, neg


@pytest.mark.parametrize("args", [
    ("lookup", "--surface", "html", "--axes", "task=decide,medium=live"),
    ("lookup", "--surface", "ppt", "--axes", "task=decide,medium=projector"),
    ("lookup", "--surface", "html", "--axes", "task=explore,medium=live", "--intent", "optical instrument"),
    ("lookup", "--surface", "html", "--axes", "task=persuade,medium=live"),
])
def test_v50_lookup_does_not_trigger_track_c_or_bloat(tmp_path, args):
    proc = _run_cli(*args, env=_private_env(tmp_path))
    assert proc.returncode == 0, proc.stderr
    assert len(proc.stdout.encode("utf-8")) <= 2048
    assert "references/launch.md" not in proc.stdout
    assert "storyboard" not in proc.stdout.lower()


def test_v50_palette_and_lookup_do_not_import_storyboard_module(tmp_path):
    probe = (
        "import importlib.util, json, os, sys; "
        f"os.environ['PRISM_HOME'] = {str(tmp_path / 'st')!r}; "
        f"spec = importlib.util.spec_from_file_location('prism_cli_probe', {str(SCRIPT)!r}); "
        "mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); "
        "mod.main(['lookup', '--surface', 'html', '--axes', 'task=decide,medium=static']); "
        "mod.main(['palette', '--axes', 'task=decide,medium=static']); "
        "loaded = sorted(k for k in sys.modules if 'storyboard' in k); "
        "print('__LOADED__=' + json.dumps(loaded))"
    )
    proc = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, timeout=40)
    assert proc.returncode == 0, proc.stderr
    marker = next(line for line in proc.stdout.splitlines() if line.startswith("__LOADED__="))
    assert json.loads(marker.split("=", 1)[1]) == []


def test_v50_lock_output_aliasing_protection(tmp_path):
    sb_path = _write_json(tmp_path / "storyboard.json", _ceramic_storyboard())
    assets_path = _write_json(tmp_path / "assets.json", {"assets": []})
    for flag, target in (("--lock", sb_path), ("--lock", assets_path)):
        proc = _run_cli("storyboard", "check", str(sb_path), "--assets", str(assets_path), flag, str(target))
        assert proc.returncode == 2
        assert "refusing to overwrite" in proc.stderr


def test_v50_brief_experience_validation_and_priority(tmp_path):
    from skill.scripts import prism

    brief_dir = tmp_path / "proj"
    brief_dir.mkdir()
    base = {
        "reader": {"action": "评估方案", "success": "看懂核心差异", "decision_basis": "实测数据"},
        "axes": {"audience": "exec", "task": "persuade", "medium": "live"},
        "experience": {"profile": "launch", "storyboard": "story/sb.json"},
    }
    valid_path = _write_json(brief_dir / "brief.json", base)
    loaded = prism.read_brief(valid_path)
    assert loaded["experience"] == {"profile": "launch", "storyboard": "story/sb.json"}
    assert prism._resolve_storyboard_path(None, loaded, brief_dir=brief_dir) == brief_dir / "story/sb.json"
    cli_override = tmp_path / "override.json"
    assert prism._resolve_storyboard_path(cli_override, loaded, brief_dir=brief_dir) == cli_override

    for bad_exp in ("launch", {"profile": "", "storyboard": "a.json"}, {"profile": "launch", "storyboard": "  "}):
        bad = copy.deepcopy(base)
        bad["experience"] = bad_exp
        bad_path = _write_json(tmp_path / "bad_brief.json", bad)
        with pytest.raises(ValueError):
            prism.read_brief(bad_path)


def test_v50_diagnose_without_storyboard_has_no_story_key(tmp_path):
    page = tmp_path / "simple.html"
    page.write_text(
        "<!doctype html><html><head><meta charset='utf-8'></head>"
        "<body style='margin:0;padding:32px;background:#FFFFFF;color:#111827'>"
        "<h1>Report</h1><p>Plain analytical document.</p></body></html>",
        encoding="utf-8",
    )
    proc = _run_cli("diagnose", str(page), "--medium", "static", "--viewports", "1440x900", env=_private_env(tmp_path))
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert "story" not in out


def test_v50_diagnose_with_valid_locked_and_drifted_storyboard(tmp_path):
    page = tmp_path / "stage.html"
    page.write_text(
        "<!doctype html><html><head><meta charset='utf-8'></head>"
        "<body style='margin:0;padding:32px;background:#F6F3ED;color:#14181F'>"
        "<main class='vessel-story'><div class='vessel-canvas'><h1>Vessel</h1></div></main></body></html>",
        encoding="utf-8",
    )
    sb = _ceramic_storyboard()
    sb_path = _write_json(tmp_path / "ceramic.json", sb)
    lock_path = tmp_path / "ceramic.lock.json"
    check = _run_cli("storyboard", "check", str(sb_path), "--lock", str(lock_path))
    assert check.returncode == 0

    brief_path = _write_json(tmp_path / "brief.json", {
        "reader": {"action": "体验产品", "success": "记住器型", "decision_basis": "器物细节"},
        "axes": {"audience": "public", "task": "persuade", "medium": "static"},
        "experience": {"profile": "launch", "storyboard": str(sb_path.name)},
    })
    ok_proc = _run_cli(
        "diagnose", str(page),
        "--brief", str(brief_path),
        "--story-lock", str(lock_path),
        "--viewports", "1440x900",
        env=_private_env(tmp_path),
    )
    assert ok_proc.returncode == 0, ok_proc.stderr
    ok_out = json.loads(ok_proc.stdout)
    assert ok_out["story"] == {
        "profile": "launch",
        "contract_status": "locked",
        "driver": "static",
        "act_ids": ["glaze_intro", "rim_detail", "table_scene"],
        "advisories": [],
    }

    # Mutate storyboard after locking -> exit 2 with contract_changed and exact diff.
    drifted = copy.deepcopy(sb)
    drifted["stage"]["ground"] = "#EFEBE2"
    drifted["acts"][2]["hero"] = "teapot-set"
    _write_json(sb_path, drifted)
    drift_proc = _run_cli(
        "diagnose", str(page),
        "--brief", str(brief_path),
        "--story-lock", str(lock_path),
        "--viewports", "1440x900",
        env=_private_env(tmp_path),
    )
    assert drift_proc.returncode == 2
    drift_out = json.loads(drift_proc.stdout)
    assert drift_out["all_passed"] is False
    assert drift_out["story"]["contract_status"] == "contract_changed"
    assert drift_out["story"]["changed"] == ["stage.ground", "acts[2].hero"]
    assert drift_out["story"]["action"] == "review_and_relock"


def test_v50_diagnose_with_invalid_storyboard_exits_2(tmp_path):
    page = tmp_path / "missing_page_not_opened.html"
    sb = _vera_storyboard()
    sb.pop("reduced_motion")
    sb_path = _write_json(tmp_path / "invalid_sb.json", sb)
    proc = _run_cli(
        "diagnose", str(page),
        "--storyboard", str(sb_path),
        "--medium", "static",
        env=_private_env(tmp_path),
    )
    assert proc.returncode == 2
    out = json.loads(proc.stdout)
    assert out["all_passed"] is False
    assert out["story"]["contract_status"] == "invalid"
    assert "S-motion-fallback" in {e["id"] for e in out["story"]["errors"]}
