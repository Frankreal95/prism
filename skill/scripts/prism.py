#!/usr/bin/env python3
"""Inspect editable presentations and rendered HTML. All CLI output is UTF-8 JSON."""
import argparse
import colorsys
import json
import math
import re
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from io import BytesIO
from itertools import zip_longest
from pathlib import Path
from zipfile import BadZipFile, ZipFile

try:
    import yaml
except ImportError:  # Only branded queries need PyYAML.
    yaml = None

ROOT = Path(__file__).resolve().parents[1]
# Snapshot the small local catalog once. Ranking never touches disk or a browser.
CATALOG = {p.stem: p.read_text(encoding="utf-8") for p in (ROOT / "cards").glob("*.jsonl")}
BRANDS = {p.stem: p.read_text(encoding="utf-8") for p in (ROOT / "brands").glob("*.yaml")}
CJK = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af\U00020000-\U000323af]")
METRIC = re.compile(r"(?<![\d.])(?:[$€£¥￥]\s*)?[+−-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
                    r"(?:[ \t]*(?:%|％|bps\b|pp\b|倍|[万亿]元?|元|USD\b|million\b|billion\b|[KMB]\b))?", re.I)
PERIOD = re.compile(r"(?:FY\s*)?(?:19|20)\d{2}(?:\s*[-/]?\s*Q[1-4]|年(?:第?[一二三四1-4]季度)?)?|Q[1-4](?:\s+(?:19|20)\d{2})?", re.I)
QUALIFIER = re.compile(r"\([^()]+\)|（[^（）]+）|(?:excluding|including|subject to|仅限|不含|截至)\s*[^.;。；]*", re.I)

def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)

@lru_cache
def brand_rules(name):
    if name not in BRANDS:
        raise ValueError(f"Unknown brand: {name}")
    if yaml is None:
        raise ImportError("--brand requires PyYAML")
    modes = yaml.safe_load(BRANDS[name])["modes"]
    mode, rules = next(iter(modes.items()))
    return {"id": name, "mode": mode, **{k: rules[k] for k in ("palette", "accent_budget", "hard_prohibitions")}}

@lru_cache
def cards(key):
    return [json.loads(line) for line in CATALOG[key].splitlines() if line.strip()]

def lookup(surface, intent="", flags="", brand=None):
    tokens = lambda s: set(re.findall(r"[\w]+", s.casefold()))
    flags = set(re.split(r"[,\s]+", flags.casefold()))
    excluded = {"has_" + f[3:] for f in flags if f.startswith("no_")}
    if flags & {"two_periods_only", "no_drivers"}:
        excluded.add("has_additive_drivers")
    if "two_periods_only" in flags:
        excluded.add("has_time_series_4plus")
    eligible = [c for c in cards({"ppt": "deck-lenses", "html": "html-lenses"}[surface])
                if excluded.isdisjoint(c["applicable_when"])]
    query = tokens(intent)
    eligible.sort(key=lambda c: len(query & tokens(" ".join((c["id"], c["rhetorical_intent"], c["title"])))), reverse=True)
    return {"lenses": [{k: c[k] for k in ("id", "when_not_to_use", "creative_springboard")} for c in eligible[:3]],
            "brand_rules": brand_rules(brand) if brand else None}

def contrast_issue(text, fg, bg, size_px):
    def luminance(color):
        rgb = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
        return sum(w * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4)
                   for w, v in zip((.2126, .7152, .0722), rgb))
    dark, light = sorted((luminance(fg), luminance(bg)))
    ratio, floor = (light + .05) / (dark + .05), 3 if size_px >= 24 else 4.5
    if ratio < floor:
        return dict(text=text[:100], foreground=fg, background=bg, ratio=round(ratio, 3), minimum=floor)

def area_stats(counts):
    total = sum(counts.values())
    shares = {k: round(v / total, 6) for k, v in counts.most_common()} if total else {}
    accent = sum(v for k, v in counts.items() if max(bytes.fromhex(k[1:])) - min(bytes.fromhex(k[1:])) >= 32)
    return dict(ui_color_shares=shares, ui_accent_share=round(accent / total, 6) if total else 0,
                neutral_share=round(1 - accent / total, 6) if total else 0)

