"""Rendered HTML fingerprints, perceptual comparisons and local history."""
from datetime import date
from functools import lru_cache
from io import BytesIO
from itertools import combinations
import json
import math
from pathlib import Path

PALETTE_THRESHOLD = 0.06
LAYOUT_THRESHOLD = 0.75

DOM_TRAITS = r"""() => {
  const visible = el => el.checkVisibility({opacityProperty:true, visibilityProperty:true});
  const elts = [...document.body.querySelectorAll('*')].filter(e => {
    if (!visible(e) || e.closest('defs,script,style,template')) return false;
    const r = e.getBoundingClientRect();
    return r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth && r.width && r.height;
  });
  const heading = elts.find(e => e.matches('h1')) || elts.find(e => e.matches('h2,[role=heading]'));
  const bodyFont = getComputedStyle(document.body).fontFamily;
  const display = heading ? getComputedStyle(heading).fontFamily : bodyFont;
  const faces = display.split(',').map(s=>s.trim().replace(/^["']|["']$/g,''));
  const meter = document.createElement('canvas').getContext('2d');
  function measure(stack) {
    meter.font = '32px ' + stack;
    return meter.measureText('Bmwil 830 測').width;
  }
  const face = faces.find(f => /^(serif|sans-serif|monospace|system-ui|cursive|fantasy)$/i.test(f) ||
    ['serif','monospace'].some(base => measure(JSON.stringify(f)+','+base) !== measure(base))) || 'serif';
  const serif = !!heading && !/sans|mono|arial|helvetica|system-ui|inter\b|roboto|verdana|tahoma/i.test(face) &&
    (/serif|georgia|times|baskerville|garamond|cambria|palatino|didot|bodoni|charter|明朝|宋体|宋體/i.test(face) ||
      faces.includes('serif'));
  const colors = new Set();
  for (const e of [document.body, ...elts]) {
    const s = getComputedStyle(e);
    if ([...e.childNodes].some(n=>n.nodeType===3 && n.textContent.trim())) colors.add(s.color);
    colors.add(s.backgroundColor);
    for (const side of ['Top','Bottom','Left','Right'])
      if (parseFloat(s['border'+side+'Width'])) colors.add(s['border'+side+'Color']);
    if (e instanceof SVGGraphicsElement) {
      for (const v of [s.fill,s.stroke]) if (v && v !== 'none' && !v.startsWith('url(')) colors.add(v);
    }
  }
  const ctx = document.createElement('canvas').getContext('2d', {willReadFrequently:true});
  const accents = new Set();
  for (const color of colors) {
    ctx.clearRect(0,0,1,1);
    ctx.fillStyle = color;
    ctx.fillRect(0,0,1,1);
    const [r,g,b,a] = ctx.getImageData(0,0,1,1).data;
    if (a && (r !== g || g !== b))
      accents.add('#'+[r,g,b].map(v=>v.toString(16).padStart(2,'0')).join('').toUpperCase());
  }
  // Composite document backgrounds over the browser canvas, retaining the implicit
  // case for pages whose full-screen wrapper supplies the actual ground.
  ctx.clearRect(0,0,1,1);
  for (const el of [document.documentElement, document.body]) {
    ctx.fillStyle = getComputedStyle(el).backgroundColor;
    ctx.fillRect(0,0,1,1);
  }
  const [r,g,b,a] = ctx.getImageData(0,0,1,1).data;
  const ground = a ? [r,g,b].map(v=>Math.round(v*a/255 + 255-a)) : null;
  return {ground, display_font:display, body_font:bodyFont, headline_serif:serif, accent_hexes:[...accents].sort()};
}"""


def oklab(rgb):
    def linear(v):
        v /= 255
        return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
    r, g, b = map(linear, rgb)
    l = (.4122214708*r + .5363325363*g + .0514459929*b) ** (1/3)
    m = (.2119034982*r + .6806995451*g + .1073969566*b) ** (1/3)
    s = (.0883024619*r + .2817188376*g + .6299787005*b) ** (1/3)
    return (.2104542553*l + .7936177850*m - .0040720468*s,
            1.9779984951*l - 2.4285922050*m + .4505937099*s,
            .0259040371*l + .7827717662*m - .8086757660*s)


def palette_distance(p, q):
    """Mean of the two area-weighted nearest-colour distances in OKLab."""
    def swatches(palette):
        return [(oklab(item["rgb"]), item["share"]) for item in palette]

    def nearest(a, b):
        return sum(weight * min(math.dist(color, other) for other, _ in b) for color, weight in a) / sum(w for _, w in a)

    a, b = swatches(p), swatches(q)
    return (nearest(a, b) + nearest(b, a)) / 2


def layout_corr(a, b):
    if len(a) != 640 or len(b) != 640:
        raise ValueError("layout_vec must contain 32 × 20 samples")
    if max(a) == min(a) or max(b) == min(b):
        return 0.  # Uniform captures carry no measurable layout.
    ma, mb = sum(a)/len(a), sum(b)/len(b)
    x, y = [v-ma for v in a], [v-mb for v in b]
    norm = math.sqrt(sum(v*v for v in x) * sum(v*v for v in y))
    return max(-1., min(1., sum(i*j for i,j in zip(x,y)) / norm))


