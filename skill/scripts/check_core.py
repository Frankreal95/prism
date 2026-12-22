"""Read back declared core objects on every slide. Static checks never certify application edits."""
import hashlib
import json
from pathlib import Path
import sys
from zipfile import BadZipFile, ZipFile
from io import BytesIO


def shapes(group):
    for obj in group:
        if hasattr(obj, "shapes"):
            yield from shapes(obj.shapes)
        else:
            yield obj


def check(obj, spec):
    kind = spec["kind"]
    if kind == "text":
        value = spec["text"]
        if not isinstance(value, str) or not value.strip():
            raise ValueError("missing expected text")
        return obj.has_text_frame and obj.text == value
    if kind == "table":
        rows = spec["cells"]
        if not rows or not any(str(v).strip() for row in rows for v in row):
            raise ValueError("empty expected table")
        if not obj.has_table:
            return False
        if any(c.is_merge_origin or c.is_spanned for c in obj.table.iter_cells()):
            raise ValueError("merged table requires manual inspection")
        return [[c.text for c in row.cells] for row in obj.table.rows] == rows
    if kind != "chart":
        raise ValueError("unsupported core type")
    if not obj.has_chart:
        return False
    chart = obj.chart
    if len(chart.plots) != 1 or not spec["series"] or not spec["categories"]:
        raise ValueError("need a single category chart with expected series")
    # Avoid APIs that create a workbook relationship when none was present.
    links = [r for r in chart.part.rels.values() if r.reltype.endswith("/package") and not r.is_external]
    if len(links) != 1:
        raise ValueError("no unique embedded workbook")
    with ZipFile(BytesIO(links[0].target_part.blob)) as book:
        if "xl/workbook.xml" not in book.namelist() or not any(n.startswith("xl/worksheets/sheet") for n in book.namelist()):
            raise ValueError("no worksheet")
    cats = chart.plots[0].categories
    if cats.depth != 1:
        raise ValueError("unsupported categories")
    values = [{"name":s.name, "values":list(s.values)} for s in chart.series]
    return [c.label for c in cats] == spec["categories"] and values == spec["series"]


def audit(deck, manifest):
    from pptx import Presentation
    raw = deck.read_bytes()
    slides = Presentation(BytesIO(raw)).slides
    data = manifest.read_bytes()
    expected = json.loads(data)
    if not isinstance(expected, list) or not expected or len(expected) != len(slides):
        raise ValueError("one independent expectation per slide required")
    results = []
    for idx, (slide, row) in enumerate(zip(slides,expected),1):
        items = row["core"]
        if row["page"] != idx or not isinstance(row["source"],str) or not row["source"].strip() or not items:
            raise ValueError(f"page {idx} needs source and core items")
        objects = list(shapes(slide.shapes))
        used = set()
        for spec in items:
            name = spec["name"]
            if not name or name in used:
                raise ValueError("duplicate or empty object name")
            used.add(name)
            found = [s for s in objects if s.name == name]
            result = dict(page=idx, name=name, kind=spec["kind"])
            try:
                if len(found)>1:
                    raise ValueError("ambiguous object name")
                test = bool(found) and check(found[0],spec)
                result.update(status="PASS" if test else "FAIL")
                if not test:
                    result["reason"] = "missing object or native type/content mismatch"
            except (ValueError, KeyError, AttributeError, NotImplementedError, TypeError, BadZipFile) as exc:
                result.update(status="UNAVAILABLE",reason=str(exc))
            results.append(result)
    flags = {r["status"] for r in results}
    state = "FAIL" if "FAIL" in flags else "UNAVAILABLE" if "UNAVAILABLE" in flags else "PASS"
    return dict(static=state, deck_sha256=hashlib.sha256(raw).hexdigest(),
                expected_sha256=hashlib.sha256(data).hexdigest(), objects=results,
                scope="native text, simple cells, chart cache and workbook presence only",
                target_edit="UNAVAILABLE",visual="UNAVAILABLE",export="UNAVAILABLE")


if __name__=="__main__":
    try:
        if len(sys.argv)!=3:
            raise ValueError("check_core.py file.pptx expected.json")
        result = audit(Path(sys.argv[1]),Path(sys.argv[2]))
    except Exception as exc:
        result = {"static":"UNAVAILABLE","target_edit":"UNAVAILABLE","reason":f"{type(exc).__name__}: {exc}"}
    print(json.dumps(result,ensure_ascii=False,indent=2))
    sys.exit({"PASS":0,"FAIL":1,"UNAVAILABLE":3}[result["static"]])