def facts_from(lines, slide=None):
    result = []
    for text in dict.fromkeys(filter(None, lines)):
        matches = METRIC.findall(text)
        if matches:
            units = dict.fromkeys(u for n in matches for u in re.findall(r"[^\d\s.,+−-]+", n))
            result.append(dict(id=f"s{slide or 0}-f{len(result)+1}", text=text, unit=" ".join(units),
                               period=" ".join(PERIOD.findall(text)), qualifier=" ".join(QUALIFIER.findall(text)), source_slide=slide))
    return result

def first(node, path):
    hits = node.xpath(path) if node is not None else []
    return hits[0] if hits else None

def raster_fill(element, path, part):
    """Prefer an embedded SVG over its legacy PNG fallback."""
    if element.xpath(path+"//*[local-name()='svgBlip']"):
        return False
    return any(part.related_part(rid).content_type not in ("image/svg+xml", "image/x-emf", "image/x-wmf")
               for rid in element.xpath(path+"/a:blip/@r:embed"))

def color(node, palette, default):
    if node is None:
        return default
    child = next((c for c in node if c.tag.rsplit("}", 1)[-1] in ("srgbClr", "schemeClr", "sysClr")), None)
    if child is None:
        return default
    key = child.get("lastClr") or child.get("val")
    value = palette.get(key, key)
    if not re.fullmatch("[a-fA-F0-9]{6}", value):
        return default
    h, lum, sat = colorsys.rgb_to_hls(*(v / 255 for v in bytes.fromhex(value)))
    for transform in child:
        kind = transform.tag.split("}")[-1]
        if kind in ("lumMod", "lumOff", "tint", "shade"):
            n = int(transform.get("val")) / 100000
            lum = {"lumMod": lum*n, "lumOff": lum+n, "tint": lum+(1-lum)*n, "shade": lum*n}[kind]
    return "#" + bytes(round(v*255) for v in colorsys.hls_to_rgb(h, min(1, max(0, lum)), sat)).hex().upper()

