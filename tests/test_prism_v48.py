"""Prism v4.8 equity preset and Forge handoffs."""

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skill/scripts/prism.py"
BRANDS = ROOT / "skill/brands"
BRAND_ID = "institutional-equity"
spec = importlib.util.spec_from_file_location("prism_v48_engine", SCRIPT)
prism = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prism)


def test_institutional_equity_loads_via_ppt_lookup(tmp_path, monkeypatch):
    monkeypatch.setenv("PRISM_HOME", str(tmp_path / "state"))
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "lookup", "--surface", "ppt", "--brand", BRAND_ID],
        capture_output=True, timeout=40,
    )
    assert result.returncode == 0, result.stderr.decode()
    assert len(result.stdout) < 2048
    brand = yaml.safe_load((BRANDS / f"{BRAND_ID}.yaml").read_text(encoding="utf-8"))
    assert json.loads(result.stdout)["brand_rules"] == {
        "id": BRAND_ID, "mode": "light", **brand["modes"]["light"],
    }


def test_institutional_equity_schema_and_contrast():
    brand = yaml.safe_load((BRANDS / f"{BRAND_ID}.yaml").read_text(encoding="utf-8"))
    editorial = yaml.safe_load((BRANDS / "editorial-research.yaml").read_text(encoding="utf-8"))
    assert brand.keys() == editorial.keys()
    assert brand["id"] == BRAND_ID
    assert brand["name"] == "Institutional Equity Research"
    assert brand["modes"].keys() == editorial["modes"].keys()
    assert brand["typography"].keys() == editorial["typography"].keys()
    mode = brand["modes"]["light"]
    editorial_mode = editorial["modes"]["light"]
    assert mode.keys() == editorial_mode.keys()
    assert mode["accent_budget"].keys() == editorial_mode["accent_budget"].keys()
    assert 0 < mode["accent_budget"]["max_area_ratio"] <= 1
    assert mode["accent_budget"]["rule"].strip()
    assert isinstance(mode["hard_prohibitions"], list) and mode["hard_prohibitions"]
    palette = mode["palette"]
    assert palette == {
        "ground": "#FAF9F6", "surface": "#F2EFE9", "ink": "#14181F",
        "ink_muted": "#5A6270", "hairline": "#DFDACE", "accent": "#1B2A3C",
        "accent_secondary": "#AE431E", "accent_tint": "#FAEBE5",
        "positive": "#15803D", "negative": "#9B2C2C",
    }
    for background in ("ground", "surface", "accent_tint"):
        for foreground in ("ink", "ink_muted", "accent", "accent_secondary", "negative"):
            ratio = prism.contrast_ratio(palette[foreground], palette[background])
            assert ratio >= 4.5, (foreground, background, ratio)
    assert prism.contrast_ratio(palette["positive"], palette["ground"]) >= 4.5

    table, gantt, football_field, sensitivity = (item.lower() for item in brand["signature_elements"])
    assert all(term in table for term in ("three-line", "financial tables", "zero vertical rules"))
    assert all(term in gantt for term in ("multi-swimlane", "quarterly gantt", "milestone capsules"))
    assert all(term in football_field for term in (
        "football field", "valuation range bars", "full-height vertical dashed anchor-price line",
    ))
    assert "left-accent" in sensitivity and "sensitivity kpi cards" in sensitivity


def test_skill_version_budget_and_forge_hooks():
    skill = (ROOT / "skill/SKILL.md").read_bytes()
    assert len(skill) <= 12_288
    content = skill.decode("utf-8")
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    version = re.search(r'^version = "(\d+)\.(\d+)\.\d+"$', project, re.MULTILINE)
    assert version and tuple(map(int, version.groups())) >= (4, 8)
    major, minor = version.groups()
    assert f"# Prism（棱镜）v{major}.{minor} " in content
    assert f"`{BRAND_ID}`" in content

    upstream = content.split("## Node 1", 1)[1].split("## Node 3", 1)[0]
    for term in ("Forge", "0→1", "buy-side", "`Operate`", "脚本", "长期", "近端",
                 "`brief.json`", "`facts`", "`unknowns`", "Kill-Switches"):
        assert term in upstream, term

    downstream = content.split("## Node 4", 1)[1].split("## Node 5", 1)[0]
    for term in ("Forge 3-Proof UI Audit Gate", "`Operate` HTML", "`diagnose` 后", "Contract", "Runtime",
                 "Single Deterministic Correction", "Cap-3", "overlay tab-order", "filter/close",
                 "focus return", "`aria-live`", "复验"):
        assert term in downstream, term
