"""Paired changes to real rendered pages and visible slide evidence."""
import json
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.util import Inches

from skill.scripts import prism

HERE = Path(__file__).parent
color = prism.companion("prism_color")


def brew(variant):
    return (HERE / "fixtures" / variant / "brew.html").read_text(encoding="utf-8")


def check(tmp_path, html, boundary="fact_coverage", facts=None):
    page = tmp_path / "probe.html"
    page.write_text(html, encoding="utf-8")
    lock = None
    if facts is not None:
        lock = tmp_path / "locked.json"
        lock.write_text(json.dumps(facts), encoding="utf-8")
    medium = "live" if boundary == "editability_or_liveness" else "static"
    return prism.verify(page, lock, medium=medium, viewports=[(1440, 900)])["boundary_checks"][boundary]


def test_gradient_contrast_uses_painted_background(tmp_path):
    hero = """<header style="padding:32px;background:linear-gradient(135deg, #07192D, #0F2B4C)">
              <h1 style="color:#FFFFFF">Observatory</h1></header>"""
    assert check(tmp_path, hero, "contrast_floor")["passed"]
    light = hero.replace("#07192D, #0F2B4C", "#FFFFFF, #EAEAEA")
    result = check(tmp_path, light, "contrast_floor")
    assert not result["passed"]
    assert result["issues"][0]["text"] == "Observatory"


def test_optical_negative_margin_and_offscreen_heading(tmp_path):
    hero = '<header style="padding:24px"><h1 id="title" style="margin-top:-6px">Observatory</h1></header>'
    assert check(tmp_path, hero, "geometry_integrity")["passed"]
    result = check(tmp_path, hero.replace("margin-top:-6px", "margin-left:-60px"), "geometry_integrity")
    assert not result["passed"] and result["negative_margins"] == ["title"]


def test_trimmed_lettering_and_real_collision(tmp_path):
    original = brew("A")
    assert check(tmp_path, original, "geometry_integrity")["passed"]
    collision = original.replace("top:87px", "top:48px")
    result = check(tmp_path, collision, "geometry_integrity")
    assert not result["passed"]
    assert any(set(pair) == {"ONYX COFFEE LAB", "GEOMETRY"} for pair in result["overlaps"])


def test_svg_label_requires_painted_text(tmp_path):
    original = brew("C")
    facts = [{"id": "brand", "value": "ONYX COFFEE LAB"}, {"id": "product", "value": "GEOMETRY"}]
    assert check(tmp_path, original, facts=facts)["passed"]
    faded = original.replace("<text ", '<text style="opacity:0" ', 1)
    assert check(tmp_path, faded, facts=facts)["missing"] == ["brand"]


def test_svg_tspan_visibility_and_row_binding(tmp_path):
    html = """<svg width="320" height="150">
    <text x="10" y="20">2023</text><text x="100" y="20">45.0 <tspan>fb⁻¹</tspan></text>
    <text x="10" y="50">2024</text><text x="100" y="50">123.4 fb⁻¹</text>
    <text y="80">shown<tspan display="none">ghost1</tspan><tspan visibility="hidden">ghost2</tspan></text>
    <g opacity="0"><text y="90">ghost3</text></g>
    <text y="100" fill-opacity="0">ghost4</text><text x="400" y="20">ghost5</text>
    </svg><svg style="position:absolute;top:1100px"><text y="24">ghost6</text></svg>"""
    hidden = [{"id": i, "value": f"ghost{i}"} for i in range(1, 7)]
    assert check(tmp_path, html, facts=hidden)["missing"] == list(range(1, 7))
    assert check(tmp_path, html, facts={"fact_tuples": [["2023", "45.0 fb⁻¹"]]})["passed"]
    assert not check(tmp_path, html, facts={"fact_tuples": [["2024", "45.0 fb⁻¹"]]})["passed"]


def test_reset_after_real_brew_change(tmp_path):
    original = brew("C")
    assert check(tmp_path, original, "editability_or_liveness")["passed"]
    inert = original.replace("</script>", "byId('reset').onclick=null;</script>")
    result = check(tmp_path, inert, "editability_or_liveness")
    assert not result["passed"] and result["dead_controls"] == 1
    for partial in ("n=1;show()", "method='filter';show()"):
        broken = original.replace("n=1;method='filter';show()", partial)
        assert not check(tmp_path, broken, "editability_or_liveness")["passed"]


@pytest.mark.parametrize("reset", ["<button data-reset type=button onclick='this.form.reset()'>Restore</button>",
                                    "<input type=reset>"])