def deck(path, visible_only=False):
    from PIL import Image, ImageDraw
    from pptx import Presentation
    from pptx.oxml import parse_xml
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.enum.shapes import MSO_SHAPE_TYPE as ST
    slides, topics = [], defaultdict(list)
    with ZipFile(path) as package:
        media = sorted("/"+i.filename for i in package.infolist() if i.filename.startswith("ppt/media/") and not i.is_dir())
    presentation = Presentation(path)
    width, height = presentation.slide_width, presentation.slide_height
    all_colors, violations, geometry, sizes = Counter(), [], [], []
    borders = rasters = 0
    for index, slide in enumerate(presentation.slides, 1):
        layout, master = slide.slide_layout, slide.slide_layout.slide_master
        theme = parse_xml(master.part.part_related_by(RT.THEME).blob)
        scheme = first(theme, ".//a:clrScheme")
        palette = {x.tag.split("}")[-1]: x[0].get("lastClr") or x[0].get("val") for x in scheme}
        for owner, expr in ((master, "./p:clrMap"), (layout, ".//a:overrideClrMapping"), (slide, ".//a:overrideClrMapping")):
            mapping = first(owner._element, expr)
            if mapping is not None:
                palette.update({k: palette[v] for k, v in mapping.attrib.items() if v in palette})
        bg, image_bg = "#FFFFFF", False
        for owner in (master, layout, slide):
            bg = color(first(owner._element, "./p:cSld/p:bg/p:bgPr/a:solidFill|./p:cSld/p:bg/p:bgRef"), palette, bg)
            if owner._element.xpath("./p:cSld/p:bg"):
                image_bg = raster_fill(owner._element, "./p:cSld/p:bg/p:bgPr/a:blipFill", owner.part)
        if image_bg:
            rasters += 1
            geometry.append([f"{index}/background", "full_slide_raster"])
        canvas = Image.new("RGB", (400, max(1, round(400*height/width))), bg)
        occupied = Image.new("1", canvas.size)
        runs, tables, charts, paragraphs, slide_sizes = [], [], [], [], []
        fills, fonts, counts = Counter(), Counter(), Counter()
        title_shape = slide.shapes.title
        title = title_shape.text if title_shape is not None else ""
        def visit(shapes, project=lambda x, y: (x, y)):
            nonlocal borders, rasters
            for shape in shapes:
                counts["shapes"] += 1
                if visible_only and shape._element.xpath("./*/p:cNvPr[@hidden='1' or @hidden='true']"):
                    continue
                left, top, width_emu, height_emu = shape.left, shape.top, shape.width, shape.height
                angle = math.radians(shape.rotation)
                cos, sin = math.cos(angle), math.sin(angle)
                def point(u, v):
                    dx, dy = u-width_emu/2, v-height_emu/2
                    return project(left+width_emu/2+dx*cos-dy*sin, top+height_emu/2+dx*sin+dy*cos)
                if shape.shape_type == ST.GROUP:
                    xf = shape._element.grpSpPr.xfrm
                    def group_point(u, v):
                        u = (u-xf.chOff.x)*width_emu/(xf.chExt.cx or 1)
                        v = (v-xf.chOff.y)*height_emu/(xf.chExt.cy or 1)
                        return point(width_emu-u if xf.flipH else u, height_emu-v if xf.flipV else v)
                    visit(shape.shapes, group_point)
                    continue
                xs, ys = zip(*(point(u, v) for u in (0, width_emu) for v in (0, height_emu)))
                x, y, w, h = min(xs), min(ys), max(xs)-min(xs), max(ys)-min(ys)
                label = f"{index}/{shape.name}"
                tol = 25400  # 2 pt in English Metric Units
                if min(x, y) < -tol or x+w > width+tol or y+h > height+tol:
                    geometry.append([label, "out_of_bounds"])
                props = shape._element
                fill = None if props.xpath("./p:spPr/a:noFill") else color(first(props, "./p:spPr/a:solidFill|./p:style/a:fillRef"), palette, None)
                picture = shape.shape_type == ST.PICTURE or bool(props.xpath("./p:blipFill/a:blip|./p:spPr/a:blipFill/a:blip"))
                box = [round(x/width*canvas.width), round(y/height*canvas.height),
                       round((x+w)/width*canvas.width)-1, round((y+h)/height*canvas.height)-1]
                if box[2] >= box[0] and box[3] >= box[1]:
                    ImageDraw.Draw(occupied).rectangle(box, fill=1)
                    if fill or picture:
                        ImageDraw.Draw(canvas).rectangle(box, fill=fill or bg)
                if fill:
                    fills[fill] += 1
                borders += int(bool(props.xpath("./p:spPr/a:ln[not(a:noFill)]")))
                if picture:
                    counts["images"] += 1
                    if (x <= tol and y <= tol and x+w >= width-tol and y+h >= height-tol
                            and any(raster_fill(props, path, slide.part) for path in ("./p:blipFill", "./p:spPr/a:blipFill"))):
                        rasters += 1
                        geometry.append([label, "full_slide_raster"])
                elif shape.has_table or shape.has_chart or shape.has_text_frame or shape.shape_type in (ST.LINE, ST.FREEFORM):
                    counts["native_shapes"] += int(not (shape.has_table or shape.has_chart))
                frames = [(shape.text_frame, fill or bg)] if shape.has_text_frame else []
                if shape.has_table:
                    tables.append([[c.text for c in row.cells] for row in shape.table.rows])
                    frames += [(c.text_frame, color(first(c._tc, "./a:tcPr/a:solidFill"), palette, fill or bg))
                               for c in shape.table.iter_cells() if not c.is_spanned]
                if shape.has_chart:
                    series = []
                    for s in shape.chart._chartSpace.xpath(".//c:ser"):
                        def values(expr):
                            points = {int(n.getparent().get("idx")): n.text for n in s.xpath(expr)}
                            return [points.get(i) for i in range(max(points, default=-1)+1)]
                        series.append(dict(name="".join(s.xpath("./c:tx//c:v/text()")), categories=values("./c:cat//c:pt/c:v"),
                                           values=values("./c:val//c:pt/c:v|./c:yVal//c:pt/c:v"), x_values=values("./c:xVal//c:pt/c:v")))
                    charts.append(series)
                for frame, back in frames:
                    for p in frame.paragraphs:
                        if not shape.has_table:
                            paragraphs.append(p.text)
                        level = f"a:lvl{p.level+1}pPr/a:defRPr"
                        role = "title" if shape == title_shape else "body" if shape.is_placeholder else "other"
                        base = layout.placeholders.get(idx=shape.placeholder_format.idx) if shape.is_placeholder else None
                        styles = [first(p._p, "./a:pPr/a:defRPr"), first(frame._txBody, "./a:lstStyle/"+level),
                                  first(base._element, "./p:txBody/a:lstStyle/"+level) if base is not None else None,
                                  first(master._element, "./p:txStyles/p:"+role+"Style/"+level)]
                        for run in p.runs:
                            if not run.text.strip():
                                continue
                            chain = [n for n in [first(run._r, "./a:rPr"), *styles] if n is not None]
                            fg = color(first(props, "./p:style/a:fontRef"), palette, "#"+palette.get("tx1", "000000"))
                            for n in reversed(chain):
                                fg = color(first(n, "./a:solidFill"), palette, fg)
                            size = next((int(n.get("sz"))/100 for n in chain if n.get("sz")), 18)
                            ea = next((v for n in chain for v in n.xpath("./a:ea/@typeface") if v.strip()), None)
                            if ea in ("+mn-ea", "+mj-ea"):
                                family = "minorFont" if ea == "+mn-ea" else "majorFont"
                                ea = next((v for v in theme.xpath(f".//a:{family}/a:ea/@typeface") if v.strip()), None)
                            if CJK.search(run.text) and not ea:
                                geometry.append([label, "missing_east_asian_font", run.text[:80]])
                            issue = contrast_issue(run.text, fg, back, size*4/3)
                            if issue:
                                violations.append(dict(location=label, **issue))
                            slide_sizes.append(size)
                            fonts[fg] += len(run.text)
                            runs.append(dict(text=run.text, font_pt=size, color=fg, east_asian_font=ea))
        visit(slide.shapes)
        notes = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
        notes = notes.text if notes is not None else ""
        embedded = sorted({str(r.target_part.partname) for r in slide.part.rels.values()
                           if not r.is_external and "/media/" in str(r.target_part.partname)})
        title = title or next((s for s in paragraphs if s.strip()), "")
        if title:
            topics[" ".join(title.casefold().split())].append(index)
        chart_text = [" | ".join(filter(None, (s["name"], category, value))) for group in charts for s in group
                      for category, value in zip_longest(s["categories"] or s["x_values"], s["values"])]
        lines = paragraphs + [" | ".join(row) for table in tables for row in table] + chart_text
        slides.append(dict(slide=index, title=title, text_runs=runs, tables=tables, charts=charts, notes=notes, media=embedded,
                           fact_tuples=facts_from(lines+notes.splitlines(), index), text="\n".join(lines), shape_count=counts["shapes"],
                           native_shapes=counts["native_shapes"], native_tables=len(tables), native_charts=len(charts),
                           media_images=counts["images"], background_fill=bg, whitespace_estimate=round(occupied.histogram()[0]/(canvas.width*canvas.height), 4),
                           dominant_fills=dict(fills.most_common(8)), dominant_font_colors=dict(fonts.most_common(8)),
                           missing_ea=[g[0] for g in geometry if g[0].startswith(f"{index}/") and g[1]=="missing_east_asian_font"]))
        sizes.extend(slide_sizes)
        all_colors.update({"#"+bytes(rgb).hex().upper(): n for n, rgb in canvas.getcolors(canvas.width*canvas.height)})
    return dict(slides=slides, duplicate_topics={k:v for k,v in topics.items() if len(v)>1}, media=media,
                unparsed_media_count=len(media), geometry=geometry, contrast=violations, full_slide_rasters=rasters,
                telemetry={**area_stats(all_colors), "bordered_container_count": borders}, sizes=sizes)

