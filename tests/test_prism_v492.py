"""Prism v4.9.2 regressions: W1 vivid/graphic palette tiers, W2 SVG text collisions + post-interaction recheck,
W3 segmented-control retry, W4 coverage near-misses, and W5 above/below-fold step ordering."""
import ast
import importlib.util
import math
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skill/scripts/prism.py"
spec = importlib.util.spec_from_file_location("prism_v492_engine", SCRIPT)
prism = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prism)
color = prism.companion("prism_color")


@pytest.fixture(autouse=True)
def private_state(tmp_path, monkeypatch):
    monkeypatch.setenv("PRISM_HOME", str(tmp_path / "state"))


def ids(report):
    return {f["id"] for f in report["findings"]}


# =============================================================================
# W1: vivid / vivid_ink / graphic roles, warnings, css_vars and swatch HTML
# =============================================================================

def test_w1_gold_anchor_vivid_graphic_and_warnings(tmp_path):
    anchor = "#E8B020"
    result = color.generate("品牌视觉指南", {"medium": "live"}, anchor=anchor)
    assert result.get("palette_warnings"), result

    scheme_a = result["schemes"][0]
    c1 = scheme_a["hues"][0]
    assert math.dist(color.hex_oklab(c1["vivid"]), color.hex_oklab(anchor)) <= 0.03, c1
    expected_msg = (
        f"c1 正文色 {c1['hex']} 与大面积色 {c1['vivid']} 观感差异大："
        f"色块、柱子、底图用 --p-c1-vivid（配 --p-c1-vivid-ink 文字），只有正文与小字用 --p-c1。"
    )
    assert expected_msg in result["palette_warnings"], result["palette_warnings"]

    for scheme in result["schemes"]:
        for hue in scheme["hues"]:
            role = hue["role"]
            assert color.contrast(hue["vivid_ink"], hue["vivid"]) >= 4.5, (scheme["id"], hue)
            assert color.contrast(hue["graphic"], scheme["ground"]) >= 3.0, (scheme["id"], hue)
            assert color.contrast(hue["graphic"], scheme["surface"]) >= 3.0, (scheme["id"], hue)
            assert scheme["css_vars"][f"--p-{role}-vivid"] == hue["vivid"]
            assert scheme["css_vars"][f"--p-{role}-vivid-ink"] == hue["vivid_ink"]
            assert scheme["css_vars"][f"--p-{role}-graphic"] == hue["graphic"]

    swatch = color.swatch_html(result, "品牌视觉指南")
    assert "var(--p-c1-vivid)" in swatch and "var(--p-c1-graphic)" in swatch

    src = tmp_path / "src.html"
    src.write_text(
        """<!doctype html><html><head><style>
        body{background:#FFFFFF;color:#111827}.a{background:#E8B020}.b{background:#0E7490}
        </style></head><body><h1 class="a">Gold</h1><p class="b">Teal</p></body></html>""",
        encoding="utf-8",
    )
    remaster = color.generate_remaster(src)
    for scheme in remaster["schemes"]:
        for hue in scheme["hues"]:
            role = hue["role"]
            assert color.contrast(hue["vivid_ink"], hue["vivid"]) >= 4.5, (scheme["id"], hue)
            assert color.contrast(hue["graphic"], scheme["ground"]) >= 3.0, (scheme["id"], hue)
            assert scheme["css_vars"][f"--p-{role}-vivid"] == hue["vivid"]
            assert scheme["css_vars"][f"--p-{role}-vivid-ink"] == hue["vivid_ink"]
            assert scheme["css_vars"][f"--p-{role}-graphic"] == hue["graphic"]


# =============================================================================
# W2: SVG text-to-text collisions + post-interaction recheck
# =============================================================================

