"""Local rendering and coordinate-bound review receipts for Prism."""
import hashlib
import json
import math
import shutil
import sqlite3
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DIMENSIONS = {
    "hook": "三秒内能否指出主角与矛盾",
    "narrative": "图解是否让读者读出材料中的关系",
    "typography": "标题、正文与数据是否各有声部",
    "contrast": "底色与信号色是否支持阅读",
    "finish": "裁切、换行、对齐与收尾是否完整",
}


def score_schema(sheet_id=None, pages=None):
    text = {"type": "string", "pattern": r"\S"}
    place = {"page": {"type": "integer", "minimum": 1}, "cell": {"type": "string", "pattern": "^[A-H][1-6]$"},
             "observation": text, "action": text}
    if pages is not None:
        place["page"]["maximum"] = pages
    dimension = {"type": "object", "additionalProperties": False, "required": ["score", "evidence"],
                 "properties": {"score": {"type": "integer", "minimum": 0, "maximum": 10},
                                "evidence": {"type": "array", "minItems": 1, "items": {
                                    "type": "object", "additionalProperties": False, "properties": place,
                                    "required": ["page", "cell", "observation"]}}}}
    required = ["reviewer", "round", "dimensions"]
    if sheet_id:
        required.append("sheet_id")
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema", "title": "Prism pixel review",
        "type": "object", "additionalProperties": False, "required": required,
        "$defs": {"dimension": dimension},
        "properties": {
            "sheet_id": {"const": sheet_id} if sheet_id else text,
            "reviewer": {"enum": ["self", "blind"]}, "round": {"type": "integer", "minimum": 1, "maximum": 2},
            "final_independent_pass": {"type": "boolean"}, "total": {"type": "integer", "minimum": 0, "maximum": 50},
            "dimensions": {"type": "object", "additionalProperties": False, "required": list(DIMENSIONS),
                           "properties": {key: {"$ref": "#/$defs/dimension"} for key in DIMENSIONS}},
        },
        "allOf": [{"if": {"properties": {"reviewer": {"const": "self"}}},
                   "then": {"properties": {"final_independent_pass": {"const": False}}}}],
    }


def run_renderer(command):
    try:
        subprocess.run(command, check=True, timeout=120, capture_output=True, text=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"{Path(command[0]).name} could not render the artifact: {exc.stderr or exc}") from exc


def pdf_pages(pdf, work):
    binary = shutil.which("pdftoppm")
    if not binary:
        raise ValueError("Install Poppler (pdftoppm) to inspect paginated output.")
    prefix = work / "page"
    run_renderer([binary, "-r", "110", "-png", str(pdf), str(prefix)])
    paths = sorted(work.glob("page-*.png"), key=lambda p: int(p.stem.split("-")[-1]))
    if not paths:
        raise ValueError("The renderer produced no pages.")
    pages = []
    for path in paths:
        with Image.open(path) as im:
            pages.append(im.convert("RGB"))
    return pages


def render_pages(path, brief, work, launch_chromium):
    suffix = path.suffix.lower()
    if suffix == ".pptx":
        binary = shutil.which("soffice") or shutil.which("libreoffice")
        if not binary:
            raise ValueError("Install LibreOffice (soffice) to inspect PPTX.")
        run_renderer([binary, f"-env:UserInstallation={(work / 'profile').as_uri()}", "--headless",
                      "--convert-to", "pdf", "--outdir", str(work), str(path)])
        pdf = work / path.with_suffix(".pdf").name
        if not pdf.is_file():
            raise ValueError("LibreOffice produced no PDF. Check the input presentation.")
        return pdf_pages(pdf, work)
    if suffix != ".html":
        raise ValueError("inspect accepts an .html or .pptx artifact")
    from playwright.sync_api import Error as BrowserError, sync_playwright
    with sync_playwright() as pw:
        browser = launch_chromium(pw)
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1, reduced_motion="reduce",
                                    service_workers="block")
            missing = []
            page.on("requestfailed", lambda req: missing.append(req.resource_type) if req.resource_type in
                    {"document","script","stylesheet","image","font","media"} else None)
            page.route("http://**/*", lambda route: route.abort())
            page.route("https://**/*", lambda route: route.abort())
            printing = brief and brief["axes"].get("medium") == "print"
            if printing:
                page.emulate_media(media="print")
            page.goto(path.as_uri(), wait_until="load")
            page.evaluate("""async () => {
                await document.fonts.ready;
                await Promise.all([...document.images].map(img => {
                    img.loading = 'eager'; return img.decode();
                }));
            }""")
            if missing:
                raise ValueError("The offline render is missing resources: " + ", ".join(sorted(set(missing))) +
                                 ". Bundle these resources locally and render again.")
            if printing:
                pdf = work / "print.pdf"
                page.pdf(path=str(pdf), print_background=True, prefer_css_page_size=True)
                return pdf_pages(pdf, work)
            with Image.open(BytesIO(page.screenshot(full_page=True, animations="disabled"))) as im:
                source = im.convert("RGB")
            pages = []
            for y in range(0, source.height, 900):
                tile = Image.new("RGB", (source.width, 900), "#eeeeec")
                tile.paste(source.crop((0, y, source.width, min(source.height, y + 900))))
                pages.append(tile)
            return pages
        except BrowserError as exc:
            raise ValueError(f"Chromium could not render {path.name}. Check its local images, fonts and styles. {exc.message}") from exc
        finally:
            browser.close()


