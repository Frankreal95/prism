"""v4.6 regressions: Track 1 (10 fixes), Track 2 (unknowns placeholder_guard & social routing), Track 3 (Keynote stage & WCAG overlay contrast)."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skill/scripts/prism.py"
spec = importlib.util.spec_from_file_location("prism_v46_engine", SCRIPT)
prism = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prism)
prism_color = prism.companion("prism_color")
prism_review = prism.companion("prism_review")
prism_assets = prism.companion("prism_assets")


@pytest.fixture(autouse=True)
def private_state(tmp_path, monkeypatch):
    monkeypatch.setenv("PRISM_HOME", str(tmp_path / "state"))


def run_cli(*args, code=0):
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), *map(str, args)],
        capture_output=True,
        timeout=120,
    )
    assert proc.returncode == code, (
        f"expected rc={code}, got {proc.returncode}\n"
        f"stdout:\n{proc.stdout.decode(errors='replace')}\n"
        f"stderr:\n{proc.stderr.decode(errors='replace')}"
    )
    return proc


def ids(report):
    return {f["id"] for f in report["findings"]}


def blank_slide(deck):
    return deck.slides.add_slide(deck.slide_layouts[6])


def add_rect(slide, left, top, width, height, fill=None, line=None):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    if fill:
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor.from_string(fill)
    else:
        shape.fill.background()
    if line:
        shape.line.color.rgb = RGBColor.from_string(line)
    else:
        shape.line.fill.background()
    return shape


def add_text(slide, left, top, width, height, text, color="1A1A1A", size=14, bold=False, word_wrap=True):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = word_wrap
    p = tf.paragraphs[0]
    run = p.add_run()
    run.text = text
    run.font.color.rgb = RGBColor.from_string(color)
    run.font.size = Pt(size)
    run.font.bold = bold
    return box


def make_social_card_html(path, body_text, *, width=1080, height=1440, centered=False):
    margin_rule = "margin: 0 auto;" if centered else ""
    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html {{ background: #F7F7F5; }}
  body {{
    width: {width}px;
    height: {height}px;
    {margin_rule}
    background: #F7F7F5;
    color: #111827;
    font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif;
    overflow: hidden;
  }}
  main {{
    width: 100%;
    height: 100%;
    padding: 96px 84px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  h1 {{ font-size: 56px; line-height: 1.2; font-weight: 700; color: #0F172A; }}
  p {{ font-size: 28px; line-height: 1.55; color: #1F2937; }}
  .foot {{ font-size: 20px; color: #374151; }}
</style>
</head>
<body>
  <main>
    <h1>核心结论</h1>
    <p>{body_text}</p>
    <div class="foot">数据口径：实测样本</div>
  </main>
</body>
</html>"""
    path.write_text(html, encoding="utf-8")
    return path


# =============================================================================
# Track 1: 10 core fixes
# =============================================================================

@pytest.mark.parametrize("medium", ["social", "print", "projector"])
def test_t1_unified_medium_flag_across_subcommands(tmp_path, medium):
    # lookup
    lu = json.loads(run_cli("lookup", "--surface", "html", "--medium", medium).stdout)
    assert lu["axes"]["medium"] == medium

    # palette
    pal = json.loads(run_cli("palette", "--medium", medium).stdout)
    assert pal["medium"] == medium

    # diagnose
    (tmp_path / "delivery").mkdir()
    w, h = (760, 1040) if medium == "print" else (1080, 1440)
    card = make_social_card_html(
        tmp_path / f"delivery/card_{medium}.html", "简洁摘要内容用于验证介质路由。", width=w, height=h, centered=True
    )
    diag = json.loads(run_cli("diagnose", card, "--medium", medium).stdout)
    assert diag["axes"]["medium"] == medium

    # inspect
    out_dir = tmp_path / f"inspect_{medium}"
    insp = json.loads(run_cli("inspect", card, "--medium", medium, "--out-dir", out_dir).stdout)
    assert insp["pages"] >= 1
    assert Path(insp["contact_sheet"]).is_file()


def test_t1_medium_conflict_with_axes_errors(tmp_path):
    card = make_social_card_html(tmp_path / "conflict.html", "冲突校验测试页面。")

    for cmd in (
        ("lookup", "--surface", "html", "--medium", "print", "--axes", "medium=social"),
        ("diagnose", card, "--medium", "projector", "--axes", "medium=print"),
        ("palette", "--medium", "social", "--axes", "medium=projector"),
    ):
        proc = run_cli(*cmd, code=2)
        assert "Conflicting medium" in proc.stderr.decode(errors="replace")

    # Matching values must succeed
    ok = json.loads(run_cli("lookup", "--surface", "html", "--medium", "print", "--axes", "medium=print").stdout)
    assert ok["axes"]["medium"] == "print"


