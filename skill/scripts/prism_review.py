"""Local rendering and coordinate-bound review receipts for Prism."""
import hashlib
import json
import math
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DIMENSIONS = {
    "hook": "三秒内能否指出主角与矛盾",
    "narrative": "读者能否顺着 事件/结论 → 机制 → 证据 → 影响 → 边界/未知项 五环读通材料中的关系",
    "typography": "标题、正文与数据是否各有声部",
    "contrast": "底色与信号色是否支持阅读",
    "finish": "裁切、换行、对齐与收尾是否完整",
}
STORY_NARRATIVE = "每幕是否改变观众认知，幕与幕之间是否连续衔接而非开关式硬切"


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
    required = ["reviewer", "round", "dimensions", "disposition", "preserve"]
    if sheet_id:
        required.append("sheet_id")
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema", "title": "Prism pixel review",
        "type": "object", "additionalProperties": False, "required": required,
        "$defs": {"dimension": dimension},
        "properties": {
            "sheet_id": {"const": sheet_id} if sheet_id else text,
            "reviewer": {"enum": ["self", "blind"]}, "round": {"type": "integer", "minimum": 1, "maximum": 2},
            "disposition": {"enum": ["ship", "fix", "rebuild", "recapture"]},
            "preserve": {"type": "array", "minItems": 1, "maxItems": 2, "uniqueItems": True, "items": text},
            "brand_swap_passed": {"type": "boolean"}, "brand_swap_note": text,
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


def pdf_pages(pdf, work, word_counts=None):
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
    if word_counts is not None and shutil.which("pdftotext"):
        text = work / "page-text.txt"
        run_renderer(["pdftotext", "-enc", "UTF-8", str(pdf), str(text)])
        parts = text.read_text(encoding="utf-8").split("\f")
        if parts and not parts[-1].strip():
            parts.pop()
        if len(parts) != len(pages):
            raise ValueError("PDF text and rendered page counts differ.")
        word_counts.extend(len(re.findall(r"[\u3400-\u9fff]|[^\W_\u3400-\u9fff]+", part)) for part in parts)
    return pages


def _normalize_viewports(viewports):
    if not viewports:
        return []
    if isinstance(viewports, str):
        items = [part.strip() for part in viewports.split(",") if part.strip()]
    elif (isinstance(viewports, (tuple, list)) and len(viewports) == 2
          and all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in viewports)):
        return [(int(viewports[0]), int(viewports[1]))]
    else:
        items = list(viewports)
    sizes = []
    for item in items:
        if isinstance(item, str):
            match = re.fullmatch(r"([1-9][0-9]*)[xX]([1-9][0-9]*)", item.strip())
            if not match:
                raise ValueError(f"invalid viewport size: {item!r}")
            sizes.append((int(match.group(1)), int(match.group(2))))
        elif (isinstance(item, (tuple, list)) and len(item) == 2
              and all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in item)):
            sizes.append((int(item[0]), int(item[1])))
        else:
            raise ValueError(f"invalid viewport size: {item!r}")
    return sizes