def make_sheet(pages):
    max_w, max_h = 850, 850
    for im in pages:
        im.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
    w, h = max(im.width for im in pages), max(im.height for im in pages)
    cols = min(2, len(pages))
    sheet = Image.new("RGB", (cols * (w + 48) + 12, math.ceil(len(pages) / cols) * (h + 64) + 12), "#eeefed")
    draw = ImageDraw.Draw(sheet)
    title, tick = ImageFont.load_default(size=15), ImageFont.load_default(size=13)
    for i, im in enumerate(pages):
        x = 44 + (i % cols) * (w + 48)
        y = 56 + (i // cols) * (h + 64)
        draw.text((x, y-43), f"PAGE {i+1:02d}", font=title, fill="#27302f")
        draw.text((x + im.width, y-43), f"{i+1} / {len(pages)}", font=tick, anchor="ra", fill="#465350")
        grid = Image.new("RGBA", im.size)
        guides = ImageDraw.Draw(grid)
        for count, letters in ((8, True), (6, False)):
            length = im.width if letters else im.height
            for n in range(count):
                center = (n + .5) * length / count
                if letters:
                    draw.text((x + center, y-13), chr(65+n), anchor="mm", font=tick, fill="#465350")
                else:
                    draw.text((x-15, y + center), str(n+1), anchor="mm", font=tick, fill="#465350")
                if n:
                    pos = round(n * length / count)
                    line = (pos, 0, pos, im.height) if letters else (0, pos, im.width, pos)
                    guides.line(line, fill=(113, 140, 150, 83))
        sheet.paste(Image.alpha_composite(im.convert("RGBA"), grid).convert("RGB"), (x, y))
    return sheet


def prepare(path, brief, out_dir, launch_chromium):
    path = path.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="prism-inspect-") as tmp:
        pages = render_pages(path, brief, Path(tmp), launch_chromium)
    sheet = make_sheet(pages)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "contact_sheet.png"
    sheet.save(target)
    sheet_id = hashlib.sha256(target.read_bytes()).hexdigest()
    schema = score_schema(sheet_id, len(pages))
    schema["x-prism"] = {"artifact": path.name, "pages": len(pages)}
    (out_dir / "scores.schema.json").write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    prompt = [
        "# 五维像素审阅", "", f"审阅 contact_sheet.png 的 {len(pages)} 页。每一页单独按 A–H 列、1–6 行定位。",
        "逐项打 0–10 整数分，并记录页码、格子和实际看到的元素。需要返工的格子写具体修改动作。", "",
        *[f"- `{k}`　{v}" for k, v in DIMENSIONS.items()], "",
    ]
    if brief:
        prompt += ["## 读者任务", "", *(f"- {brief['reader'][k]}" for k in ("action", "success", "decision_basis")), ""]
    prompt += ["## 交回评分", "", f"把 scores.json 与本图放在同一目录，sheet_id 填 `{sheet_id}`。",
               '填写 reviewer（制作者填 "self"，独立盲审者填 "blind"）、round（1 或 2）及五项 dimensions。',
               '单项格式为 `{"score":8,"evidence":[{"page":1,"cell":"B2","observation":"可定位的观察","action":"具体改法"}]}`。',
               "运行 `prism.py inspect --scores scores.json`。总分低于 42 时按清单修改，在同目录重新生成接触表并提交第二轮。",
               "第二轮仍低于 42 时交人工裁定。达到 42 的自评仍需独立审阅。", ""]
    (out_dir / "inspect_prompt.md").write_text("\n".join(prompt), encoding="utf-8")
    return {"pages": len(pages), "sheet_id": sheet_id, **{k: str((out_dir / name).resolve()) for k, name in (
        ("contact_sheet", "contact_sheet.png"), ("prompt", "inspect_prompt.md"), ("schema", "scores.schema.json"))}}