# DOM text ranges avoid reporting parent/child boxes or adjacent inline spans as collisions.
DOM_SCAN = r"""() => {
  const visible = e => e.checkVisibility({opacityProperty:true, visibilityProperty:true});
  const style = e => getComputedStyle(e), walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const canvas = document.createElement('canvas').getContext('2d', {willReadFrequently:true});
  const colors = new Map(), margins = new Set(), rects = [], runs = [], lines=[];
  let lastBlock;
  function rgba(value) {
    if (!colors.has(value)) {
      canvas.clearRect(0,0,1,1); canvas.fillStyle=value; canvas.fillRect(0,0,1,1);
      colors.set(value, [...canvas.getImageData(0,0,1,1).data]);
    }
    return colors.get(value);
  }
  const hex = rgb => '#'+rgb.map(v=>Math.round(v).toString(16).padStart(2,'0')).join('').toUpperCase();
  function painted(e, front) {
    let alpha=front[3]/255, rgb=front.slice(0,3).map(v=>v*alpha);
    for (let p=e;p;p=p.parentElement) {
      const css=style(p), back=rgba(css.backgroundColor), behind=(1-alpha)*back[3]/255;
      rgb=rgb.map((v,i)=>(v+back[i]*behind)*css.opacity);
      alpha=(alpha+behind)*css.opacity;
    }
    return hex(rgb.map(v=>v+255*(1-alpha)));
  }
  let node;
  while (node=walker.nextNode()) {
    const e=node.parentElement, text=node.textContent.trim();
    if (e.closest('svg,script,style,template') || !visible(e)) continue;
    const range=document.createRange(); range.selectNodeContents(node);
    const boxes=[...range.getClientRects()].filter(r=>r.width>0 && r.height>0);
    if (!boxes.length) continue;
    let block=e;
    while (block.parentElement && ['inline','contents'].includes(style(block).display)) block=block.parentElement;
    if (block!==lastBlock) lines.push('');
    lastBlock=block; lines[lines.length-1]+=node.textContent;
    if (!text) continue;
    const css=style(e);
    runs.push({text,fg:painted(e,rgba(css.color)),bg:painted(e,[0,0,0,0]),size:parseFloat(css.fontSize)});
    for (let p=e;p;p=p.parentElement) {
      const s=style(p);
      if ([s.marginTop,s.marginLeft,s.marginBottom,s.marginRight].some(v=>parseFloat(v)<0)) margins.add(p);
    }
    for (const r of boxes) rects.push({r,e,text});
  }
  const overlaps=[]; rects.sort((a,b)=>a.r.top-b.r.top);
  for (let i=0;i<rects.length;i++) {
    const a=rects[i];
    for (let j=i+1;j<rects.length && rects[j].r.top<a.r.bottom-2;j++) {
      const b=rects[j], dx=Math.min(a.r.right,b.r.right)-Math.max(a.r.left,b.r.left);
      if (a.e!==b.e && dx>2) overlaps.push([a.text.slice(0,60),b.text.slice(0,60)]);
    }
  }
  const items = sel => [...document.querySelectorAll(sel)].filter(visible).map(e=>e.innerText);
  const borders=[...document.body.querySelectorAll('*')].filter(e=>visible(e) && !e.closest('svg,img') &&
    ['Top','Right','Bottom','Left'].some(side=>parseFloat(style(e)['border'+side+'Width'])>0)).length;
  return {runs, lines:lines.map(s=>s.replace(/\s+/g,' ').trim()).filter(Boolean),
    headings:items('h1,h2,h3,h4,h5,h6'), bullets:items('li'), overlaps,
    negative_margins:[...margins].map(e=>e.id||e.tagName), bordered_container_count:borders,
    scrollWidth:Math.max(document.body.scrollWidth,document.documentElement.scrollWidth),innerWidth};
}"""