def test_w2_svg_text_overlap_static_and_clean(tmp_path):
    overlap = tmp_path / "svg_text_overlap.html"
    overlap.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:32px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        </style></head><body><h1>Orbit Labels</h1>
        <svg width="420" height="160" viewBox="0 0 420 160">
          <text x="40" y="64" font-size="20" fill="#111827">地球</text>
          <text x="40" y="64" font-size="20" fill="#111827">土星</text>
        </svg></body></html>""",
        encoding="utf-8",
    )
    rep_bad = prism.diagnose(overlap, {"medium": "static"}, viewports=[(1440, 900)])
    geom_bad = rep_bad["boundary_checks"]["geometry_integrity"]
    assert not geom_bad["passed"] and "B-geometry" in ids(rep_bad), geom_bad
    assert any({"地球", "土星"} <= set(p[:2]) for p in geom_bad["overlaps"]), geom_bad["overlaps"]

    clean = tmp_path / "svg_text_clean.html"
    clean.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:32px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        </style></head><body><h1>Orbit Labels</h1>
        <svg width="420" height="180" viewBox="0 0 420 180">
          <text x="40" y="48" font-size="20" fill="#111827">地球</text>
          <text x="40" y="96" font-size="20" fill="#111827">土星</text>
          <text x="40" y="144" font-size="20" fill="#111827"><tspan>火星轨道</tspan></text>
        </svg></body></html>""",
        encoding="utf-8",
    )
    rep_clean = prism.diagnose(clean, {"medium": "static"}, viewports=[(1440, 900)])
    geom_clean = rep_clean["boundary_checks"]["geometry_integrity"]
    assert geom_clean["passed"] and geom_clean["overlaps"] == [], geom_clean


def test_w2_svg_text_overlap_post_interaction(tmp_path):
    live = tmp_path / "svg_post_overlap.html"
    live.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:32px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        button{font-size:16px;padding:8px 16px;color:#111827;background:#E5E7EB;border:1px solid #9CA3AF}
        </style></head><body><h1>Orbit Switch</h1>
        <button role="tab" id="switch" type="button">切换标签</button>
        <svg width="420" height="160" viewBox="0 0 420 160">
          <text id="earth" x="40" y="64" font-size="20" fill="#111827">地球</text>
          <text id="saturn" x="240" y="64" font-size="20" fill="#111827">土星</text>
        </svg>
        <script>
          document.getElementById('switch').addEventListener('click', () => {
            document.getElementById('saturn').setAttribute('x', '40');
          });
        </script></body></html>""",
        encoding="utf-8",
    )
    rep = prism.diagnose(live, {"medium": "live"}, viewports=[(1440, 900)])
    geom = rep["boundary_checks"]["geometry_integrity"]
    assert not geom["passed"] and "B-geometry" in ids(rep), geom
    assert any(
        len(p) >= 3 and {"地球", "土星"} <= set(p[:2]) and p[2].startswith("after:")
        for p in geom["overlaps"]
    ), geom["overlaps"]


# =============================================================================
# W3: segmented control with custom `on` active class + dead-group guard
# =============================================================================

def test_w3_segmented_control_custom_on_class_and_truly_dead_group(tmp_path):
    alive = tmp_path / "seg_alive.html"
    alive.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:32px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        .seg{display:flex;gap:8px;margin-bottom:16px}
        .seg button{font-size:16px;padding:8px 16px;color:#111827;background:#F3F4F6;border:1px solid #9CA3AF}
        .seg button.on{background:#111827;color:#FFFFFF}
        </style></head><body><h1>Mode Switch</h1>
        <div class="seg">
          <button type="button" class="on" data-v="甲">甲</button>
          <button type="button" data-v="乙">乙</button>
          <button type="button" data-v="丙">丙</button>
        </div>
        <svg width="240" height="80" viewBox="0 0 240 80">
          <text id="lbl" x="20" y="48" font-size="22" fill="#111827">甲</text>
        </svg>
        <script>
          const btns = [...document.querySelectorAll('.seg button')];
          const lbl = document.getElementById('lbl');
          for (const b of btns) {
            b.addEventListener('click', () => {
              btns.forEach(x => x.classList.remove('on'));
              b.classList.add('on');
              lbl.textContent = b.dataset.v;
            });
          }
        </script></body></html>""",
        encoding="utf-8",
    )
    rep_alive = prism.diagnose(alive, {"medium": "live"}, viewports=[(1440, 900)])
    live_ok = rep_alive["boundary_checks"]["editability_or_liveness"]
    assert live_ok["passed"] and live_ok["dead_controls"] == 0, live_ok

    dead = tmp_path / "seg_dead.html"
    dead.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:32px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        .seg{display:flex;gap:8px}
        .seg button{font-size:16px;padding:8px 16px;color:#111827;background:#F3F4F6;border:1px solid #9CA3AF}
        </style></head><body><h1>Broken Controls</h1>
        <div class="seg">
          <button type="button">甲</button>
          <button type="button">乙</button>
        </div></body></html>""",
        encoding="utf-8",
    )
    rep_dead = prism.diagnose(dead, {"medium": "live"}, viewports=[(1440, 900)])
    live_dead = rep_dead["boundary_checks"]["editability_or_liveness"]
    assert not live_dead["passed"] and live_dead["dead_controls"] == 2 and live_dead["dead_groups"], live_dead


# =============================================================================
# W4: coverage near_misses and B-facts diagnostic message
# =============================================================================

def test_w4_coverage_near_misses_and_boundary_finding():
    res = prism.coverage("冷面温度 < −233 °C（约 40 K）", [{"id": "t", "value": "−233 °C"}])
    assert res["passed"] is False and res["missing"] == ["t"]
    assert "t" in res["near_misses"], res
    assert any("< −233" in s for s in res["near_misses"]["t"]), res["near_misses"]

    findings = prism.boundary_findings({"fact_coverage": res}, {"medium": "static"})
    assert findings and findings[0]["id"] == "B-facts"
    assert "近似命中：t「" in findings[0]["measured"] and "检查限定符" in findings[0]["measured"], findings[0]

    ok = prism.coverage("冷面温度 < −233 °C（约 40 K）", [{"id": "t", "value": "<−233 °C"}])
    assert ok["passed"] is True and "near_misses" not in ok, ok

    miss = prism.coverage("冷面温度 100 °C", [{"id": "t", "value": "−233 °C"}])
    assert miss["passed"] is False and "near_misses" not in miss, miss


# =============================================================================
# W5: step order across the fold (D-step-order)
# =============================================================================

def test_w5_step_order_above_and_below_fold(tmp_path):
    out_of_order = tmp_path / "steps_bad.html"
    out_of_order.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:100px 40px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        .grid{display:grid;grid-template-columns:1fr 1fr;gap:32px}
        .tall{height:900px}
        </style></head><body><div class="grid">
          <div>
            <div class="tall"><h2>第一步：准备数据</h2></div>
            <div><h2>第二步：核对口径</h2></div>
          </div>
          <div>
            <h2>第三步：生成结论</h2>
          </div>
        </div></body></html>""",
        encoding="utf-8",
    )
    rep_bad = prism.diagnose(out_of_order, {"medium": "static"}, viewports=[(1512, 982)])
    hits = [f for f in rep_bad["findings"] if f["id"] == "D-step-order"]
    assert hits, rep_bad["findings"]
    assert hits[0]["tier"] == "diagnostic" and hits[0]["severity"] == "major" and hits[0]["waivable"] is True
    assert "第2步在首屏外，第3步已在首屏内（视口 1512x982）" in hits[0]["measured"], hits[0]