def assess(path):
    from jsonschema import Draft202012Validator
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    directory = path.resolve().parent
    schema_file = directory / "scores.schema.json"
    bound = schema_file.is_file()
    if bound:
        metadata = json.loads(schema_file.read_text(encoding="utf-8"))
        sheet_id = hashlib.sha256((directory / "contact_sheet.png").read_bytes()).hexdigest()
        if sheet_id != metadata["properties"]["sheet_id"]["const"]:
            raise ValueError("Review sheet and schema differ. Regenerate inspect in this directory.")
        schema = score_schema(sheet_id, metadata["x-prism"]["pages"])
        artifact = metadata["x-prism"]["artifact"]
    else:
        schema, artifact = score_schema(), path.stem
    error = next(Draft202012Validator(schema).iter_errors(doc), None)
    if error:
        raise ValueError(f"{error.json_path}: {error.message}")
    reviewer, current = doc["reviewer"], doc["round"]
    dimensions = doc["dimensions"]
    total = sum(d["score"] for d in dimensions.values())
    if doc.get("total", total) != total:
        raise ValueError("total must equal the five dimension scores")
    independent = reviewer == "blind" and total >= 42 and doc.get("final_independent_pass", True)
    if doc.get("final_independent_pass") and not independent:
        raise ValueError("A final independent pass requires a blind review of at least 42/50.")
    checklist = []
    if total < 42:
        for key, dimension in dimensions.items():
            if dimension["score"] == 10:
                continue
            for point in dimension["evidence"]:
                if not point.get("action", "").strip():
                    raise ValueError(f"{key} {point['cell']}: supply a rework action for this observation")
                checklist.append({"dimension": key, **point})
        checklist.sort(key=lambda p: (p["page"], p["cell"][1], p["cell"][0], p["dimension"]))
    receipt = hashlib.sha256(json.dumps(doc, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    # Scores can be resubmitted. Two simultaneous reviewers cannot consume the same slot twice.
    db = sqlite3.connect(directory / ".prism-review.sqlite3", isolation_level=None)
    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS reviews
            (artifact TEXT, round INTEGER, reviewer TEXT, sheet TEXT, receipt TEXT, total INTEGER,
             PRIMARY KEY (artifact, round, reviewer))""")
        previous = db.execute("SELECT round, reviewer, sheet, receipt, total FROM reviews WHERE artifact=?", (artifact,)).fetchall()
        slot = next((row for row in previous if row[:2] == (current, reviewer)), None)
        if slot and slot[3] != receipt:
            raise ValueError("This reviewer already submitted this round. Keep the receipt and use the next rework round.")
        if not slot:
            if any(r[0] > current for r in previous):
                raise ValueError("That review round has closed.")
            if current == 2:
                failures = [r for r in previous if r[0] == 1 and r[4] < 42]
                if not failures:
                    raise ValueError("Round 2 requires a below-threshold first round in the same directory.")
                if bound and any(r[2] == sheet_id for r in failures):
                    raise ValueError("Render the revised artifact before scoring round 2.")
            db.execute("INSERT INTO reviews VALUES (?,?,?,?,?,?)", (artifact, current, reviewer, doc.get("sheet_id"), receipt, total))
        db.commit()
    finally:
        db.close()
    status = ("independent_pass" if independent else "awaiting_blind_review") if total >= 42 else (
        "rework" if current == 1 else "needs_human_review")
    return {"reviewer": reviewer, "round": current, "total": total, "sheet_verified": bound,
            "final_independent_pass": independent, "status": status,
            "next_round": 2 if status == "rework" else None, "rework_checklist": checklist}
