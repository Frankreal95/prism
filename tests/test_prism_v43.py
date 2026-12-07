"""v4.3 regressions: Z-order text backgrounds, container-only carditis, baseline triage, Track E instructions."""
import importlib.util
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("prism_v43", ROOT / "skill/scripts/prism.py")
prism = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prism)


@pytest.fixture(autouse=True)
def private_state(tmp_path, monkeypatch):
    monkeypatch.setenv("PRISM_HOME", str(tmp_path / "state"))


def blank_slide(deck):
    return deck.slides.add_slide(deck.slide_layouts[6])


def filled(slide, kind, left, top, width, height, fill=None, line=None):
    shape = slide.shapes.add_shape(kind, Inches(left), Inches(top), Inches(width), Inches(height))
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


def transparent_text(slide, left, top, width, height, text, color, size=14):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    box.text = text
    font = box.text_frame.paragraphs[0].runs[0].font
    font.color.rgb = RGBColor.from_string(color)
    font.size = Pt(size)
    return box


def ids(report):
    return {f["id"] for f in report["findings"]}


def test_transparent_text_box_reads_against_shape_beneath(tmp_path):
    deck = Presentation()
    slide = blank_slide(deck)
    filled(slide, MSO_SHAPE.RECTANGLE, 1, 1, 6, 1.5, fill="1F2A44")
    transparent_text(slide, 1.2, 1.2, 5.6, 1.1, "Pipeline grew 18% quarter over quarter", "FFFFFF")
    path = tmp_path / "banner.pptx"
    deck.save(path)
    report = prism.diagnose(path, {"task": "decide"})
    assert report["boundary_checks"]["contrast_floor"]["passed"], report["boundary_checks"]["contrast_floor"]
    assert "B-contrast" not in ids(report)

    deck = Presentation()
    slide = blank_slide(deck)
    filled(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 1, 1, 6, 1.5, fill="FBF6D6")
    transparent_text(slide, 1.2, 1.2, 5.6, 1.1, "Churn held at 4% this quarter", "8A8A8A", size=12)
    path = tmp_path / "pale-pill.pptx"
    deck.save(path)
    report = prism.diagnose(path, {"task": "decide"})
    issues = report["boundary_checks"]["contrast_floor"]["issues"]
    assert "B-contrast" in ids(report) and not report["all_passed"]
    assert any(i.get("background") == "#FBF6D6" for i in issues), issues


def test_carditis_counts_only_card_sized_bordered_containers(tmp_path):
    deck = Presentation()
    slide = blank_slide(deck)
    for i in range(8):  # small bordered pills and badges
        filled(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.5 + i * 1.1, 0.5, 0.9, 0.35, line="3A6EA5")
        filled(slide, MSO_SHAPE.OVAL, 0.5 + i * 1.1, 1.2, 0.4, 0.4, line="3A6EA5")
    for i in range(4):  # long connectors, a straight line and small arrows
        connector = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(0.5), Inches(2.5 + i),
                                               Inches(9.5), Inches(2.5 + i))
        connector.line.color.rgb = RGBColor.from_string("555555")
        filled(slide, MSO_SHAPE.RIGHT_ARROW, 4 + i * 0.5, 6.5, 0.4, 0.3, line="555555")
    elbow = slide.shapes.add_connector(MSO_CONNECTOR.ELBOW, Inches(1), Inches(3), Inches(8), Inches(6))
    elbow.line.color.rgb = RGBColor.from_string("555555")
    path = tmp_path / "diagram.pptx"
    deck.save(path)
    assert "D-carditis" not in ids(prism.diagnose(path, {"task": "decide"}))

    deck = Presentation()
    slide = blank_slide(deck)
    for i in range(4):  # 2.2in x 2in on a 10in x 7.5in slide: 22% width, 27% height
        filled(slide, MSO_SHAPE.RECTANGLE, 0.3 + i * 2.4, 2, 2.2, 2, line="3A6EA5")
    path = tmp_path / "cards.pptx"
    deck.save(path)
    assert "D-carditis" in ids(prism.diagnose(path, {"task": "decide"}))


def rich_deck(path, slides=2, out_of_bounds=False):
    deck = Presentation()
    for _ in range(slides):
        slide = blank_slide(deck)
        for row in range(5):
            for col in range(4):
                transparent_text(slide, 0.4 + col * 2.4, 0.5 + row * 1.3, 2.0, 0.6, f"Stage {row}.{col}", "1A1A1A")
    if out_of_bounds:
        transparent_text(deck.slides[0], -1.5, 3, 2.0, 0.6, "Overflow note", "1A1A1A")
    deck.save(path)
    return path


def test_baseline_triage_tracks(tmp_path):
    triage = prism.diagnose(rich_deck(tmp_path / "rich.pptx"), {})["baseline_triage"]
    assert triage["recommended_track"] == "elevate_in_place" and "native_shapes=20.0" in triage["reason"]

    deck = Presentation()
    transparent_text(blank_slide(deck), 1, 1, 8, 5, "Raw meeting notes pasted as one block", "1A1A1A")
    deck.save(tmp_path / "sparse.pptx")
    triage = prism.diagnose(tmp_path / "sparse.pptx", {})["baseline_triage"]
    assert triage["recommended_track"] == "rebuild" and "native_shapes=1.0" in triage["reason"]

    triage = prism.diagnose(rich_deck(tmp_path / "oob.pptx", out_of_bounds=True), {})["baseline_triage"]
    assert triage["recommended_track"] == "rebuild" and "out_of_bounds=1" in triage["reason"]


def test_skill_size_and_track_e_instructions():
    skill = ROOT / "skill/SKILL.md"
    assert skill.stat().st_size <= 12288
    content = skill.read_text(encoding="utf-8")
    assert any(v in content for v in ("v4.3", "v4.4", "v4.5", "v4.6"))
    assert all(s in content for s in ("E 原位升维", "elevate_in_place", "Presentation(src.pptx)",
                                      "Render-First", "PNG"))
    track_e = next(line for line in content.splitlines() if "E 原位升维" in line)
    assert "PNG" in track_e and "Render-First" in track_e and "空白" in track_e