def render_pages(path, brief, work, launch_chromium, word_counts=None, viewports=None, medium=None):
    suffix = path.suffix.lower()
    if suffix == ".pptx":
        binary = shutil.which("soffice") or shutil.which("libreoffice")
        if not binary:
            raise ValueError("Install LibreOffice (soffice) to inspect PPTX.")
        pdf = work / path.with_suffix(".pdf").name
        try:
            run_renderer([binary, f"-env:UserInstallation={(work / 'profile').as_uri()}", "--headless",
                          "--convert-to", "pdf", "--outdir", str(work), str(path)])
        except ValueError as exc:
            # Sandboxed macOS can deny soffice's IPC even in headless mode.
            if (sys.platform != "darwin" or not isinstance(exc.__cause__, subprocess.CalledProcessError)
                    or not Path("/Applications/LibreOffice.app/Contents/Frameworks/libmergedlo.dylib").is_file()):
                raise
            print("prism: soffice failed, retrying PDF export with LibreOfficeKit.", file=sys.stderr)
            run_renderer([sys.executable, str(Path(__file__).with_name("prism_lok.py")), str(path), str(pdf)])
        if not pdf.is_file():
            raise ValueError("LibreOffice produced no PDF. Check the input presentation.")
        return pdf_pages(pdf, work, word_counts)
    if suffix != ".html":
        raise ValueError("inspect accepts an .html or .pptx artifact")
    effective_medium = medium or (brief["axes"].get("medium") if brief and isinstance(brief.get("axes"), dict) else None)
    vp_list = _normalize_viewports(viewports)
    if vp_list:
        vw, vh = vp_list[0]
    elif effective_medium == "social":
        vw, vh = 1080, 1440
    else:
        vw, vh = 1440, 900
    from playwright.sync_api import Error as BrowserError, sync_playwright
    with sync_playwright() as pw:
        browser = launch_chromium(pw)
        try:
            page = browser.new_page(offline=True, viewport={"width": vw, "height": vh}, device_scale_factor=1, reduced_motion="reduce",
                                    service_workers="block")
            missing = []
            from urllib.parse import urlsplit, unquote
            def local_request(req):
                if req.url.startswith("file:") and not Path(unquote(urlsplit(req.url).path)).resolve().is_relative_to(path.parent):
                    missing.append("outside delivery folder")
            page.on("request", local_request)
            page.on("requestfailed", lambda req: missing.append(req.resource_type) if req.resource_type in
                    {"document","script","stylesheet","image","font","media"} else None)
            page.route("http://**/*", lambda route: route.abort())
            page.route("https://**/*", lambda route: route.abort())
            printing = effective_medium == "print"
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
                return pdf_pages(pdf, work, word_counts)
            with Image.open(BytesIO(page.screenshot(full_page=True, animations="disabled"))) as im:
                source = im.convert("RGB")
            if source.height <= vh or (effective_medium == "social" and source.height <= 1600):
                pages = [source]
                slice_h = max(vh, source.height)
            else:
                slice_h = vh
                pages = []
                for y in range(0, source.height, slice_h):
                    pages.append(source.crop((0, y, source.width, min(source.height, y + slice_h))))
            if word_counts is not None:
                # Assign each rendered word to its own screen slice, including paragraphs spanning slices.
                word_counts.extend(page.evaluate(r"""([count, sliceHeight]) => {
                    const counts = Array(count).fill(0), range = document.createRange();
                    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                    for (let n; n = walker.nextNode();) {
                        const e = n.parentElement;
                        if (e.closest('script,style,template') || !e.checkVisibility({opacityProperty:true,visibilityProperty:true})) continue;
                        for (const m of n.textContent.matchAll(/[\p{Script=Han}]|(?:(?!\p{Script=Han})[\p{L}\p{N}])+/gu)) {
                            range.setStart(n,m.index); range.setEnd(n,m.index+m[0].length);
                            const r = range.getBoundingClientRect(), i = Math.floor((r.top+r.height/2+scrollY)/sliceHeight);
                            if (r.width && r.height && r.right > 0 && r.left < innerWidth && i >= 0 && i < count) counts[i]++;
                        }
                    }
                    return counts;
                }""", [len(pages), slice_h]))
            return pages
        except BrowserError as exc:
            raise ValueError(f"Chromium could not render {path.name}. Check its local images, fonts and styles. {exc.message}") from exc
        finally:
            browser.close()