def test_t1_print_medium_a4_svg_text_rect_overlap_and_no_viewport_fit(tmp_path):
    overlap_html = tmp_path / "print_svg_overlap.html"
    overlap_html.write_text(
        """<!doctype html>
<html><head><meta charset="utf-8"><style>
  @page { size: A4; margin: 12mm; }
  body { margin: 0; padding: 32px; background: #FFFFFF; color: #111111; font-family: sans-serif; }
</style></head>
<body>
  <h1>Quarterly Print Sheet</h1>
  <svg width="640" height="240" viewBox="0 0 640 240" xmlns="http://www.w3.org/2000/svg">
    <rect id="bar-q1" x="60" y="60" width="120" height="44" fill="#1D4ED8" />
    <text x="80" y="88" font-size="20" fill="#111111">Q1 Revenue $4.2M</text>
  </svg>
</body></html>""",
        encoding="utf-8",
    )
    report = json.loads(run_cli("diagnose", overlap_html, "--medium", "print", code=1).stdout)
    assert "viewport_fit" not in report["boundary_checks"]
    geom = report["boundary_checks"]["geometry_integrity"]
    assert not geom["passed"]
    assert "B-geometry" in ids(report)
    assert any(
        len(pair) >= 2 and "Q1 Revenue" in pair[0] and pair[1].startswith("svg:rect")
        for pair in geom.get("overlaps", [])
    ), geom

    clean_html = tmp_path / "print_svg_clean.html"
    clean_html.write_text(
        """<!doctype html>
<html><head><meta charset="utf-8"><style>
  @page { size: A4; margin: 12mm; }
  body { margin: 0; padding: 32px; background: #FFFFFF; color: #111111; font-family: sans-serif; }
</style></head>
<body>
  <h1>Quarterly Print Sheet</h1>
  <svg width="640" height="240" viewBox="0 0 640 240" xmlns="http://www.w3.org/2000/svg">
    <rect id="bar-q1" x="60" y="20" width="220" height="44" fill="#1D4ED8" />
    <text x="60" y="120" font-size="20" fill="#111111">Q1 Revenue $4.2M</text>
  </svg>
</body></html>""",
        encoding="utf-8",
    )
    clean_report = json.loads(run_cli("diagnose", clean_html, "--medium", "print").stdout)
    assert "viewport_fit" not in clean_report["boundary_checks"]
    assert clean_report["boundary_checks"]["geometry_integrity"]["passed"], clean_report["boundary_checks"]["geometry_integrity"]


def test_t1_sr_only_and_1x1_clip_do_not_false_positive_negative_margins(tmp_path):
    html = tmp_path / "a11y_sr_only.html"
    html.write_text(
        """<!doctype html>
<html><head><meta charset="utf-8"><style>
  body { margin: 0; padding: 32px; background: #FFFFFF; color: #111827; font-family: sans-serif; }
  .sr-only {
    position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px;
    overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0;
  }
  .custom-a11y-clip {
    position: absolute; width: 1px; height: 1px; margin: -4px;
    overflow: hidden; clip-path: inset(50%);
  }
</style></head>
<body>
  <span class="sr-only">Skip to main content</span>
  <span class="custom-a11y-clip">Screen reader table summary</span>
  <main>
    <h1>Operational Metrics</h1>
    <p>Conversion rose 14% across Q3 cohorts with zero regressions.</p>
  </main>
</body></html>""",
        encoding="utf-8",
    )
    report = prism.diagnose(html, {"medium": "static"})
    geom = report["boundary_checks"]["geometry_integrity"]
    assert geom["passed"], geom
    assert geom.get("negative_margins") == []
    assert "B-geometry" not in ids(report)

    # Control: a real visible negative margin must still be flagged
    bad = tmp_path / "visible_neg_margin.html"
    bad.write_text(
        """<!doctype html>
<html><head><meta charset="utf-8"><style>
  body { margin: 0; padding: 48px; background: #FFFFFF; color: #111827; font-family: sans-serif; }
  .pull { margin-left: -24px; }
</style></head>
<body><p class="pull">Visible element with negative margin.</p></body></html>""",
        encoding="utf-8",
    )
    bad_report = prism.diagnose(bad, {"medium": "static"})
    assert not bad_report["boundary_checks"]["geometry_integrity"]["passed"]
    assert len(bad_report["boundary_checks"]["geometry_integrity"]["negative_margins"]) >= 1


def test_t1_pptx_geometry_nowrap_overflow_and_zorder_occlusion(tmp_path):
    # Case 1: word_wrap=False single-line overflow
    deck_nowrap = Presentation()
    slide = blank_slide(deck_nowrap)
    add_text(
        slide, 1.0, 1.0, 1.5, 0.5,
        "This single unwrapped headline far exceeds a 1.5 inch container width",
        size=18, word_wrap=False,
    )
    p_nowrap = tmp_path / "nowrap_overflow.pptx"
    deck_nowrap.save(p_nowrap)
    rep_nowrap = prism.diagnose(p_nowrap, {"task": "decide"})
    geom = rep_nowrap["boundary_checks"]["geometry_integrity"]
    assert not geom["passed"]
    assert "B-geometry" in ids(rep_nowrap)
    assert any(len(item) >= 2 and item[1] == "text_overflow_nowrap" for item in geom["issues"]), geom

    # Control: word_wrap=True does not trigger text_overflow_nowrap
    deck_wrap = Presentation()
    slide_w = blank_slide(deck_wrap)
    add_text(
        slide_w, 1.0, 1.0, 4.0, 1.2,
        "Wrapped headline stays safely inside its text box bounds",
        size=18, word_wrap=True,
    )
    p_wrap = tmp_path / "wrap_ok.pptx"
    deck_wrap.save(p_wrap)
    rep_wrap = prism.diagnose(p_wrap, {"task": "decide"})
    assert not any(
        len(item) >= 2 and item[1] == "text_overflow_nowrap"
        for item in rep_wrap["boundary_checks"]["geometry_integrity"]["issues"]
    )

    # Case 2: later opaque shape occluding earlier text in Z-order
    deck_occ = Presentation()
    slide_occ = blank_slide(deck_occ)
    add_text(slide_occ, 1.0, 1.0, 4.0, 1.0, "Important KPI headline underneath", size=20)
    add_rect(slide_occ, 0.8, 0.9, 4.4, 1.2, fill="1E293B")  # drawn AFTER text
    p_occ = tmp_path / "occluded.pptx"
    deck_occ.save(p_occ)
    rep_occ = prism.diagnose(p_occ, {"task": "decide"})
    geom_occ = rep_occ["boundary_checks"]["geometry_integrity"]
    assert not geom_occ["passed"]
    assert "B-geometry" in ids(rep_occ)
    assert any(len(item) >= 2 and item[1] == "occluded_by" for item in geom_occ["issues"]), geom_occ

    # Control: background rect drawn BEFORE text is not occlusion
    deck_bg = Presentation()
    slide_bg = blank_slide(deck_bg)
    add_rect(slide_bg, 0.8, 0.9, 4.4, 1.2, fill="1E293B")
    add_text(slide_bg, 1.0, 1.0, 4.0, 1.0, "Important KPI headline on top", color="FFFFFF", size=20)
    p_bg = tmp_path / "bg_ok.pptx"
    deck_bg.save(p_bg)
    rep_bg = prism.diagnose(p_bg, {"task": "decide"})
    assert not any(
        len(item) >= 2 and item[1] == "occluded_by"
        for item in rep_bg["boundary_checks"]["geometry_integrity"]["issues"]
    )