CONTROL = 'button,[role="tab"],details summary,input[type="range"],[data-interactive]'
# A snapshot includes only rendered elements. Focus, polling hidden metadata and CSS
# hover effects cannot make an inert button pass.
SNAPSHOT = """() => JSON.stringify([...document.body.querySelectorAll('*'),document.body]
  .filter(e=>e.checkVisibility({opacityProperty:true,visibilityProperty:true}))
  .map(e=>[e.tagName,[...e.attributes].map(a=>[a.name,a.value]),
    [...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join('')]))"""

def test_controls(page):
    from playwright.sync_api import Error as BrowserError, TimeoutError as BrowserTimeout
    meta = page.evaluate(f"""() => {{
      const nodes = [...document.querySelectorAll({json.dumps(CONTROL)})];
      const gsel = '[role="tablist"],[data-interactive],[role="group"],[role="radiogroup"],nav,.lang-picker,.country-bar,.tab-bar';
      const groups = new Map();
      nodes.forEach((e, idx) => {{
        if (!e.checkVisibility({{opacityProperty:true,visibilityProperty:true}}) || e.disabled) return;
        const g = e.closest(gsel) || (e.parentElement && e.parentElement.querySelectorAll(':scope > button, :scope > [role="tab"]').length >= 2 ? e.parentElement : null);
        const key = g ? 'group-' + (g.id || [...document.querySelectorAll(gsel)].indexOf(g) + ':' + g.tagName + ':' + g.className) : 'control-' + idx;
        const active = e.classList.contains('active') || e.getAttribute('aria-pressed') === 'true' || e.getAttribute('aria-selected') === 'true';
        const sig = [e.tagName, e.id || '', (e.innerText || '').trim().slice(0, 32), active ? 1 : 0, idx];
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push({{ idx, active, isRange: e.matches('input[type=range]'), text: sig[2] }});
      }});
      return [...groups.entries()].slice(0, 12);
    }}""")
    dead = []
    for group, items in meta:
        items_sorted = sorted(items, key=lambda x: (1 if x["active"] else 0, x["idx"]))
        for item in items_sorted[:4]:
            before = page.evaluate(SNAPSHOT)
            loc = page.locator(CONTROL).nth(item["idx"])
            try:
                if item["isRange"]:
                    loc.press("End" if loc.evaluate("e=>+e.value < +(e.max||100)") else "Home")
                else:
                    loc.click(timeout=1200)
                page.wait_for_function(f"before=>({SNAPSHOT})()!==before", arg=before, timeout=750)
                break
            except (BrowserTimeout, BrowserError):
                if page.evaluate(SNAPSHOT) != before:
                    break
                continue
        else:
            dead.append(group)
    return dict(control_groups=len(meta), dead_controls=len(dead), dead_groups=dead)