# =============================================================================
# R4-R5: round-3 fixes
# =============================================================================

def test_r4_tablist_proven_live_peer_not_misflagged(tmp_path):
    page = tmp_path / "tablist_peer.html"
    page.write_text(
        """<!doctype html><html><head><meta charset="utf-8"></head><body>
        <div role="tablist"><button role="tab">Active</button>
          <button role="tab" onclick="document.querySelector('output').textContent='Updated'">Other</button></div>
        <output>Ready</output></body></html>""",
        encoding="utf-8",
    )
    live = prism.verify(page, medium="live")["boundary_checks"]["editability_or_liveness"]
    assert not live["passed"]
    assert live["dead_controls"] == 1, live
    assert live["dead_groups"] == ["group-0:DIV:"], live


def test_r5_step_order_top_nav_plus_below_fold_sections(tmp_path):
    nav_and_sections = tmp_path / "steps_nav.html"
    nav_and_sections.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:24px 40px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        nav{display:flex;gap:24px;margin-bottom:24px}
        .spacer{height:1100px}
        section{margin-bottom:48px}
        </style></head><body>
          <nav><span>第一步</span><span>第二步</span><span>第三步</span></nav>
          <div class="spacer"></div>
          <section><h2>第一步：准备数据</h2></section>
          <section><h2>第二步：核对口径</h2></section>
          <section><h2>第三步：生成结论</h2></section>
        </body></html>""",
        encoding="utf-8",
    )
    rep_ok = prism.diagnose(nav_and_sections, {"medium": "static"}, viewports=[(1512, 982)])
    assert "D-step-order" not in ids(rep_ok), rep_ok["findings"]

    out_of_order = tmp_path / "steps_bad_r5.html"
    out_of_order.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:100px 40px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        .grid{display:grid;grid-template-columns:1fr 1fr;gap:32px}
        .tall{height:900px}
        </style></head><body><div class="grid">
          <div>
            <div class="tall"><h2>第一步：准备数据</h2></div>
            <div><h2>第二步：核对口径</h2></div>
          </div>
          <div>
            <h2>第三步：生成结论</h2>
          </div>
        </div></body></html>""",
        encoding="utf-8",
    )
    rep_bad = prism.diagnose(out_of_order, {"medium": "static"}, viewports=[(1512, 982)])
    hits = [f for f in rep_bad["findings"] if f["id"] == "D-step-order"]
    assert hits, rep_bad["findings"]
    assert "第2步在首屏外，第3步已在首屏内（视口 1512x982）" in hits[0]["measured"], hits[0]

    waived = prism.diagnose(
        out_of_order,
        {"medium": "static"},
        waive=["D-step-order:fixed demo layout order"],
        viewports=[(1512, 982)],
    )
    assert "D-step-order" not in ids(waived)

    sequential = tmp_path / "steps_seq.html"
    sequential.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:40px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        .step{height:550px}
        </style></head><body>
          <div class="step"><h2>第一步：准备</h2></div>
          <div class="step"><h2>第二步：执行</h2></div>
          <div class="step"><h2>第三步：复核</h2></div>
        </body></html>""",
        encoding="utf-8",
    )
    rep_seq = prism.diagnose(sequential, {"medium": "static"}, viewports=[(1512, 982)])
    assert "D-step-order" not in ids(rep_seq), rep_seq["findings"]

    horizontal = tmp_path / "steps_horizontal.html"
    horizontal.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:40px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        .row{display:flex;gap:32px}
        </style></head><body><div class="row">
          <h2>第三步：复核</h2>
          <h2>第一步：准备</h2>
          <h2>第二步：执行</h2>
        </div></body></html>""",
        encoding="utf-8",
    )
    rep_horiz = prism.diagnose(horizontal, {"medium": "static"}, viewports=[(1512, 982)])
    assert "D-step-order" not in ids(rep_horiz), rep_horiz["findings"]