def test_t1_wordy_glance_cjk_conversion_and_int_word_count(tmp_path):
    # ~76 Han characters total across heading + body + footer -> 0.5 * ~76 ~= 38 <= 75
    cjk_body = (
        "拉美跨境卖家今年第三季度履约时效提升显著，"
        "墨西哥本地仓次日达覆盖率突破七成，"
        "巴西清关平均耗时缩短两天，"
        "客单价与复购率同步走高，"
        "核心品类毛利保持稳定增长态势。"
    )
    card = make_social_card_html(tmp_path / "social_cjk_76.html", cjk_body)

    ver = prism.verify(card, medium="social")
    wc = ver["aesthetic_telemetry"]["word_count"]
    assert isinstance(wc, int) and not isinstance(wc, bool)
    assert 65 <= wc <= 95

    diag = prism.diagnose(card, {"medium": "social", "session": "glance"}, viewports=[(1080, 1440)])
    assert "D-wordy-glance" not in ids(diag), diag["findings"]

    # Control: ~200 Han chars in a single 1080x1440 view -> 0.5 * ~200 ~= 100 > 75 -> must trigger D-wordy-glance
    wordy_card = make_social_card_html(tmp_path / "social_cjk_wordy.html", cjk_body * 3)
    diag_wordy = prism.diagnose(wordy_card, {"medium": "social", "session": "glance"}, viewports=[(1080, 1440)])
    assert "D-wordy-glance" in ids(diag_wordy), diag_wordy["findings"]


def test_t1_baseline_triage_in_deconstruct_and_narrow_mean_structured_deck(tmp_path):
    # Slide 1: 18 native shapes; Slide 2: 1 native table + 2 textboxes -> mean=10.5 < 18,
    # but max_slide_shapes=18 and native_tables=1 -> should recommend elevate_in_place.
    deck = Presentation()
    s1 = blank_slide(deck)
    for row in range(6):
        for col in range(3):
            add_text(s1, 0.4 + col * 3.1, 0.4 + row * 1.1, 2.7, 0.6, f"Metric {row}-{col}")
    s2 = blank_slide(deck)
    add_text(s2, 0.5, 0.4, 8.0, 0.6, "Structured comparison table", size=20)
    tbl = s2.shapes.add_table(3, 3, Inches(0.5), Inches(1.3), Inches(8.5), Inches(3.5)).table
    for r in range(3):
        for c in range(3):
            tbl.cell(r, c).text = f"R{r}C{c}"
    add_text(s2, 0.5, 5.2, 8.0, 0.5, "Source: internal ledger Q3")

    path = tmp_path / "structured_narrow_mean.pptx"
    deck.save(path)

    dec = prism.deconstruct(path)
    assert "baseline_triage" in dec
    assert dec["baseline_triage"]["recommended_track"] == "elevate_in_place", dec["baseline_triage"]
    assert "native_tables=1" in dec["baseline_triage"]["reason"]
    assert "max_slide_shapes=18" in dec["baseline_triage"]["reason"]

    diag = prism.diagnose(path, {})
    assert diag["baseline_triage"] == dec["baseline_triage"]


def test_t1_adapt_social_png_and_print_pdf(tmp_path):
    card = make_social_card_html(tmp_path / "adapt_card.html", "安全区内的简洁社媒卡片正文。")
    png_out = tmp_path / "export_social.png"
    res_social = json.loads(
        run_cli("adapt", "social", card, "--out", png_out, "--size", "1080x1440").stdout
    )
    assert res_social["target"] == "social"
    assert res_social["size"] == [1080, 1440]
    assert res_social["safe_zone"]["passed"] is True, res_social["safe_zone"]
    assert png_out.is_file()
    with Image.open(png_out) as im:
        assert im.size == (1080, 1440)

    pdf_out = tmp_path / "export_print.pdf"
    res_print = json.loads(run_cli("adapt", "print", card, "--out", pdf_out).stdout)
    assert res_print["target"] == "print"
    assert pdf_out.is_file()
    pdf_bytes = pdf_out.read_bytes()
    assert pdf_bytes.startswith(b"%PDF-") and len(pdf_bytes) > 500