def html(path, action):
    from playwright.sync_api import sync_playwright, Error
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Error as exc:
            if sys.platform != "darwin" or "bootstrap_check_in" not in str(exc):
                raise
            browser = pw.chromium.launch(args=["--single-process", "--no-zygote", "--in-process-gpu"])
        try:
            page = browser.new_page(viewport={"width":1440, "height":900}, device_scale_factor=1)
            page.goto(path.resolve().as_uri(), wait_until="load")
            page.evaluate("document.fonts.ready")
            data = page.evaluate(DOM_SCAN)
            if action != "extract-ir":
                from PIL import Image
                mask = page.add_style_tag(content="""img,svg,svg *{visibility:hidden!important}
                    *,*::before,*::after{-webkit-text-fill-color:transparent!important;text-shadow:none!important;
                    caret-color:transparent!important}""")
                png = page.screenshot(omit_background=True, animations="disabled")
                mask.evaluate("e=>e.remove()")
                with Image.open(BytesIO(png)) as im:
                    pixels = im.convert("RGBA").getcolors(im.width * im.height)
                colors = Counter()
                for count, (r,g,b,a) in pixels:
                    if a:
                        rgb = bytes(round(v*a/255+255-a) for v in (r,g,b))
                        colors["#"+rgb.hex().upper()] += count
                data.update(area_stats(colors))
            if action == "verify":
                data.update(test_controls(page))
            return data
        finally:
            browser.close()

def document_ir(lines, headings, bullets):
    return dict(headings=headings, bullet_points=bullets, metric_tokens=METRIC.findall("\n".join(lines)), fact_tuples=facts_from(lines))