def fingerprint_pixels(image, traits):
    from PIL import Image, ImageChops, ImageFilter, ImageOps
    quantized = image.quantize(colors=6, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    rgb = quantized.getpalette()
    counts = sorted(quantized.getcolors(), key=lambda pair: (-pair[0], pair[1]))
    palette = [{"rgb": rgb[3*i:3*i+3], "share": count / (image.width*image.height)} for count, i in counts]
    traits = dict(traits)
    ground = traits.pop("ground") or palette[0]["rgb"]
    light, a, b = oklab(ground)
    if light < .48:
        family = "dark"
    elif math.hypot(a, b) > .075:
        family = "chromatic"
    elif b > .008:
        family = "warm-neutral"
    elif b < -.008:
        family = "cool-neutral"
    else:
        family = "neutral"
    # Use both edge polarities and discard the artificial FIND_EDGES image border.
    gray = image.convert("L").resize((320, 200), Image.Resampling.LANCZOS)
    edges = ImageChops.lighter(gray.filter(ImageFilter.FIND_EDGES), ImageOps.invert(gray).filter(ImageFilter.FIND_EDGES))
    edges = edges.crop((1, 1, 319, 199)).resize((32, 20), Image.Resampling.BOX)
    pixels = edges.tobytes()
    peak = max(pixels) or 1
    return {**traits, "bg_hex": "#" + bytes(ground).hex().upper(), "bg_class": family,
            "palette": palette, "layout_vec": [round(v / peak, 5) for v in pixels]}


def capture(path, launch_chromium, *, project=None, mode=None):
    from PIL import Image
    from playwright.sync_api import sync_playwright
    path = path.resolve(strict=True)
    if path.suffix.lower() != ".html":
        raise ValueError("A fingerprint requires an HTML file.")
    with sync_playwright() as pw:
        browser = launch_chromium(pw)
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1, reduced_motion="reduce")
            page.goto(path.as_uri(), wait_until="load")
            page.evaluate("document.fonts.ready")
            traits = page.evaluate(DOM_TRAITS)
            with Image.open(BytesIO(page.screenshot(animations="disabled"))) as source:
                visual = fingerprint_pixels(source.convert("RGB"), traits)
        finally:
            browser.close()
    return {"date": date.today().isoformat(), "project": project or path.parent.name, "path": str(path),
            "surface": "html", "mode": mode or "unspecified", **visual}


def compare_pair(a, b):
    distance = palette_distance(a["palette"], b["palette"])
    corr = layout_corr(a["layout_vec"], b["layout_vec"])
    palette, skeleton = distance < PALETTE_THRESHOLD, corr > LAYOUT_THRESHOLD
    return {"palette_distance": distance, "layout_corr": corr, "same_palette": palette, "same_skeleton": skeleton,
            "is_reskin": not palette and skeleton, "is_clone": palette and skeleton}


def default_palette(fp):
    return (fp["headline_serif"] and math.dist(oklab(bytes.fromhex(fp["bg_hex"][1:])), oklab((244, 241, 234))) < .045
            and any(math.dist(oklab(bytes.fromhex(c[1:])), oklab((217, 119, 87))) < .12 for c in fp["accent_hexes"]))


@lru_cache(maxsize=8)
def _tail(path, last, stamp, size, inode):
    # Seek from EOF so even a long-lived ledger only costs a few records per lookup.
    chunks = []
    with path.open("rb") as stream:
        pos, newlines = size, 0
        while pos and newlines <= last:
            take = min(16384, pos)
            pos -= take
            stream.seek(pos)
            chunk = stream.read(take)
            chunks.append(chunk)
            newlines += chunk.count(b"\n")
    lines = b"".join(reversed(chunks)).splitlines()[-last:]
    return [json.loads(line) for line in reversed(lines)]


def recent(home, last):
    if last < 1:
        raise ValueError("--last must be a positive integer")
    path = home / "ledger.jsonl"
    try:
        info = path.stat()
    except FileNotFoundError:
        return []
    return _tail(path, last, info.st_mtime_ns, info.st_size, info.st_ino)


def avoid_recent(home):
    entries = recent(home, 3)
    if len(entries) != 3 or len({e["bg_class"] for e in entries}) != 1:
        return None
    family = entries[0]["bg_class"]
    note = f"Last 3 used a {family} ground"
    if all(e.get("headline_serif") is True for e in entries):
        note += " and serif headlines"
    note += "; explore another direction."
    return note if len(note.encode()) <= 120 else "Last 3 used the same ground; explore another direction."


def add_parsers(subs):
    ledger = subs.add_parser("ledger", help="Record or compare local HTML fingerprints")
    actions = ledger.add_subparsers(dest="operation", required=True)
    actions.add_parser("list").add_argument("--last", type=int, default=8)
    add = actions.add_parser("add")
    add.add_argument("path", type=Path)
    add.add_argument("--project")
    add.add_argument("--mode")
    check = actions.add_parser("check")
    check.add_argument("path", type=Path)
    check.add_argument("--last", type=int, default=3)
    compare = subs.add_parser("compare", help="Compare each pair of rendered directions")
    compare.add_argument("first", type=Path)
    compare.add_argument("others", nargs="+", type=Path)


def command(args, home, launch_chromium):
    if args.action == "compare":
        items = [capture(path, launch_chromium) for path in (args.first, *args.others)]
        return {"comparisons": [{"a": a["path"], "b": b["path"], **compare_pair(a, b)} for a, b in combinations(items, 2)]}
    if args.operation == "list":
        return {"entries": recent(home, args.last)}
    if args.operation == "check":
        entries = recent(home, args.last)
        item = capture(args.path, launch_chromium)
        return {"path": item["path"], "comparisons": [{"path": e["path"], "project": e["project"], **compare_pair(item, e)}
                                                      for e in entries]}
    item = capture(args.path, launch_chromium, project=args.project, mode=args.mode)
    home.mkdir(parents=True, exist_ok=True)
    with (home / "ledger.jsonl").open("ab") as stream:
        stream.write((json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
    return item