def make_sheet(pages):
    max_w, max_h = 850, 850
    first = pages[0]
    squint = first.resize((480, max(1, round(first.height * 480 / first.width))), Image.Resampling.LANCZOS)
    header = squint.height + 48
    pages = [p.copy() for p in pages]
    for im in pages:
        im.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
    w, h = max(im.width for im in pages), max(im.height for im in pages)
    cols = min(2, len(pages))
    sheet = Image.new("RGB", (max(536, cols * (w + 48) + 12), header + math.ceil(len(pages) / cols) * (h + 64) + 12), "#eeefed")
    draw = ImageDraw.Draw(sheet)
    title, tick = ImageFont.load_default(size=15), ImageFont.load_default(size=13)
    draw.text((44, 8), "3s Squint (480px)", font=title, fill="#27302f")
    sheet.paste(squint, (44, 32))
    for i, im in enumerate(pages):
        x = 44 + (i % cols) * (w + 48)
        y = header + 56 + (i // cols) * (h + 64)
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


def _make_story_sheet(shots):
    """Build story-contact-sheet.png from per-act viewport screenshots."""
    max_w, max_h = 640, 420
    tiles = []
    for shot in shots:
        with Image.open(shot["file"]) as im:
            copy = im.convert("RGB")
        copy.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
        tiles.append((shot, copy))
    if not tiles:
        return Image.new("RGB", (640, 200), "#121316")
    w = max(im.width for _, im in tiles)
    h = max(im.height for _, im in tiles)
    cols = min(2, len(tiles))
    rows = math.ceil(len(tiles) / cols)
    pad_x, pad_y, top_pad = 36, 52, 48
    canvas = Image.new("RGB", (cols * (w + pad_x) + pad_x, top_pad + rows * (h + pad_y) + 16), "#eeefed")
    draw = ImageDraw.Draw(canvas)
    title = ImageFont.load_default(size=15)
    tick = ImageFont.load_default(size=12)
    draw.text((pad_x, 14), f"Story Contact Sheet ({len(tiles)} acts)", font=title, fill="#27302f")
    for i, (shot, im) in enumerate(tiles):
        x = pad_x + (i % cols) * (w + pad_x)
        y = top_pad + 26 + (i // cols) * (h + pad_y)
        label = f"ACT {shot['index']:02d} · {shot['act_id']} (p={shot['actual_progress']:.2f})"
        status = "settled" if shot["settled"] else "unsettled"
        draw.text((x, y - 20), label, font=tick, fill="#27302f")
        draw.text((x + im.width, y - 20), status, font=tick, anchor="ra", fill="#465350")
        canvas.paste(im, (x, y))
    return canvas


def _load_stage_probe():
    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from prism_lib import stage_probe
    return stage_probe


def _render_story_artifacts(path, storyboard_data, assets_list, out_dir, launch_chromium, vw, vh):
    """Capture stage/*.png, story-contact-sheet.png, reduced-motion.png, and stage-facts.json."""
    from playwright.sync_api import sync_playwright

    stage_probe = _load_stage_probe()
    uri = path.resolve().as_uri()
    with sync_playwright() as pw:
        browser = launch_chromium(pw)
        try:
            live_ctx = browser.new_context(offline=True, service_workers="block", viewport={"width": vw, "height": vh}, device_scale_factor=1,
                                           reduced_motion="no-preference")
            try:
                live_page = live_ctx.new_page()
                live_page.goto(uri, wait_until="load")
                live_page.evaluate("document.fonts.ready")
                stage_facts = stage_probe.capture_stage_for_inspect(
                    live_page, (vw, vh), storyboard_data, out_dir, assets=assets_list,
                )
                stage_facts["transitions"] = stage_probe.capture_transitions_for_inspect(
                    live_page, (vw, vh), storyboard_data, out_dir, assets=assets_list,
                )
            finally:
                live_ctx.close()

            rm_ctx = browser.new_context(offline=True, service_workers="block", viewport={"width": vw, "height": vh}, device_scale_factor=1,
                                         reduced_motion="reduce")
            try:
                rm_page = rm_ctx.new_page()
                rm_page.goto(uri, wait_until="load")
                rm_page.evaluate("document.fonts.ready")
                rm_path = out_dir / "reduced-motion.png"
                rm_page.screenshot(path=str(rm_path), full_page=True, animations="disabled")
            finally:
                rm_ctx.close()
        finally:
            browser.close()

    story_sheet_path = out_dir / "story-contact-sheet.png"
    _make_story_sheet(stage_facts["shots"]).save(story_sheet_path)
    stage_facts["story_contact_sheet"] = str(story_sheet_path.resolve())
    stage_facts["reduced_motion"] = str(rm_path.resolve())
    facts_path = out_dir / "stage-facts.json"
    facts_path.write_text(json.dumps(stage_facts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "story_contact_sheet": str(story_sheet_path.resolve()),
        "stage_dir": str((out_dir / "stage").resolve()),
        "stage_shots": [s["file"] for s in stage_facts["shots"]],
        "transitions_dir": str((out_dir / "transitions").resolve()),
        "transition_strips": [t["file"] for t in stage_facts["transitions"]],
        "reduced_motion": str(rm_path.resolve()),
        "stage_facts": str(facts_path.resolve()),
    }


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()


def snapshot(path, extras):
    # Inspect a dedicated delivery folder. Do not walk a user's full project tree.
    files = {}
    if path.suffix.lower() == ".html":
        if path.parent in (Path.home(),Path(path.anchor)):
            raise ValueError("Stage HTML in a dedicated folder first")
        for f in sorted(path.parent.rglob("*")):
            if f.is_symlink():
                raise ValueError("Bundle files locally instead of symbolic links")
            if f.is_file():
                files[f.relative_to(path.parent).as_posix()] = digest(f)
    else:
        files[path.name] = digest(path)
    return {"files": files, "inputs": {k:digest(Path(v)) for k,v in extras.items()}}


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def validate_reference(mode, reference, entry):
    if mode not in ("replicate", "modify"):
        if reference is not None:
            raise ValueError("--reference/--before requires --mode replicate or modify")
        return
    flag = "--reference" if mode == "replicate" else "--before"
    if not reference or not Path(reference).is_file() or Path(reference).samefile(entry):
        raise ValueError(f"--mode {mode} requires {flag} pointing to a separate reference or before-image file")
    if not Path(reference).stat().st_size:
        raise ValueError(f"{flag} must not be empty")
    if mode == "modify":
        try:
            with Image.open(reference) as before:
                before.verify()
        except (OSError, SyntaxError) as exc:
            raise ValueError("--before must point to a readable before-image") from exc


def check_binding(directory, metadata):
    lock = metadata["x-prism"].get("binding")
    if not lock:
        raise ValueError("Unbound review. Render the final files first")
    validate_reference(lock["mode"], lock["extras"].get("reference"), Path(lock["entry"]))
    actual = snapshot(Path(lock["entry"]), lock["extras"])
    if actual != lock["delivery"]:
        raise ValueError("Delivery changed. Re-render before scoring")
    for name, expected in lock["renders"].items():
        if digest(directory / name) != expected:
            raise ValueError("Render changed. Re-render before scoring")
    binding_id = fingerprint(lock)
    if binding_id != metadata["properties"]["binding_id"]["const"]:
        raise ValueError("Review binding and schema differ. Re-render before scoring")
    return binding_id


def prepare(path, brief, out_dir, launch_chromium, viewports=None, medium=None, storyboard=None, assets=None,
            mode=None, brief_file=None, reference=None):
    path = path.resolve(strict=True)
    validate_reference(mode, reference, path)
    if out_dir is None:
        out_dir = (path.parent.with_name(f"{path.parent.name}-{path.stem}-inspect")
                   if path.suffix.lower() == ".html" else path.parent / "inspect_out")
    out_dir = out_dir.resolve()
    sizes = _normalize_viewports(viewports)
    if len(sizes) > 1:
        raise ValueError("Use a separate inspect directory for each viewport")
    if path.suffix.lower()==".html" and out_dir.is_relative_to(path.parent):
        raise ValueError("Use --out-dir outside the dedicated HTML delivery directory")
    mode = mode or ("deck" if path.suffix.lower()==".pptx" else "launch" if storyboard else "web")
    extras = {k:str(Path(x).resolve(strict=True)) for k,x in
              (("brief",brief_file),("storyboard",storyboard),("assets",assets),("reference",reference)) if x}
    original = snapshot(path, extras)
    word_counts = []
    with tempfile.TemporaryDirectory(prefix="prism-inspect-") as tmp:
        pages = render_pages(path, brief, Path(tmp), launch_chromium, word_counts, viewports=viewports, medium=medium)
    facts = []
    for i, im in enumerate(pages):
        area = im.width * im.height
        dominant = max(n for n, _ in im.getcolors(area))
        facts.append({"page": i+1, "blank_ratio": dominant/area, "word_count": word_counts[i] if word_counts else None})
    sheet = make_sheet(pages)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "contact_sheet.png"
    sheet.save(target)
    sheet_id = hashlib.sha256(target.read_bytes()).hexdigest()
    schema = score_schema(sheet_id, len(pages))
    schema["x-prism"] = {"artifact": path.name, "pages": len(pages), "page_facts": facts}
    for i, page in enumerate(pages,1):
        page.save(out_dir / f"page-{i:03}.png")
    dims = dict(DIMENSIONS, narrative=STORY_NARRATIVE) if storyboard is not None or mode == "launch" else DIMENSIONS
    prompt = [
        "# 五维像素审阅", "", "先看顶部 3s Squint (480px) 三秒，移开视线，写下记住的主角和矛盾。",
        "再做 Brand-Swap Test，设想换成另一行业的名称和主角。如果画面骨架仍然适用，填 brand_swap_passed=false。",
        "用 brand_swap_note 记录依据。", "", f"审阅 contact_sheet.png 的 {len(pages)} 页。每一页单独按 A–H 列、1–6 行定位。",
        "逐项打 0–10 整数分，并记录页码、格子和实际看到的元素。需要返工的格子写具体修改动作。", "",
        *[f"- `{k}`　{v}" for k, v in dims.items()], "",
        "## 审阅口径", "",
        "- 区分两种语言：给用户的对话与选择卡必须零黑话；作品正文要保留专业深度，不能为了好懂把机制和证据删浅。",
        *([] if storyboard is not None else [
            "- `narrative` 的五环读者测试（事件/结论 → 机制 → 证据 → 影响 → 边界/未知项）只适用于 Read / Operate 模式的完整报告："
            "每缺一环在对应页格记一条，缺环越多分越低。封面、单张宣传页等不机械套用五环扣分，只评它承担的那一环是否清楚。"]),
        "- 领域术语旁边有白话释义的不扣分；没有释义、读者必须猜的术语记入 `narrative` 或 `typography` 的证据。",
        "- 标出 `min-height:100vh` 或 `900px` 之类撑出的大片空白页格，以及被分页或截屏切断的 `<figure>` 图表，记入 `finish`。", "",
    ]
    story_extra = None
    if storyboard is not None:
        sb_data = json.loads(Path(storyboard).read_text(encoding="utf-8-sig"))
        assets_list = None
        if assets is not None:
            raw_assets = json.loads(Path(assets).read_text(encoding="utf-8-sig"))
            assets_list = raw_assets.get("assets") if isinstance(raw_assets, dict) else raw_assets
        vp_list = _normalize_viewports(viewports)
        vw, vh = vp_list[0] if vp_list else (1440, 900)
        story_extra = _render_story_artifacts(path, sb_data, assets_list, out_dir, launch_chromium, vw, vh)
        prompt += [
            "## C 轨道分镜附加审阅", "",
            "- 结合 `story-contact-sheet.png`、`stage/*.png`、`transitions/*.png` 与 `reduced-motion.png` 逐幕评估，不得仅凭首屏打分。",
            "- 本轨道不套用研报五环读者测试；`narrative` 只评幕序推进与跨幕衔接。",
            "- Hook：首帧是否三秒识别产品与品牌个性？",
            "- Narrative：每幕是否改变观众认知？",
            "- 跨幕转场是否有连续衔接与巧思？逐张看 `transitions/*.png` 胶片条：边界处留下了什么锚点（carrier）、离开什么、进来什么；"
            "前后两帧瞬间整屏互换、没有任何交叠帧的记为开关式硬切。",
            "- 结尾是否回收开头建立的对象？对照首幕与末幕，开头建立的字标、产品或物件是否在收尾被召回并完成意义。",
            "- Typography：字体是否参与构图，而非浮在素材上的通用网页文字？",
            "- Contrast：暗场层次、高光与文字经过的明暗区域是否受控？",
            "- Finish：素材是否像同一影棚拍摄，转场是否保持空间与材质连续？", "",
            "## 乔布斯三问（原创叙事建议）", "",
            "不采用一票否决。任一答“否”时记录可见问题与改法，按约定的验收条件决定是否禁止 ship。",
            "不使用“非发布类话题黑底面积 >50% 打回”规则，逐处核对对比度和题材适配。",
            "记录适用问题的页格与理由。记忆与操作效果需要实测。",
            "1. 换品测试。遮掉 Logo，再换个产品，能否指出只有原产品才说得通的细节？换品后创意仍成立则打回，填 brand_swap_passed=false。",
            "2. 十分钟记忆 / 截屏冲动。只截王牌一屏，能否单独成立，让人想保存，十分钟后还能复述体验主张？",
            "3. 减法测试。删掉核心创意，保留相同事实与功能，理解或操作体验是否明显变差？指出具体损失。", "",
            "逐处核对材质、主角和文字在明暗区域的辨识度，按用户目标评估，不按背景色面积裁决。",
            "需要修改时按下方规则选 rebuild 或 fix，写出具体改法。", "",
        ]
    if mode in ("replicate","modify"):
        purpose = ("对照冻结参考的同尺寸同状态，记录基线、轮廓、材质、层级与交互偏差。"
                   if mode=="replicate" else "对照改前同状态，逐处核对要求的改动与保护区域，记录意外变化。")
        prompt = ["# 保真审阅", purpose, "逐页依据原尺寸图记录 A–H 列、1–6 行位置与可见证据。",
                  "保留原稿识别特征，不执行换牌测试。hook 核对主角，narrative 核对顺序与状态，"
                  "typography 核对排版，contrast 核对明暗，finish 核对细节。明确偏差未修复不能通过。"]
    if brief:
        prompt += ["## 读者任务", "", *(f"- {brief['reader'][k]}" for k in ("action", "success", "decision_basis")), ""]
    prompt += ["## 交回评分", "", f"把 scores.json 与本图放在同一目录，sheet_id 填 `{sheet_id}`。",
               '填写 reviewer（制作者填 "self"，独立盲审者填 "blind"）、round（1 或 2）及五项 dimensions。',
               '单项格式为 `{"score":8,"evidence":[{"page":1,"cell":"B2","observation":"可定位的观察","action":"具体改法"}]}`。',
               "在 preserve 填写 1–2 个必须保留的具体长处，写明所在页与做法。disposition 四选一。",
               "ship 需总分至少 42 且通过换牌测试。fix 按页码和格子列出改法，保留已锁定的长处。",
               "总分低于 30 或换牌失败选 rebuild，重搭材料关系与构图。截图缺失或失真选 recapture，重截后使用同一轮次。",
               "运行 prism.py inspect --scores scores.json。在同一目录重渲修改后的作品。第二轮仍需返工时交人工裁定。自评达到门槛仍需独立审阅。", ""]
    prompt += ["独立盲审明确确认最终通过时才填 final_independent_pass=true。原创审阅同时明确填写 brand_swap_passed。"]
    if mode in ("replicate","modify"):
        prompt = [line.replace("且通过换牌测试","且符合目标约束").replace("或换牌失败","")
                  .replace("重搭材料关系与构图","仅在授权范围内修正") for line in prompt]
    if snapshot(path, extras) != original:
        raise ValueError("Delivery changed while rendering")
    renders = [target, *(out_dir / f"page-{i:03}.png" for i in range(1,len(pages)+1))]
    if story_extra:
        renders.extend(Path(item) for item in [story_extra["story_contact_sheet"], story_extra["stage_facts"],
                       story_extra["reduced_motion"], *story_extra["stage_shots"], *story_extra["transition_strips"]])
    lock = dict(entry=str(path), delivery=original, extras=extras, mode=mode, medium=medium,
                viewports=sizes, dimensions=[list(page.size) for page in pages],
                renders={f.resolve().relative_to(out_dir).as_posix():digest(f) for f in renders})
    binding_id = fingerprint(lock)
    schema["x-prism"]["binding"] = lock
    schema["required"].append("binding_id")
    schema["properties"]["binding_id"] = {"const":binding_id}
    (out_dir / "scores.schema.json").write_text(json.dumps(schema, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    prompt += [f"本次评分必须附 binding_id 字段，值为 {binding_id}。先看原尺寸 page-*.png。"
               "独立性需另有评审记录。机器只能检查文件一致性。"]
    for name in ("review_prompt.md", "inspect_prompt.md"):
        (out_dir / name).write_text("\n".join(prompt), encoding="utf-8")
    result = {"binding_id":binding_id, "mode":mode, "visual":"UNAVAILABLE", "pages": len(pages), "page_facts": facts, "sheet_id": sheet_id, **{k: str((out_dir / name).resolve()) for k, name in (
        ("contact_sheet", "contact_sheet.png"), ("prompt", "review_prompt.md"), ("schema", "scores.schema.json"))}}
    if story_extra:
        result.update(story_extra)
    return result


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
        binding_id = check_binding(directory, metadata)
        schema["properties"]["binding_id"] = {"const":binding_id}
        schema["required"].append("binding_id")
        mode = metadata["x-prism"]["binding"]["mode"]
        artifact = metadata["x-prism"]["artifact"]
    else:
        raise ValueError("Missing scores.schema.json. Unbound scores cannot certify a delivery")
    error = next(Draft202012Validator(schema).iter_errors(doc), None)
    if error:
        raise ValueError(f"{error.json_path}: {error.message}")
    reviewer, current = doc["reviewer"], doc["round"]
    dimensions = doc["dimensions"]
    total = sum(d["score"] for d in dimensions.values())
    if doc.get("total", total) != total:
        raise ValueError("total must equal the five dimension scores")
    disposition = doc["disposition"]
    base = {"binding_id":binding_id, "mode":mode, "reviewer": reviewer, "round": current, "total": total, "sheet_verified": bound,
            "preserve": doc["preserve"], "brand_swap_passed": doc.get("brand_swap_passed")}
    if "brand_swap_note" in doc:
        base["brand_swap_note"] = doc["brand_swap_note"]
    if disposition == "recapture" and doc.get("final_independent_pass"):
        raise ValueError("Recapture cannot be an independent pass")
    if disposition == "recapture":
        return {**base, "disposition": disposition, "status": "recapture", "round_consumed": False,
                "final_independent_pass": False, "next_round": current, "rework_checklist": [],
                "directive": "Recapture the artifact, then review the new sheet in this same round."}
    directive = None
    fidelity = mode in ("replicate","modify")
    if not fidelity and disposition == "ship" and "brand_swap_passed" not in doc:
        raise ValueError("Original work requires an explicit brand_swap_passed decision to ship")
    swap_failed = not fidelity and doc.get("brand_swap_passed") is False
    if disposition == "rebuild" or total < 30 or swap_failed:
        disposition = "rebuild"
        trigger = "Brand-Swap Test failed" if swap_failed else (
            "Score below 30/50" if total < 30 else "Reviewer requested a rebuild")
        directive = f"{trigger}. Rebuild the layout skeleton around this material and its reader; keep the preserve list."
    elif disposition == "ship" and total < 42:
        disposition = "fix"
        directive = "Ship requires at least 42/50. Revise the cited cells while protecting the preserve list."
    if fidelity and disposition == "rebuild":
        directive = "Protect the frozen reference and scope. Escalate changes outside the requested area."
    independent = (reviewer == "blind" and disposition == "ship" and doc.get("final_independent_pass", False)
                   and (fidelity or doc.get("brand_swap_passed") is True))
    base["independence_verified_by_tool"] = False
    if doc.get("final_independent_pass") and not independent:
        raise ValueError("Check reviewer, ship decision, threshold and applicable originality criterion.")
    checklist = []
    if disposition == "fix":
        for key, dimension in dimensions.items():
            for point in dimension["evidence"]:
                if point.get("action", "").strip():
                    checklist.append({"dimension": key, **point})
                elif dimension["score"] < 9:
                    raise ValueError(f"{key} {point['cell']}: supply a rework action for this observation")
        if not checklist:
            raise ValueError("fix disposition requires at least one rework action")
        checklist.sort(key=lambda p: (p["page"], p["cell"][1], p["cell"][0], p["dimension"]))
    groups = {}
    for point in checklist:
        cells = groups.setdefault(point["page"], {})
        cells.setdefault(point["cell"], []).append({k: point[k] for k in ("dimension", "observation", "action")})
    receipt = hashlib.sha256(json.dumps(doc, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    # Scores can be resubmitted. Two simultaneous reviewers cannot consume the same slot twice.
    db = sqlite3.connect(directory / ".prism-review.sqlite3", isolation_level=None)
    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS reviews
            (artifact TEXT, round INTEGER, reviewer TEXT, sheet TEXT, receipt TEXT, total INTEGER, disposition TEXT,
             PRIMARY KEY (artifact, round, reviewer))""")
        if "disposition" not in {row[1] for row in db.execute("PRAGMA table_info(reviews)")}:
            db.execute("ALTER TABLE reviews ADD COLUMN disposition TEXT")
            db.execute("UPDATE reviews SET disposition = CASE WHEN total < 42 THEN 'fix' ELSE 'ship' END")
        previous = db.execute("SELECT round, reviewer, sheet, receipt, disposition FROM reviews WHERE artifact=?", (artifact,)).fetchall()
        slot = next((row for row in previous if row[:2] == (current, reviewer)), None)
        if slot and slot[3] != receipt:
            raise ValueError("This reviewer already submitted this round. Keep the receipt and use the next rework round.")
        if not slot:
            if any(r[0] > current for r in previous):
                raise ValueError("That review round has closed.")
            if current == 2:
                failures = [r for r in previous if r[0] == 1 and r[4] in ("fix", "rebuild")]
                if not failures:
                    raise ValueError("Round 2 requires a first-round fix or rebuild in the same directory.")
                if bound and any(r[2] == sheet_id for r in failures):
                    raise ValueError("Render the revised artifact before scoring round 2.")
            db.execute("INSERT INTO reviews VALUES (?,?,?,?,?,?,?)",
                       (artifact, current, reviewer, doc.get("sheet_id"), receipt, total, disposition))
        db.commit()
    finally:
        db.close()
    if disposition == "ship":
        status = "independent_pass" if independent else "awaiting_blind_review"
    else:
        status = ("rebuild" if disposition == "rebuild" else "rework") if current == 1 else "needs_human_review"
    return {**base, "disposition": disposition, "directive": directive, "round_consumed": True,
            "final_independent_pass": independent, "status": status,
            "next_round": 2 if status in ("rework", "rebuild") else None, "rework_checklist": checklist,
            "rework_by_page": [{"page": page, "cells": cells} for page, cells in groups.items()]}