def extract_ir(path):
    path = Path(path)
    if path.suffix.lower() == ".pptx":
        data = deck(path)
        return {**{k:data[k] for k in ("slides","media","unparsed_media_count","duplicate_topics")},
                "fact_tuples":[f for s in data["slides"] for f in s["fact_tuples"]]}
    if path.suffix.lower() == ".html":
        data = html(path, "extract-ir")
        return document_ir(data["lines"], data["headings"], data["bullets"])
    if path.suffix.lower() not in (".md", ".txt"):
        raise ValueError("extract-ir accepts .pptx, .html, .md or .txt")
    source = path.read_text(encoding="utf-8-sig")
    headings = re.findall(r"^#{1,6}[ \t]+(.+)|^([^\n]+)\n(?:=+|-{3,})[ \t]*$", source, re.M)
    headings = [atx or setext for atx, setext in headings]
    if path.suffix.lower() == ".txt" and not headings:
        headings = [s.strip().rstrip(":：") for s in source.splitlines() if s.strip().endswith((":", "："))]
    bullets = re.findall(r"^\s*(?:[-*+•]|\d+[.)])[ \t]+(.+)", source, re.M)
    return document_ir([re.sub(r"^(?:#{1,6}|[-*+•]|\d+[.)])\s+", "", s.strip()) for s in source.splitlines()], headings, bullets)

def deconstruct(path):
    path = Path(path)
    if path.is_dir():
        read = lambda name: (path / name).read_text(encoding="utf-8-sig")
        return dict(manifest=json.loads(read("manifest.json")), tokens_css=read("tokens.css"), design_summary=read("DESIGN.md").strip()[:1600])
    if path.suffix.lower() == ".pptx":
        keys = ("slide","shape_count","native_shapes","native_tables","native_charts","media_images","whitespace_estimate",
                "background_fill","dominant_fills","dominant_font_colors","missing_ea")
        return {"slides":[{k:s[k] for k in keys} for s in deck(path)["slides"]]}
    if path.suffix.lower() != ".html":
        raise ValueError("deconstruct accepts a design-system directory, .pptx or .html")
    data = html(path, "deconstruct")
    data["ui_color_shares"] = dict(list(data["ui_color_shares"].items())[:32])
    keys = ("ui_color_shares","ui_accent_share","neutral_share","scrollWidth","innerWidth","bordered_container_count")
    return {**{k:data[k] for k in keys}, "font_sizes_px":sorted({r["size"] for r in data["runs"]})}

def coverage(text, facts):
    if isinstance(facts, dict):
        facts = facts["fact_tuples"] if "fact_tuples" in facts else facts["facts"]
    if not isinstance(facts, list):
        raise ValueError("Expected a list of required facts")
    def matches(term):
        if isinstance(term, dict):
            return re.search(term["regex"], text) is not None
        term = str(term)
        if term.startswith("re:") or len(term)>2 and term.startswith("/") and term.endswith("/"):
            return re.search(term[3:] if term.startswith("re:") else term[1:-1], text) is not None
        if term and term in text:
            return True
        if not any(marker in term for marker in ("\\", "[", "|", "*", "?", "^", "{", ".+")) and not term.endswith("$"):
            return False  # a decimal point in a literal metric is not a wildcard
        try:
            return bool(term and re.search(term, text))
        except re.error:
            return False  # plain substrings may contain unmatched parentheses
    missing = []
    for fact in facts:
        if "must_include" in fact:
            terms = fact["must_include"]
            if not isinstance(terms, list) or not terms:
                raise ValueError(f"Expected nonempty must_include list for {fact['id']}")
            found = all(matches(term) for term in terms)
        else:
            literal = str(fact["value"] if "value" in fact else fact["text"])
            if METRIC.fullmatch(literal):
                found = bool(re.search(r"(?<![\d.])"+re.escape(literal)+r"(?!\d|\.\d)", text))
            else:
                found = bool(literal and literal in text)
        if not found:
            missing.append(fact["id"])
    return dict(passed=not missing, coverage=1-len(missing)/len(facts) if facts else 1.0, required=len(facts), missing=missing)