def test_t1_inspect_social_single_page_and_assess_fix_high_score_no_action(tmp_path):
    (tmp_path / "delivery").mkdir()
    card = make_social_card_html(tmp_path / "delivery/social_1080x1440.html", "单张竖屏 3:4 卡片不被 900px 切两半。")
    out_dir = tmp_path / "inspect_social"
    res = json.loads(run_cli("inspect", card, "--medium", "social", "--out-dir", out_dir).stdout)
    assert res["pages"] == 1, res
    assert len(res["page_facts"]) == 1

    schema = json.loads((out_dir / "scores.schema.json").read_text(encoding="utf-8"))
    sheet_id = schema["properties"]["sheet_id"]["const"]

    # High-score dimensions (9 or 10) omit action; low-score dimension (7) supplies action -> accepted
    scores_ok = {
        "sheet_id": sheet_id,
        "binding_id": res["binding_id"],
        "reviewer": "self",
        "round": 1,
        "disposition": "fix",
        "brand_swap_passed": True,
        "brand_swap_note": "Specific layout tied to the dataset.",
        "preserve": ["Page 1: bold typographic hook in A1:H2"],
        "dimensions": {
            "hook": {"score": 9, "evidence": [{"page": 1, "cell": "A1", "observation": "Clear focal anchor."}]},
            "typography": {"score": 9, "evidence": [{"page": 1, "cell": "B2", "observation": "Clean rhythm."}]},
            "contrast": {"score": 10, "evidence": [{"page": 1, "cell": "C3", "observation": "Balanced contrast."}]},
            "narrative": {"score": 9, "evidence": [{"page": 1, "cell": "D4", "observation": "Direct claim."}]},
            "finish": {
                "score": 7,
                "evidence": [{
                    "page": 1,
                    "cell": "E6",
                    "observation": "Footer spacing slightly tight.",
                    "action": "Add 16px bottom padding above footer baseline.",
                }],
            },
        },
    }
    scores_path = out_dir / "scores.json"
    scores_path.write_text(json.dumps(scores_ok, ensure_ascii=False), encoding="utf-8")
    assessed = prism_review.assess(scores_path)
    assert assessed["disposition"] == "fix"
    assert len(assessed["rework_checklist"]) == 1
    assert assessed["rework_checklist"][0]["dimension"] == "finish"

    # Low-score (<9) dimension missing action -> ValueError
    scores_bad = json.loads(json.dumps(scores_ok))
    del scores_bad["dimensions"]["finish"]["evidence"][0]["action"]
    scores_bad_path = out_dir / "scores_bad.json"
    scores_bad_path.write_text(json.dumps(scores_bad, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="supply a rework action"):
        prism_review.assess(scores_bad_path)

    # All dimensions >= 9 with zero actions under disposition=fix -> ValueError
    scores_empty_fix = json.loads(json.dumps(scores_ok))
    scores_empty_fix["dimensions"]["finish"] = {
        "score": 9,
        "evidence": [{"page": 1, "cell": "E6", "observation": "Minor polish only."}],
    }
    scores_empty_path = out_dir / "scores_empty_fix.json"
    scores_empty_path.write_text(json.dumps(scores_empty_fix, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="at least one rework action"):
        prism_review.assess(scores_empty_path)


def test_t1_palette_from_small_accent_default_violet_warning_and_projector_scheme_c(tmp_path):
    # 1) 1%-5% small-area high-chroma accent in an image (97% neutral gray + 3% vivid red-orange)
    img = Image.new("RGB", (200, 200), (244, 245, 246))
    # 3% area = 1200 pixels -> 40x30 block of #E85D04
    for x in range(20, 60):
        for y in range(20, 50):
            img.putpixel((x, y), (0xE8, 0x5D, 0x04))
    img_path = tmp_path / "small_accent.png"
    img.save(img_path)

    remaster_img = prism_color.generate_remaster(img_path)
    extracted = remaster_img["source_palette"]["extracted"]
    assert extracted, remaster_img["source_palette"]
    target_h = prism_color.hex_oklch("#E85D04")[2]
    assert any(
        e["oklch"][1] >= 0.08 and prism_color.hue_gap(e["oklch"][2], target_h) <= 20.0
        for e in extracted
    ), extracted

    # 2) Unbranded default_violet() triggers palette_warnings; branded suppresses it
    violet_html = tmp_path / "violet_source.html"
    violet_html.write_text(
        """<!doctype html><html><head><style>
        body { background: #FAFAFA; color: #111827; }
        .accent { color: #7C3AED; border: 1px solid #7C3AED; }
        .sub { background: #0E7490; color: #FFFFFF; }
        </style></head><body><h1 class="accent">Title</h1><p class="sub">Body</p></body></html>""",
        encoding="utf-8",
    )
    unbranded = prism_color.generate_remaster(violet_html)
    assert unbranded.get("palette_warnings"), unbranded
    assert any("D-default-violet" in w for w in unbranded["palette_warnings"])

    branded = prism_color.generate_remaster(violet_html, brand="acme")
    assert "palette_warnings" not in branded

    # 3) medium=projector flips Scheme C to light crisp white (remaster-print)
    proj = json.loads(run_cli("palette", "--from", violet_html, "--medium", "projector").stdout)
    scheme_c = next(s for s in proj["schemes"] if s["id"] == "C")
    assert scheme_c["polarity"] == "light"
    assert scheme_c["ground"] == "#FFFFFF"
    assert scheme_c["harmony"] == "remaster-print"


def test_t1_lookup_print_precise_filters_conflicting_items():
    res = json.loads(
        run_cli("lookup", "--surface", "html", "--medium", "print", "--axes", "tone=precise").stdout
    )
    mech_ids = {m["id"] for m in res["mechanisms"]}
    resolved_winners = {r.get("winner") for r in res["resolved"]}
    lens_ids = {l["id"] for l in res["lenses"]}
    craft_ids = {c["id"] for c in res.get("craft_directives", [])}

    assert "warm-editorial-ground" not in mech_ids
    assert "warm-editorial-ground" not in resolved_winners
    assert "html-cinematic-launch-narrative" not in lens_ids
    assert "figure-ground-elevation" not in craft_ids


# =============================================================================
# Track 2: unknowns placeholder_guard, track_profile routing, social 3x4 card
# =============================================================================

def test_t2_brief_unknowns_placeholder_guard_in_lookup_and_palette_within_wire_budget(tmp_path):
    brief = {
        "reader": {
            "action": "decide budget allocation",
            "success": "approve Q4 plan",
            "decision_basis": "verified unit economics",
        },
        "axes": {"audience": "exec", "task": "decide", "medium": "live", "density": "dense"},
        "unknowns": [
            "Q4 Brazil ICMS rate pending final tax ruling",
            "Mexico warehouse lease renewal discount not yet signed",
            "Carrier peak-season surcharge schedule unconfirmed",
        ],
    }
    brief_path = tmp_path / "brief_unknowns.json"
    brief_path.write_text(json.dumps(brief, ensure_ascii=False), encoding="utf-8")

    # lookup CLI enforces <= 2046B wire limit (<= 2047 with trailing newline)
    lu_proc = run_cli("lookup", "--surface", "html", "--brief", brief_path)
    raw_line = lu_proc.stdout.rstrip(b"\n")
    assert len(raw_line) <= prism.WIRE_LIMIT, f"lookup wire size {len(raw_line)} > {prism.WIRE_LIMIT}"
    lu = json.loads(raw_line)
    assert "placeholder_guard" in lu
    assert "[TBD]" in lu["placeholder_guard"]

    # palette CLI also returns placeholder_guard
    pal = json.loads(run_cli("palette", "--brief", brief_path).stdout)
    assert "placeholder_guard" in pal
    assert "[TBD]" in pal["placeholder_guard"]
    assert "Q4 Brazil ICMS rate" in pal["placeholder_guard"]


def test_t2_track_profile_routing_social_amplify_vs_instrument_distill():
    social_by_medium = prism.lookup_axes("html", {"medium": "social"})
    assert social_by_medium["track_profile"] == "social_amplify"

    social_by_axes = prism.lookup_axes(
        "html", {"audience": "public", "task": "persuade", "density": "sparse"}
    )
    assert social_by_axes["track_profile"] == "social_amplify"

    instrument = prism.lookup_axes(
        "html", {"audience": "exec", "task": "decide", "medium": "live", "density": "dense"}
    )
    assert instrument["track_profile"] == "instrument_distill"


def test_t2_html_social_3x4_poster_card_discoverable():
    card = json.loads(run_cli("lookup", "--explain", "html-social-3x4-poster").stdout)
    assert card["kind"] == "card"
    assert card["id"] == "html-social-3x4-poster"
    assert card["surface"] == "html"
    assert card["pixel_physics"]["canvas_px"] == [1080, 1440]

    lu = prism.lookup_axes(
        "html",
        {"medium": "social", "density": "sparse"},
        intent="social poster xiaohongshu 3x4 vertical card shareable hook",
    )
    assert "html-social-3x4-poster" in {l["id"] for l in lu["lenses"]}, lu["lenses"]


# =============================================================================
# Track 3: Keynote role='stage' 4-condition gate, WCAG large/body overlay contrast, hero stage card
# =============================================================================

def _make_stage_deck(
    path,
    *,
    stage_rgb=(0x10, 0x18, 0x28),
    fg_specs=(
        ("Launch Headline", "FFFFFF", 36, True),
        ("Native editable keynote subtitle", "E2E8F0", 16, False),
    ),
):
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    slide = blank_slide(deck)
    img_path = path.with_suffix(".stage.png")
    Image.new("RGB", (640, 360), stage_rgb).save(img_path)
    pic = slide.shapes.add_picture(str(img_path), Inches(0), Inches(0), deck.slide_width, deck.slide_height)
    for idx, (text, color_hex, size_pt, bold) in enumerate(fg_specs):
        add_text(slide, 1.0, 1.5 + idx * 1.8, 10.5, 1.1, text, color=color_hex, size=size_pt, bold=bold)
    deck.save(path)
    return path, pic.name


def _write_assets(path, entries):
    path.write_text(json.dumps({"assets": entries}, ensure_ascii=False), encoding="utf-8")
    return path


def test_t3_keynote_stage_four_condition_exemption_and_hard_fail_cases(tmp_path):
    # 1) All 4 conditions met -> full_slide_raster exempted
    ok_pptx, pic_name = _make_stage_deck(tmp_path / "stage_ok.pptx")
    assets_ok = _write_assets(
        tmp_path / "assets_ok.json",
        [{"id": "hero-stage", "kind": "licensed", "role": "stage", "slide": 1, "shape": pic_name}],
    )
    rep_ok = prism.diagnose(ok_pptx, {"task": "persuade"}, assets=assets_ok)
    geom_ok = rep_ok["boundary_checks"]["geometry_integrity"]
    assert geom_ok["passed"], geom_ok
    assert geom_ok["full_slide_rasters"] == 0
    inventory = rep_ok["boundary_checks"]["editability_or_liveness"]
    assert inventory["passed"] is None and inventory["status"] == "UNAVAILABLE"
    assert inventory["native_shapes"] >= 2 and inventory["full_slide_rasters"] == 0
    assert "B-geometry" not in ids(rep_ok)

    # 2) Unregistered (no assets manifest) -> hard fail
    rep_unreg = prism.diagnose(ok_pptx, {"task": "persuade"})
    assert not rep_unreg["boundary_checks"]["geometry_integrity"]["passed"]
    assert rep_unreg["boundary_checks"]["geometry_integrity"]["full_slide_rasters"] == 1
    assert "B-geometry" in ids(rep_unreg)

    # 2b) Registered with wrong role (hero instead of stage) -> hard fail
    assets_wrong_role = _write_assets(
        tmp_path / "assets_wrong_role.json",
        [{"id": "hero-stage", "kind": "licensed", "role": "hero", "slide": 1, "shape": pic_name}],
    )
    rep_wrong_role = prism.diagnose(ok_pptx, {"task": "persuade"}, assets=assets_wrong_role)
    assert not rep_wrong_role["boundary_checks"]["geometry_integrity"]["passed"]
    assert rep_wrong_role["boundary_checks"]["geometry_integrity"]["full_slide_rasters"] == 1

    # 3) Missing foreground objects (< 2 native foreground shapes) -> hard fail
    few_fg_pptx, few_pic = _make_stage_deck(
        tmp_path / "stage_few_fg.pptx",
        fg_specs=(("Only one headline shape", "FFFFFF", 36, True),),
    )
    assets_few = _write_assets(
        tmp_path / "assets_few.json",
        [{"id": "hero-stage", "kind": "licensed", "role": "stage", "slide": 1, "shape": few_pic}],
    )
    rep_few = prism.diagnose(few_fg_pptx, {"task": "persuade"}, assets=assets_few)
    assert not rep_few["boundary_checks"]["geometry_integrity"]["passed"]
    assert rep_few["boundary_checks"]["geometry_integrity"]["full_slide_rasters"] == 1

    # 4) Only page numbers / numeric text -> hard fail
    num_pptx, num_pic = _make_stage_deck(
        tmp_path / "stage_page_num_only.pptx",
        fg_specs=(("01 / 12", "FFFFFF", 28, True), ("2026", "E2E8F0", 18, False)),
    )
    assets_num = _write_assets(
        tmp_path / "assets_num.json",
        [{"id": "hero-stage", "kind": "licensed", "role": "stage", "slide": 1, "shape": num_pic}],
    )
    rep_num = prism.diagnose(num_pptx, {"task": "persuade"}, assets=assets_num)
    assert not rep_num["boundary_checks"]["geometry_integrity"]["passed"]
    assert rep_num["boundary_checks"]["geometry_integrity"]["full_slide_rasters"] == 1


def test_t3_deck_check_large_text_3_0_vs_body_text_4_5_contrast(tmp_path):
    # #707070 on #101828 has contrast ~3.6:1 (passes 3.0:1 for >=24pt, fails 4.5:1 for 14pt body)
    ratio = prism.contrast_ratio("#707070", "#101828")
    assert 3.2 <= ratio <= 4.1, ratio

    # Large text (>=24pt) passes at 3.0:1
    large_pptx, large_pic = _make_stage_deck(
        tmp_path / "stage_large_3_0.pptx",
        stage_rgb=(0x10, 0x18, 0x28),
        fg_specs=(
            ("Keynote Hero Display", "707070", 28, False),
            ("Crisp Secondary Anchor", "FFFFFF", 16, False),
        ),
    )
    assets_large = [{"id": "stage-bg", "kind": "licensed", "role": "stage", "slide": 1, "shape": large_pic}]
    raw_large = prism.deck(large_pptx, asset_scan=True)
    res_large, _ = prism_assets.deck_check(
        large_pptx, assets_large, raw_large["slides"], prism.contrast_ratio, prism_review.render_pages
    )
    assert res_large["passed"], res_large
    assert any(o["minimum"] == 3.0 for o in res_large["overlays"]), res_large["overlays"]

    # Body text (14pt) fails at 4.5:1 with the exact same #707070 ink
    body_pptx, body_pic = _make_stage_deck(
        tmp_path / "stage_body_4_5.pptx",
        stage_rgb=(0x10, 0x18, 0x28),
        fg_specs=(
            ("Keynote Hero Display", "FFFFFF", 28, False),
            ("Body caption fails four point five contrast", "707070", 14, False),
        ),
    )
    assets_body = [{"id": "stage-bg", "kind": "licensed", "role": "stage", "slide": 1, "shape": body_pic}]
    raw_body = prism.deck(body_pptx, asset_scan=True)
    res_body, _ = prism_assets.deck_check(
        body_pptx, assets_body, raw_body["slides"], prism.contrast_ratio, prism_review.render_pages
    )
    assert not res_body["passed"], res_body
    overlay_fails = [i for i in res_body["issues"] if i["issue"] == "overlay_contrast"]
    assert overlay_fails and all(i["minimum"] == 4.5 for i in overlay_fails), res_body


def test_t3_ppt_keynote_hero_stage_card_discoverable():
    card = json.loads(run_cli("lookup", "--explain", "ppt-keynote-hero-stage").stdout)
    assert card["kind"] == "card"
    assert card["id"] == "ppt-keynote-hero-stage"
    assert card["surface"] == "ppt"
    assert card["pixel_physics"]["stage_image_role"] == "stage"

    lu = prism.lookup_axes(
        "ppt",
        {"audience": "public", "task": "persuade", "density": "sparse"},
        intent="keynote launch hero stage product reveal dark backdrop scrim",
    )
    assert "ppt-keynote-hero-stage" in {l["id"] for l in lu["lenses"]}, lu["lenses"]


# =============================================================================
# Carbon Audit Regressions: SVG geometry hit-test, social viewport, stage provenance
# =============================================================================

def test_v46_svg_path_direct_label_and_contained_rect_not_false_positive(tmp_path):
    # 1) Direct-label <text> inside a diagonal <path>'s AABB (but clear of stroke)
    #    + <rect> drawn before <text> completely containing <text> -> zero overlaps
    clean = tmp_path / "svg_clean_direct_label.html"
    clean.write_text(
        """<!doctype html>
<html><head><meta charset="utf-8"><style>
  body { margin: 0; padding: 32px; background: #FFFFFF; color: #111827; font-family: sans-serif; }
</style></head>
<body>
  <h1>Trend & Architecture</h1>
  <svg width="680" height="260" viewBox="0 0 680 260" xmlns="http://www.w3.org/2000/svg">
    <path id="trend-line" d="M 40 220 L 200 130 L 380 40" fill="none" stroke="#1D4ED8" stroke-width="2.5" />
    <text x="260" y="198" font-size="16" fill="#111827">Q3 +28% YoY</text>
    <rect id="node-card" x="430" y="70" width="190" height="56" rx="8" fill="#1E293B" />
    <text x="455" y="104" font-size="18" fill="#FFFFFF">Gateway Node</text>
  </svg>
</body></html>""",
        encoding="utf-8",
    )
    rep_clean = prism.diagnose(clean, {"medium": "print"})
    geom_clean = rep_clean["boundary_checks"]["geometry_integrity"]
    assert geom_clean["passed"], geom_clean
    assert geom_clean["overlaps"] == []

    # 2) Control A: <text> directly colliding with the <path> stroke -> flagged
    hit_path = tmp_path / "svg_path_collision.html"
    hit_path.write_text(
        """<!doctype html>
<html><head><meta charset="utf-8"><style>
  body { margin: 0; padding: 32px; background: #FFFFFF; color: #111827; font-family: sans-serif; }
</style></head>
<body>
  <h1>Trend Collision</h1>
  <svg width="680" height="260" viewBox="0 0 680 260" xmlns="http://www.w3.org/2000/svg">
    <path id="trend-line" d="M 40 220 L 200 130 L 380 40" fill="none" stroke="#1D4ED8" stroke-width="2" />
    <text x="165" y="138" font-size="18" fill="#111827">Crossing Line</text>
  </svg>
</body></html>""",
        encoding="utf-8",
    )
    rep_path = prism.diagnose(hit_path, {"medium": "print"})
    geom_path = rep_path["boundary_checks"]["geometry_integrity"]
    assert not geom_path["passed"], geom_path
    assert any(
        len(p) >= 2 and "Crossing Line" in p[0] and p[1] == "svg:path#trend-line"
        for p in geom_path["overlaps"]
    ), geom_path

    # 3) Control B: <rect> drawn AFTER <text> (occlusion) -> flagged
    occluded = tmp_path / "svg_rect_post_occlusion.html"
    occluded.write_text(
        """<!doctype html>
<html><head><meta charset="utf-8"><style>
  body { margin: 0; padding: 32px; background: #FFFFFF; color: #111827; font-family: sans-serif; }
</style></head>
<body>
  <h1>Rect Occlusion</h1>
  <svg width="680" height="260" viewBox="0 0 680 260" xmlns="http://www.w3.org/2000/svg">
    <text x="85" y="95" font-size="18" fill="#111827">Occluded Label</text>
    <rect id="cover-rect" x="60" y="60" width="220" height="56" fill="#1D4ED8" />
  </svg>
</body></html>""",
        encoding="utf-8",
    )
    rep_occ = prism.diagnose(occluded, {"medium": "print"})
    geom_occ = rep_occ["boundary_checks"]["geometry_integrity"]
    assert not geom_occ["passed"], geom_occ
    assert any(
        len(p) >= 2 and "Occluded Label" in p[0] and p[1] == "svg:rect#cover-rect"
        for p in geom_occ["overlaps"]
    ), geom_occ


def test_v46_diagnose_social_medium_defaults_to_1080x1440_viewport(tmp_path):
    poster = tmp_path / "social_100vw_poster.html"
    poster.write_text(
        """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 100vw;
    height: 100vh;
    background: #F7F7F5;
    color: #111827;
    font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif;
    overflow: hidden;
  }
  main {
    width: 100%;
    height: 100%;
    padding: 96px 84px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }
  h1 { font-size: 56px; line-height: 1.2; font-weight: 700; color: #0F172A; }
  p { font-size: 28px; line-height: 1.55; color: #1F2937; }
</style>
</head>
<body>
  <main>
    <h1>社媒 3:4 竖版海报</h1>
    <p>全幅 100vw 布局在 1080x1440 视口下自然贴合，不跑桌面三视口。</p>
  </main>
</body>
</html>""",
        encoding="utf-8",
    )
    diag = json.loads(run_cli("diagnose", poster, "--medium", "social").stdout)
    fit = diag["boundary_checks"]["viewport_fit"]
    assert diag["all_passed"], diag
    assert fit["passed"], fit
    assert [(v["w"], v["h"]) for v in fit["viewports"]] == [(1080, 1440)], fit["viewports"]
    assert "B-viewport" not in ids(diag)

    ver = json.loads(run_cli("verify", poster, "--medium", "social").stdout)
    vfit = ver["boundary_checks"]["viewport_fit"]
    assert ver["all_passed"], ver
    assert vfit["passed"], vfit
    assert [(v["w"], v["h"]) for v in vfit["viewports"]] == [(1080, 1440)], vfit["viewports"]


def test_v46_keynote_generated_stage_exempts_visible_watermark_but_concept_enforces(tmp_path):
    # 1) kind='generated', role='stage' with manifest provenance caption (NO visible '示意' on cover) -> passes
    stage_pptx, pic_name = _make_stage_deck(tmp_path / "keynote_gen_stage.pptx")
    stage_manifest = _write_assets(
        tmp_path / "stage_gen_manifest.json",
        [{
            "id": "hero-stage",
            "kind": "generated",
            "role": "stage",
            "slide": 1,
            "shape": pic_name,
            "caption": "发布会舞台光影示意",
        }],
    )
    rep_stage = prism.diagnose(stage_pptx, {"task": "persuade"}, assets=stage_manifest)
    assert rep_stage["boundary_checks"]["assets"]["passed"], rep_stage["boundary_checks"]["assets"]
    assert rep_stage["all_passed"], rep_stage

    # 2) kind='generated', role='stage' with provenance in slide speaker notes -> also passes
    notes_deck = Presentation(stage_pptx)
    notes_deck.slides[0].notes_slide.notes_text_frame.text = "Keynote hero stage AI illustration"
    notes_pptx = tmp_path / "keynote_gen_stage_notes.pptx"
    notes_deck.save(notes_pptx)
    stage_notes_manifest = _write_assets(
        tmp_path / "stage_gen_notes_manifest.json",
        [{"id": "hero-stage", "kind": "generated", "role": "stage", "slide": 1, "shape": pic_name}],
    )
    rep_notes = prism.diagnose(notes_pptx, {"task": "persuade"}, assets=stage_notes_manifest)
    assert rep_notes["boundary_checks"]["assets"]["passed"], rep_notes["boundary_checks"]["assets"]
    assert rep_notes["all_passed"], rep_notes

    # 3) kind='generated', role='stage' with NO manifest/notes trace -> blocked
    rep_no_trace = prism.diagnose(stage_pptx, {"task": "persuade"}, assets=stage_notes_manifest)
    assert not rep_no_trace["boundary_checks"]["assets"]["passed"]
    assert any(
        i["issue"] == "missing_stage_provenance_note"
        for i in rep_no_trace["boundary_checks"]["assets"]["issues"]
    ), rep_no_trace["boundary_checks"]["assets"]

    # 4) Control: kind='generated', role='concept' without visible '示意'/'illustration' -> still blocked
    concept_deck = Presentation()
    concept_deck.slide_width, concept_deck.slide_height = Inches(13.333), Inches(7.5)
    c_slide = blank_slide(concept_deck)
    img_path = tmp_path / "concept.png"
    Image.new("RGB", (320, 200), (0x10, 0x18, 0x28)).save(img_path)
    c_pic = c_slide.shapes.add_picture(str(img_path), Inches(6.5), Inches(1.5), Inches(5.0), Inches(3.2))
    add_text(c_slide, 1.0, 1.5, 4.8, 1.0, "Architecture Overview", color="111827", size=28, bold=True)
    add_text(c_slide, 1.0, 3.0, 4.8, 1.0, "Zero watermark in slide body text.", color="1F2937", size=16)
    concept_pptx = tmp_path / "concept_no_watermark.pptx"
    concept_deck.save(concept_pptx)
    concept_manifest = _write_assets(
        tmp_path / "concept_manifest.json",
        [{
            "id": "concept-fig",
            "kind": "generated",
            "role": "concept",
            "slide": 1,
            "shape": c_pic.name,
            "caption": "架构概念示意",
        }],
    )
    rep_concept = prism.diagnose(concept_pptx, {"task": "persuade"}, assets=concept_manifest)
    assert not rep_concept["boundary_checks"]["assets"]["passed"]
    assert "B-assets" in ids(rep_concept)
    assert any(
        i["issue"] == "missing_visible_illustration_caption"
        for i in rep_concept["boundary_checks"]["assets"]["issues"]
    ), rep_concept["boundary_checks"]["assets"]


@pytest.mark.parametrize("runtime", ["Antigravity", "Codex"])
def test_v46_image_route_prefers_host_over_local_image_unless_saved_preference(tmp_path, monkeypatch, runtime):
    prism_env = prism.companion("prism_env")
    fake_home = tmp_path / "home"
    local_skill = fake_home / ".agents" / "skills" / "local-image" / "SKILL.md"
    local_skill.parent.mkdir(parents=True)
    local_skill.write_text("# local-image\n", encoding="utf-8")

    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))
    monkeypatch.setenv("PRISM_RUNTIME", runtime)

    state_home = tmp_path / f"state_{runtime}"
    state_home.mkdir()

    default_probe = prism_env.probe(state_home)
    assert "local-image" in default_probe["image_skills"]
    assert default_probe["runtime"] == runtime
    assert default_probe["image_provider"] == "unset"
    assert default_probe["image_route"]["provider"] == "host"

    (state_home / "preferences.json").write_text(
        json.dumps({"image_provider": "local-image"}), encoding="utf-8"
    )
    pref_probe = prism_env.probe(state_home)
    assert pref_probe["image_provider"] == "local-image"
    assert pref_probe["image_route"] == {"provider": "local-image", "basis": "saved preference"}