# =============================================================================
# R1-R3: round-2 fixes
# =============================================================================

def test_r1_palette_warning_only_for_darkened_high_lightness_hues():
    gold = color.generate("品牌视觉指南", {"medium": "live"}, anchor="#E8B020")
    assert any(w.startswith("c1 ") for w in gold.get("palette_warnings", [])), gold

    blue = color.generate("", anchor="#1D4ED8")
    assert not any(w.startswith("c1 ") for w in blue.get("palette_warnings", [])), blue.get("palette_warnings")


def test_r2_anchor_lc_only_applies_within_3deg_of_anchor_hue():
    anchor = "#DC2626"
    anchor_L, _, anchor_h = color.hex_oklch(anchor)
    result = color.generate("", {"medium": "live"}, anchor=anchor)
    near, far = [], []
    for scheme in result["schemes"]:
        c1 = scheme["hues"][0]
        vivid_L = color.hex_oklch(c1["vivid"])[0]
        gap = color.hue_gap(c1["oklch"][2], anchor_h)
        if gap > 3:
            far.append(scheme["id"])
            default_L = 0.78 if scheme["polarity"] == "light" else 0.72
            assert abs(vivid_L - default_L) <= 0.05, (scheme["id"], c1, vivid_L, default_L)
            assert abs(vivid_L - anchor_L) > 0.05, (scheme["id"], c1, vivid_L, anchor_L)
        else:
            near.append(scheme["id"])
            assert (
                c1["vivid"] == anchor
                or math.dist(color.hex_oklab(c1["vivid"]), color.hex_oklab(anchor)) <= 0.03
            ), (scheme["id"], c1)
    assert near and far, (near, far)