def verify(path, facts=None, brand=None):
    path = Path(path)
    if path.suffix.lower() == ".pptx":
        d = deck(path, visible_only=True)
        text = "\n".join(s["text"] for s in d["slides"])
        fact_text = "\n".join(text_part for s in d["slides"] for text_part in (s["text"], s["notes"]))
        errors, sizes, telemetry = d["contrast"], d["sizes"], d["telemetry"]
        geometry = dict(passed=not d["geometry"], issues=d["geometry"], full_slide_rasters=d["full_slide_rasters"])
        native = {k:sum(s[k] for s in d["slides"]) for k in ("native_shapes", "native_tables", "native_charts")}
        live = dict(passed=sum(native.values())>0 and not d["full_slide_rasters"], **native, full_slide_rasters=d["full_slide_rasters"])
    elif path.suffix.lower() == ".html":
        d = html(path, "verify")
        fact_text = text = "\n".join(d["lines"])
        sizes = [r["size"] for r in d["runs"]]
        errors = [issue for r in d["runs"] if (issue := contrast_issue(r["text"], r["fg"], r["bg"], r["size"]))]
        geometry = {k:d[k] for k in ("scrollWidth","innerWidth","negative_margins","overlaps")}
        geometry["passed"] = d["scrollWidth"]<=d["innerWidth"] and not (d["overlaps"] or d["negative_margins"])
        live = {k:d[k] for k in ("control_groups","dead_controls","dead_groups")}
        live["passed"] = not d["dead_controls"]
        telemetry = {k:d[k] for k in ("ui_color_shares","ui_accent_share","neutral_share","bordered_container_count")}
    else:
        raise ValueError("verify accepts .pptx or .html")
    required = json.loads(Path(facts).read_text(encoding="utf-8-sig")) if facts is not None else []
    checks = dict(fact_coverage=coverage(fact_text, required), contrast_floor=dict(passed=not errors, issues=errors),
                  geometry_integrity=geometry, editability_or_liveness=live)
    telemetry.update(font_scale_ratio=max(sizes)/min(sizes) if sizes and min(sizes)>0 else None,
                     word_count=len(re.findall(r"[\u3400-\u9fff]|[^\W_\u3400-\u9fff]+", text)))
    if brand:
        accent = brand_rules(brand)["palette"]["accent"]
        telemetry.update(brand=brand, brand_accent=accent, brand_accent_share=telemetry["ui_color_shares"].get(accent, 0))
    telemetry["ui_color_shares"] = dict(list(telemetry["ui_color_shares"].items())[:32])
    return dict(all_passed=all(c["passed"] for c in checks.values()), boundary_checks=checks, aesthetic_telemetry=telemetry)

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    for name in ("deconstruct", "extract-ir", "verify", "lookup"):
        sub = subs.add_parser(name)
        if name == "lookup":
            sub.add_argument("--surface", choices=("ppt","html"), required=True)
            sub.add_argument("--intent", default="")
            sub.add_argument("--flags", default="")
        else:
            sub.add_argument("path", type=Path)
        if name in ("verify", "lookup"):
            sub.add_argument("--brand")
        if name in ("verify", "extract-ir"):
            sub.add_argument("--out", type=Path)
        if name == "verify":
            sub.add_argument("--facts", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "lookup":
            result = lookup(args.surface, args.intent, args.flags, args.brand)
        elif args.action == "verify":
            result = verify(args.path, args.facts, args.brand)
        elif args.action == "extract-ir":
            result = extract_ir(args.path)
        else:
            result = deconstruct(args.path)
        output = compact(result) if args.action=="lookup" else json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False)
        if getattr(args, "out", None):
            args.out.write_text(output+"\n", encoding="utf-8")
        else:
            print(output)
    except (OSError, ImportError, ValueError, KeyError, BadZipFile, re.error) as exc:
        parser.exit(2, f"prism: {exc}\n")
    return int(args.action == "verify" and not result["all_passed"])

if __name__ == "__main__":
    sys.exit(main())