def test_reset_requires_values_not_just_feedback(tmp_path, reset):
    form = f"""<form><input type=number min=1 value=2><input type=checkbox>{reset}</form>"""
    assert check(tmp_path, form, "editability_or_liveness")["passed"]
    inert = form.replace("<form>", """<form onreset="event.preventDefault();document.title='Reset';this.dataset.done=1">""")
    assert not check(tmp_path, inert, "editability_or_liveness")["passed"]


def test_dead_peer_after_live_controls(tmp_path):
    html = '<nav>' + ''.join(f'<button onclick="this.textContent+=1">{i}</button>' for i in range(6)) + '</nav>'
    assert check(tmp_path, html, "editability_or_liveness")["passed"]
    broken = html.replace('onclick="this.textContent+=1">5', '>5')
    assert check(tmp_path, broken, "editability_or_liveness")["dead_controls"] == 1


@pytest.mark.parametrize("required,clean,corrupt", [
    ("< 8.0%", "&lt;8.0%", "&gt; 8.0%"), ("-12%", "−12%", "12%"),
    ("12%", "12%", "-12%"), ("8.0%", "8.0%", "&gt; 8.0%"),
])
def test_signed_and_comparator_exact(tmp_path, required, clean, corrupt):
    facts = [{"id": "direct", "value": required}, {"id": "bound", "must_include": ["Margin", required]}]
    assert check(tmp_path, f"<p>Margin {clean}</p>", facts=facts)["passed"]
    assert check(tmp_path, f"<p>Margin {corrupt}</p>", facts=facts)["missing"] == ["direct", "bound"]


@pytest.mark.parametrize("facts", [
    {"fact_tuples": [["2023", "45.0 fb⁻¹"], ["2024", "123.4 fb⁻¹"]]},
    [{"id": "row", "must_include": ["2023", "45.0 fb⁻¹"]}],
    [{"id": "years", "fact_tuples": [["2023", "45.0 fb⁻¹"], ["2024", "123.4 fb⁻¹"]]}],
])
def test_swap_and_cross_row_borrowing(tmp_path, facts):
    html = """<table><tr><td>2023</td><td>45.0 fb⁻¹</td></tr>
              <tr><td>2024</td><td>123.4 fb⁻¹</td></tr></table>"""
    swapped = html.replace("2023", "tmp").replace("2024", "2023").replace("tmp", "2024")
    assert check(tmp_path, html, facts=facts)["passed"]
    result = check(tmp_path, swapped, facts=facts)
    assert not result["passed"] and result["coverage"] == 0


def test_visual_line_break_is_a_fact_boundary(tmp_path):
    text = "<p>Alpha 14%<br>Beta 28%</p>"
    facts = [{"id": "alpha", "must_include": ["Alpha", "14%"]}]
    assert check(tmp_path, text, facts=facts)["passed"]
    assert not check(tmp_path, text.replace("14%", "28%").replace("Beta 28%", "Beta 14%"), facts=facts)["passed"]


def test_same_card_only(tmp_path):
    html = '<div class="card"><h2>Net</h2><p>12%</p></div><div class="card"><h2>Gross</h2><p>18%</p></div>'
    facts = [{"id": "net", "must_include": ["Net", "12%"]}]
    assert check(tmp_path, html, facts=facts)["passed"]
    assert not check(tmp_path, html.replace("12%", "18%").replace("Gross", "Gross 12%"), facts=facts)["passed"]


def test_move_from_slide_to_notes(tmp_path):
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    shape = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1))
    shape.text = "Margin -12%"
    path, lock = tmp_path / "slide.pptx", tmp_path / "locked.json"
    lock.write_text('[{"id":"margin","value":"-12%"}]')
    deck.save(path)
    assert prism.verify(path, lock)["boundary_checks"]["fact_coverage"]["passed"]
    slide.notes_slide.notes_text_frame.text = shape.text
    shape.text = "Margin"
    deck.save(path)
    assert prism.verify(path, lock)["boundary_checks"]["fact_coverage"]["missing"] == ["margin"]


@pytest.mark.parametrize("brand", [None, *sorted(prism.BRANDS)])
def test_focus_ring_against_both_grounds(brand):
    anchor = prism.brand_rules(brand)["palette"]["accent"] if brand else None
    for k in (2, 3, 4):
        for scheme in color.generate("instrument", k=k, anchor=anchor)["schemes"]:
            css = scheme["css_vars"]
            assert css["--p-bg"] == css["--p-ground"]
            for ground in ("--p-bg", "--p-surface"):
                assert prism.contrast_ratio(css["--p-focus-ring"], css[ground]) >= 3


def test_director_routing_budget():
    skill = HERE.parent / "skill"
    route = (skill / "SKILL.md").read_bytes()
    assert len(route) <= 12_198
    assert b"references/art-direction.md" in route and (skill / "references/art-direction.md").is_file()