def test_r3_step_order_ignores_scroll_position(tmp_path):
    scrolled = tmp_path / "steps_bad_scrolled.html"
    scrolled.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:100px 40px;min-height:2000px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        .grid{display:grid;grid-template-columns:1fr 1fr;gap:32px}
        .tall{height:900px}
        </style></head><body><div class="grid">
          <div>
            <div class="tall"><h2>第一步：准备数据</h2></div>
            <div><h2>第二步：核对口径</h2></div>
          </div>
          <div>
            <h2>第三步：生成结论</h2>
          </div>
        </div>
        <script>window.addEventListener('load', () => window.scrollTo(0, 600));</script>
        </body></html>""",
        encoding="utf-8",
    )
    rep = prism.diagnose(scrolled, {"medium": "static"}, viewports=[(1440, 900), (1512, 982)])
    hits = [f for f in rep["findings"] if f["id"] == "D-step-order"]
    assert hits, rep["findings"]
    assert "第2步在首屏外，第3步已在首屏内（视口 1512x982）" in hits[0]["measured"], hits[0]


# =============================================================================
# G1-G7: round-4 fixes
# =============================================================================

def _duplicate_test_names(tests_root):
    duplicates = []
    for path in sorted(tests_root.rglob("test_*.py")):
        rel = path.relative_to(tests_root)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        scopes = [(str(rel), tree.body)]
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                scopes.append((f"{rel}::{node.name}", node.body))
        for scope, body in scopes:
            seen = set()
            for item in body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test_"):
                    if item.name in seen:
                        duplicates.append(f"{scope}: {item.name}")
                    seen.add(item.name)
    return duplicates


def test_no_duplicate_test_function_names():
    duplicates = _duplicate_test_names(ROOT / "tests")
    assert not duplicates, f"Duplicate test functions: {', '.join(duplicates)}"


def test_g2_svg_text_fragments_tspan_nesting_and_identity_dedup(tmp_path):
    direct_and_tspan = tmp_path / "svg_direct_tspan.html"
    direct_and_tspan.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:32px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        </style></head><body><h1>Direct + Tspan</h1>
        <svg width="420" height="120" viewBox="0 0 420 120">
          <text x="20" y="40" font-size="20" fill="#111827">地球<tspan x="200" y="40">单位</tspan></text>
          <text x="20" y="40" font-size="20" fill="#111827">土星</text>
        </svg></body></html>""",
        encoding="utf-8",
    )
    rep_hit = prism.diagnose(direct_and_tspan, {"medium": "static"}, viewports=[(1440, 900)])
    geom_hit = rep_hit["boundary_checks"]["geometry_integrity"]
    assert not geom_hit["passed"] and "B-geometry" in ids(rep_hit), geom_hit
    assert any({"地球", "土星"} <= set(p[:2]) for p in geom_hit["overlaps"]), geom_hit["overlaps"]

    container_tspan = tmp_path / "svg_container_tspan.html"
    container_tspan.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:32px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        </style></head><body><h1>Container Tspan</h1>
        <svg width="420" height="120" viewBox="0 0 420 120">
          <text y="40" font-size="20" fill="#111827"><tspan x="10">甲</tspan><tspan x="300">乙</tspan></text>
          <text x="150" y="40" font-size="20" fill="#111827">丙</text>
        </svg></body></html>""",
        encoding="utf-8",
    )
    rep_ok = prism.diagnose(container_tspan, {"medium": "static"}, viewports=[(1440, 900)])
    assert rep_ok["boundary_checks"]["geometry_integrity"]["passed"], rep_ok["boundary_checks"]["geometry_integrity"]

    nested = tmp_path / "svg_nested.html"
    nested.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:32px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        </style></head><body><h1>Nested SVG</h1>
        <svg width="420" height="160" viewBox="0 0 420 160">
          <svg x="0" y="0" width="420" height="160" viewBox="0 0 420 160">
            <text x="40" y="64" font-size="20" fill="#111827">地球</text>
            <text x="40" y="64" font-size="20" fill="#111827">土星</text>
          </svg>
        </svg></body></html>""",
        encoding="utf-8",
    )
    rep_nested = prism.diagnose(nested, {"medium": "static"}, viewports=[(1440, 900)])
    matches = [p for p in rep_nested["boundary_checks"]["geometry_integrity"]["overlaps"] if {"地球", "土星"} <= set(p[:2])]
    assert len(matches) == 1, matches

    two_svgs = tmp_path / "svg_two_same_labels.html"
    two_svgs.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:32px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        button{font-size:16px;padding:8px 16px;color:#111827;background:#E5E7EB;border:1px solid #9CA3AF}
        </style></head><body><h1>Two Charts</h1>
        <button id="move2" type="button">切换第二图</button>
        <svg width="420" height="120" viewBox="0 0 420 120">
          <text x="40" y="64" font-size="20" fill="#111827">地球</text>
          <text x="40" y="64" font-size="20" fill="#111827">土星</text>
        </svg>
        <svg width="420" height="120" viewBox="0 0 420 120">
          <text x="40" y="64" font-size="20" fill="#111827">地球</text>
          <text id="s2" x="240" y="64" font-size="20" fill="#111827">土星</text>
        </svg>
        <script>
          document.getElementById('move2').addEventListener('click', () => {
            document.getElementById('s2').setAttribute('x', '40');
          });
        </script></body></html>""",
        encoding="utf-8",
    )
    rep_two = prism.diagnose(two_svgs, {"medium": "live"}, viewports=[(1440, 900)])
    geom_two = rep_two["boundary_checks"]["geometry_integrity"]
    assert not geom_two["passed"] and "B-geometry" in ids(rep_two), geom_two
    assert any(
        len(p) >= 3 and {"地球", "土星"} <= set(p[:2]) and p[2].startswith("after:")
        for p in geom_two["overlaps"]
    ), geom_two["overlaps"]


def test_g3_liveness_settle_peer_fallback_and_delayed_svg_overlap(tmp_path):
    async_peer = tmp_path / "liveness_async_peer.html"
    async_peer.write_text(
        """<!doctype html><html><head><meta charset="utf-8"></head><body>
        <div role="tablist">
          <button id="a" type="button" role="tab">甲</button>
          <button id="b" type="button" role="tab">乙</button>
        </div>
        <output id="out">初始</output>
        <script>
          let n = 0;
          document.getElementById('b').addEventListener('click', () => {
            const out = document.getElementById('out');
            const id = ++n;
            out.textContent = '阶段1-' + id;
            setTimeout(() => { out.textContent = '阶段2-' + id; }, 300);
          });
        </script></body></html>""",
        encoding="utf-8",
    )
    live_async = prism.verify(async_peer, medium="live")["boundary_checks"]["editability_or_liveness"]
    assert not live_async["passed"] and live_async["dead_controls"] == 1, live_async

    dead_mid_peer = tmp_path / "liveness_dead_mid_peer.html"
    dead_mid_peer.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        .seg button.on{background:#111827;color:#FFFFFF}
        </style></head><body>
        <div class="seg">
          <button type="button" class="on" data-v="甲">甲</button>
          <button type="button" data-v="乙">乙</button>
          <button type="button" data-v="丙">丙</button>
        </div>
        <output id="out">甲</output>
        <script>
          const btns = [...document.querySelectorAll('.seg button')];
          const out = document.getElementById('out');
          for (const b of btns) {
            if (b.dataset.v === '乙') continue;
            b.addEventListener('click', () => {
              btns.forEach(x => x.classList.remove('on'));
              b.classList.add('on');
              out.textContent = b.dataset.v;
            });
          }
        </script></body></html>""",
        encoding="utf-8",
    )
    live_mid = prism.verify(dead_mid_peer, medium="live")["boundary_checks"]["editability_or_liveness"]
    assert not live_mid["passed"] and live_mid["dead_controls"] == 1, live_mid

    delayed_svg = tmp_path / "liveness_delayed_svg.html"
    delayed_svg.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:32px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        button{font-size:16px;padding:8px 16px;color:#111827;background:#E5E7EB;border:1px solid #9CA3AF}
        button.on{background:#111827;color:#FFFFFF}
        </style></head><body><h1>Delayed Overlap</h1>
        <button role="tab" id="switch" type="button">切换标签</button>
        <svg width="420" height="160" viewBox="0 0 420 160">
          <text x="40" y="64" font-size="20" fill="#111827">地球</text>
          <text id="saturn" x="240" y="64" font-size="20" fill="#111827">土星</text>
        </svg>
        <script>
          const btn = document.getElementById('switch');
          btn.addEventListener('click', () => {
            btn.classList.add('on');
            setTimeout(() => document.getElementById('saturn').setAttribute('x', '40'), 200);
          });
        </script></body></html>""",
        encoding="utf-8",
    )
    rep_delayed = prism.diagnose(delayed_svg, {"medium": "live"}, viewports=[(1440, 900)])
    geom_delayed = rep_delayed["boundary_checks"]["geometry_integrity"]
    assert not geom_delayed["passed"] and "B-geometry" in ids(rep_delayed), geom_delayed
    assert any(
        len(p) >= 3 and {"地球", "土星"} <= set(p[:2]) and p[2].startswith("after:")
        for p in geom_delayed["overlaps"]
    ), geom_delayed["overlaps"]


def test_g4_near_miss_respects_numeric_boundaries():
    res = prism.coverage("内部编号 12334", [{"id": "t", "value": "−233 °C"}])
    assert res["passed"] is False and res["missing"] == ["t"]
    assert "near_misses" not in res, res


def test_g5_step_order_excludes_nav_and_long_sentences(tmp_path):
    nav_bad_body = tmp_path / "steps_nav_ignored_bad_body.html"
    nav_bad_body.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:40px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        nav{display:flex;gap:24px;margin-bottom:40px}
        .grid{display:grid;grid-template-columns:1fr 1fr;gap:32px}
        .tall{height:900px}
        </style></head><body>
          <nav><span>第一步</span><span>第二步</span><span>第三步</span></nav>
          <div class="grid">
            <div>
              <div class="tall"><h2>第一步：准备数据</h2></div>
              <div><h2>第二步：核对口径</h2></div>
            </div>
            <div>
              <h2>第三步：生成结论</h2>
            </div>
          </div>
        </body></html>""",
        encoding="utf-8",
    )
    rep_bad = prism.diagnose(nav_bad_body, {"medium": "static"}, viewports=[(1512, 982)])
    assert "D-step-order" in ids(rep_bad), rep_bad["findings"]

    long_prose = tmp_path / "steps_long_prose_ok.html"
    long_prose.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:40px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        .tall{height:1050px}
        </style></head><body>
          <p>第三步完成后才能导出结果，请先检查每一项数据是否完整且口径一致。</p>
          <p>Step 10x 说明标签不应命中英文步骤序号。</p>
          <div class="tall"><h2>第一步：准备数据</h2></div>
          <div><h2>第二步：核对口径</h2></div>
          <div><h2>第三步：生成结论</h2></div>
        </body></html>""",
        encoding="utf-8",
    )
    rep_ok = prism.diagnose(long_prose, {"medium": "static"}, viewports=[(1512, 982)])
    assert "D-step-order" not in ids(rep_ok), rep_ok["findings"]


def test_g6_remaster_emits_c1_vivid_drift_warning(tmp_path):
    src = tmp_path / "gold_remaster.html"
    src.write_text(
        """<!doctype html><html><head><style>
        body{background:#FFFFFF;color:#111827}
        .hero{background:#E8B020;color:#111827}
        .mark{color:#E8B020}
        .sub{background:#0E7490;color:#FFFFFF}
        </style></head><body><h1 class="hero">Gold</h1><span class="mark">Mark</span><p class="sub">Sub</p></body></html>""",
        encoding="utf-8",
    )
    remaster = color.generate_remaster(src)
    assert any(w.startswith("c1 ") for w in remaster.get("palette_warnings", [])), remaster.get("palette_warnings")


def test_g7_swatch_displays_vivid_warnings():
    import html as html_lib
    import re
    result = color.generate("品牌视觉指南", {"medium": "live"}, anchor="#E8B020")
    assert result.get("palette_warnings"), result
    swatch = color.swatch_html(result, "品牌视觉指南")
    huechips = re.findall(r'<ul class="chips huechips">(.*?)</ul>', swatch, re.S)
    assert huechips and all("var(--p-c1-vivid)" in block for block in huechips), huechips
    for warning in result["palette_warnings"]:
        assert html_lib.escape(warning) in swatch, warning


# =============================================================================
# R6: round-6 fixes
# =============================================================================

def test_r6_unsettled_peer_marks_original_unverified(tmp_path):
    page = tmp_path / "liveness_unsettled_peer.html"
    page.write_text(
        """<!doctype html><html><head><meta charset="utf-8"></head><body>
        <div role="tablist">
          <button id="a" type="button" role="tab">甲</button>
          <button id="b" type="button" role="tab">乙</button>
        </div>
        <output id="out">初始</output>
        <script>
          document.getElementById('b').addEventListener('click', () => {
            const out = document.getElementById('out');
            const started = Date.now();
            let tick = 0;
            out.textContent = 'tick-' + (++tick);
            const timer = setInterval(() => {
              out.textContent = 'tick-' + (++tick);
              if (Date.now() - started >= 2500) clearInterval(timer);
            }, 50);
          });
        </script></body></html>""",
        encoding="utf-8",
    )
    live = prism.verify(page, medium="live")["boundary_checks"]["editability_or_liveness"]
    assert live.get("unverified_controls", 0) >= 1 or live["dead_controls"] >= 1, live
    if live["dead_controls"] == 0:
        assert live["passed"] is True, live


def test_r6_peer_browser_error_marks_original_unverified(tmp_path):
    page = tmp_path / "liveness_peer_error.html"
    page.write_text(
        """<!doctype html><html><head><meta charset="utf-8"></head><body>
        <div role="tablist">
          <button id="a" type="button" role="tab">甲</button>
          <span style="position:relative;display:inline-block">
            <button id="b" type="button" role="tab">乙</button>
            <span style="position:absolute;inset:0;background:transparent"></span>
          </span>
        </div>
        <output id="out">初始</output>
        <script>
          document.getElementById('b').addEventListener('click', () => {
            document.getElementById('out').textContent = '已切换';
          });
        </script></body></html>""",
        encoding="utf-8",
    )
    live = prism.verify(page, medium="live")["boundary_checks"]["editability_or_liveness"]
    assert live.get("unverified_controls") == 1 and live["dead_controls"] == 1, live


def test_r6_near_miss_excludes_comma_separated_numbers():
    before = prism.coverage("内部编号 1,233", [{"id": "t", "value": "−233 °C"}])
    assert before["passed"] is False and "near_misses" not in before, before

    after = prism.coverage("年度预算 233,000 元", [{"id": "t", "value": "−233 °C"}])
    assert after["passed"] is False and "near_misses" not in after, after

    zh_comma = prism.coverage("温度为 233，较高", [{"id": "t", "value": "−233 °C"}])
    assert zh_comma["passed"] is False and "t" in zh_comma.get("near_misses", {}), zh_comma
    assert any("233" in s for s in zh_comma["near_misses"]["t"]), zh_comma["near_misses"]


def test_r6_step_order_uses_full_text_length(tmp_path):
    page = tmp_path / "steps_full_text.html"
    page.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:40px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        .tall{height:1050px}
        </style></head><body>
          <p>第三步<em>完成后才能导出结果，请先检查每一项数据是否完整且口径一致。</em></p>
          <div class="tall"></div>
          <h2>第一步：准备数据</h2>
          <h2>第二步：核对口径</h2>
          <h2>第三步：生成结论</h2>
        </body></html>""",
        encoding="utf-8",
    )
    rep = prism.diagnose(page, {"medium": "static"}, viewports=[(1512, 982)])
    assert "D-step-order" not in ids(rep), rep["findings"]


def test_r6_svg_text_overlap_positioned_sibling_tspans(tmp_path):
    overlap = tmp_path / "svg_tspan_overlap.html"
    overlap.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:32px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        </style></head><body><h1>Positioned Tspan</h1>
        <svg width="420" height="120" viewBox="0 0 420 120">
          <text font-size="20" fill="#111827"><tspan x="20" y="40">地球</tspan><tspan x="20" y="40">土星</tspan></text>
        </svg></body></html>""",
        encoding="utf-8",
    )
    rep_bad = prism.diagnose(overlap, {"medium": "static"}, viewports=[(1440, 900)])
    geom_bad = rep_bad["boundary_checks"]["geometry_integrity"]
    assert not geom_bad["passed"] and "B-geometry" in ids(rep_bad), geom_bad
    matches = [p for p in geom_bad["overlaps"] if {"地球", "土星"} <= set(p[:2])]
    assert len(matches) == 1, geom_bad["overlaps"]

    clean = tmp_path / "svg_tspan_inline.html"
    clean.write_text(
        """<!doctype html><html><head><meta charset="utf-8"><style>
        body{margin:0;padding:32px;background:#FFFFFF;color:#111827;font-family:sans-serif}
        </style></head><body><h1>Inline Tspan</h1>
        <svg width="420" height="120" viewBox="0 0 420 120">
          <text x="20" y="40" font-size="20" fill="#111827">地球<tspan>土星</tspan></text>
        </svg></body></html>""",
        encoding="utf-8",
    )
    rep_clean = prism.diagnose(clean, {"medium": "static"}, viewports=[(1440, 900)])
    geom_clean = rep_clean["boundary_checks"]["geometry_integrity"]
    assert geom_clean["passed"] and geom_clean["overlaps"] == [], geom_clean


def test_r6_duplicate_guard_scans_subdirs_and_classes(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "test_mod_dup.py").write_text(
        "def test_dup(): pass\n\ndef test_dup(): pass\n",
        encoding="utf-8",
    )
    (sub / "test_cls_dup.py").write_text(
        "class TestA:\n    def test_same(self): pass\n    def test_same(self): pass\n",
        encoding="utf-8",
    )
    (tmp_path / "test_ok.py").write_text(
        "class TestA:\n    def test_same(self): pass\n\nclass TestB:\n    def test_same(self): pass\n",
        encoding="utf-8",
    )
    (sub / "test_ok.py").write_text(
        "def test_same(): pass\n",
        encoding="utf-8",
    )
    dups = _duplicate_test_names(tmp_path)
    assert dups == [
        "sub/test_cls_dup.py::TestA: test_same",
        "sub/test_mod_dup.py: test_dup",
    ], dups
