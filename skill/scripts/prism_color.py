"""Dynamic OKLCH multi-hue palettes, solved for WCAG, grayscale and colour-vision separation.

`prism.py palette` seeds a hue from the material, repels recent ledger hues and returns
three schemes (A light counterpoint, B tinted paper, C stage contrast) with paste-ready CSS variables.
Standard library only.
"""
import hashlib
import html
import importlib.util
import math
import re
from pathlib import Path

MARKERS = ["●", "▲", "■", "◆"]
RATIOS = {2: "70:30", 3: "60:25:15", 4: "25:25:25:25"}
SHARES = {2: (70, 30), 3: (60, 25, 15), 4: (25, 25, 25, 25)}
SLOP_BAND = (250.0, 292.0)       # Tailwind default violet/indigo on light grounds
SLOP_CLEARANCE = 8.0
REPEL_WINDOW = 32.0
GRAY_STEP = .06
CVD_MIN = .06
INK_MIN, MUTED_MIN, ROLE_MIN, TINT_INK_MIN, FILL_MIN = 10.5, 4.8, 4.5, 7.0, 4.5
FILL_INKS = ("#FFFFFF", "#111318")

# Broad subject attractors. `en` stems match word prefixes (>=4 letters) or whole words; `zh` matches substrings.
THEMES = [
    {"id": "investigation", "name_zh": "新闻调查", "hue": 22,
     "en": ("news", "investigat", "fact", "myth", "rumor", "rumour", "journal", "scandal", "evidence", "verify"),
     "zh": ("新闻", "调查", "辟谣", "真相", "谣言", "核查", "事实"), "axes": (("task", "scan"),)},
    {"id": "industry", "name_zh": "工业能源", "hue": 48,
     "en": ("energy", "industr", "manufactur", "power", "factory", "carbon", "steel", "battery", "grid", "fuel"),
     "zh": ("能源", "工业", "制造", "电力", "工厂", "碳", "电池", "钢"), "axes": ()},
    {"id": "craft", "name_zh": "工艺人文", "hue": 75,
     "en": ("craft", "ceramic", "history", "culture", "museum", "heritage", "artisan", "poetry", "literat", "archive"),
     "zh": ("工艺", "器物", "人文", "历史", "文化", "博物", "非遗", "诗", "文学", "陶"), "axes": (("tone", "warm"),)},
    {"id": "education", "name_zh": "教育学习", "hue": 102,
     "en": ("learn", "course", "school", "student", "teach", "lesson", "curricul", "exam", "tutorial", "class"),
     "zh": ("教育", "课程", "学生", "教学", "课堂", "考试", "教程", "学习"), "axes": (("task", "learn"),)},
    {"id": "environment", "name_zh": "环境农业", "hue": 132,
     "en": ("climate", "nature", "farm", "food", "forest", "ocean", "ecolog", "agricultur", "garden", "water"),
     "zh": ("环境", "气候", "农业", "食品", "生态", "森林", "海洋", "种植"), "axes": ()},
    {"id": "commerce", "name_zh": "商业零售", "hue": 155,
     "en": ("retail", "commerce", "logistic", "supply", "sales", "shop", "store", "customer", "consumer", "brand"),
     "zh": ("零售", "电商", "物流", "供应链", "销售", "门店", "消费", "客户"), "axes": (("audience", "operator"),)},
    {"id": "health", "name_zh": "生物医疗", "hue": 178,
     "en": ("health", "medic", "biolog", "clinic", "hospital", "patient", "drug", "gene", "care", "pharma"),
     "zh": ("医疗", "健康", "生物", "药", "医院", "患者", "基因", "临床"), "axes": ()},
    {"id": "technology", "name_zh": "科技量化", "hue": 203,
     "en": ("tech", "data", "software", "quant", "algorithm", "model", "cloud", "chip", "code", "api", "ai", "ml"),
     "zh": ("科技", "数据", "算法", "量化", "模型", "芯片", "软件", "智能"), "axes": (("tone", "precise"), ("audience", "expert"))},
    {"id": "finance", "name_zh": "金融策略", "hue": 228,
     "en": ("financ", "revenue", "profit", "invest", "valuation", "strategy", "budget", "market", "margin", "capital"),
     "zh": ("财务", "营收", "利润", "投资", "估值", "战略", "预算", "市场", "资金", "金融"),
     "axes": (("audience", "exec"), ("task", "decide"))},
    {"id": "policy", "name_zh": "公共政策", "hue": 305,
     "en": ("policy", "government", "regulat", "city", "public", "law", "civic", "election", "tax", "welfare"),
     "zh": ("政策", "政府", "监管", "公共", "城市", "法规", "治理", "税"), "axes": (("audience", "public"),)},
    {"id": "media", "name_zh": "创意媒体", "hue": 335,
     "en": ("design", "media", "film", "music", "art", "fashion", "creative", "festival", "launch", "campaign"),
     "zh": ("创意", "媒体", "设计", "音乐", "电影", "艺术", "时尚", "发布"), "axes": (("task", "persuade"),)},
]
FOUR = re.compile(r"(?:[四五六七八九]|[4-9])\s*(?:家|个|維|维|类|類|种|款|方|位|条|项|大|组|款)|"
                  r"\b(?:four|five|six)\b|\b[4-9]\s+(?:brands|competitors|rivals|players|options|vendors|dimensions|"
                  r"categories|segments|markets|products|teams|regions|entities|series)\b", re.I)
THREE = re.compile(r"(?:三|3)\s*(?:支柱|阶段|个|家|类|方|种|条|步|幕|层|部分)|\bthree\b|\bpillars?\b|\bthree[- ]act\b|"
                   r"\b3\s+(?:stages|phases|pillars|steps|acts|parts)\b", re.I)
BINARY = re.compile(r"\bvs\.?(?=\W|$)|\bversus\b|\bbefore\b.*\bafter\b|\bas[- ]is\b|\bto[- ]be\b|\bmyth|fact[- ]?check|"
                    r"\bA/B\b|\btwo\b|现状|目标|对比|对账|辟谣|真假|谣言|二选一|两(?:家|方|种|个|期)", re.I)
BRIEF_LISTS = ("entities", "competitors", "comparison", "compare", "series", "options", "players", "dimensions", "categories")


def _sibling(name):
    spec = importlib.util.spec_from_file_location("prism_color_" + name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------- colour physics
def _decode(c):
    return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4


def _encode(c):
    return 12.92 * c if c <= .0031308 else 1.055 * c ** (1 / 2.4) - .055


def hex_rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def linear_oklab(r, g, b):
    l = (.4122214708*r + .5363325363*g + .0514459929*b)
    m = (.2119034982*r + .6806995451*g + .1073969566*b)
    s = (.0883024619*r + .2817188376*g + .6299787005*b)
    l, m, s = (math.copysign(abs(v) ** (1 / 3), v) for v in (l, m, s))
    return (.2104542553*l + .7936177850*m - .0040720468*s,
            1.9779984951*l - 2.4285922050*m + .4505937099*s,
            .0259040371*l + .7827717662*m - .8086757660*s)


def oklab_linear(L, a, b):
    l = (L + .3963377774*a + .2158037573*b) ** 3
    m = (L - .1055613458*a - .0638541728*b) ** 3
    s = (L - .0894841775*a - 1.2914855480*b) ** 3
    return (4.0767416621*l - 3.3077115913*m + .2309699292*s,
            -1.2684380046*l + 2.6097574011*m - .3413193965*s,
            -.0041960863*l - .7034186147*m + 1.7076147010*s)


def hex_oklab(value):
    return linear_oklab(*(_decode(c / 255) for c in hex_rgb(value)))


def hex_oklch(value):
    L, a, b = hex_oklab(value)
    return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def _in_gamut(rgb):
    return all(-1e-7 <= c <= 1 + 1e-7 for c in rgb)


def oklch_hex(L, C, h):
    """Gamut-map by bisecting chroma at fixed lightness and hue, then quantise to sRGB hex."""
    L = min(max(L, 0.), 1.)
    rad = math.radians(h)
    rgb = oklab_linear(L, C * math.cos(rad), C * math.sin(rad))
    if not _in_gamut(rgb):
        lo, hi = 0., C
        for _ in range(26):
            mid = (lo + hi) / 2
            if _in_gamut(oklab_linear(L, mid * math.cos(rad), mid * math.sin(rad))):
                lo = mid
            else:
                hi = mid
        rgb = oklab_linear(L, lo * math.cos(rad), lo * math.sin(rad))
    return "#" + "".join(f"{round(min(max(_encode(min(max(c, 0.), 1.)), 0.), 1.) * 255):02X}" for c in rgb)


def luminance(value):
    r, g, b = (_decode(c / 255) for c in hex_rgb(value))
    return .2126*r + .7152*g + .0722*b


def contrast(fg, bg):
    hi, lo = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (hi + .05) / (lo + .05)


# Viénot, Brettel & Mollon 1999 dichromat projections in linear sRGB.
CVD = {"protanopia": ((.11238, .88762, 0.), (.11238, .88762, 0.), (.00401, -.00401, 1.)),
       "deuteranopia": ((.29275, .70725, 0.), (.29275, .70725, 0.), (-.02234, .02234, 1.))}


def simulate(value, kind):
    rgb = [_decode(c / 255) for c in hex_rgb(value)]
    return linear_oklab(*(sum(w * c for w, c in zip(row, rgb)) for row in CVD[kind]))


def cvd_delta(a, b):
    """Smallest OKLab distance between two colours under normal, protan and deutan vision."""
    return min([math.dist(hex_oklab(a), hex_oklab(b))] + [math.dist(simulate(a, k), simulate(b, k)) for k in CVD])


def hue_gap(a, b):
    d = abs(a - b) % 360
    return min(d, 360 - d)


def unslop(h, forward=False):
    """Leave the default violet/indigo band with clearance, since its edges still read as the same violet.
    A forward rotation exits past the far edge so repeated rotation cannot oscillate back into the band."""
    h %= 360
    lo, hi = SLOP_BAND[0] - SLOP_CLEARANCE, SLOP_BAND[1] + SLOP_CLEARANCE
    if lo <= h <= hi:
        return hi if forward or h >= (lo + hi) / 2 else lo
    return h


def solve_lightness(h, C, grounds, minimum, light, bound):
    """Light ground: the lightest L <= bound meeting `minimum` on every ground. Dark: the darkest L >= bound."""
    def ok(L):
        value = oklch_hex(L, C, h)
        return all(contrast(value, g) >= minimum for g in grounds)
    if ok(bound):
        return bound
    lo, hi = (.02, bound) if light else (bound, .995)
    if not ok(lo if light else hi):
        raise ValueError(f"No lightness reaches {minimum}:1 at hue {h:.0f} on {', '.join(grounds)}")
    for _ in range(30):
        mid = (lo + hi) / 2
        if ok(mid) == light:
            lo = mid
        else:
            hi = mid
    return lo if light else hi


# ---------------------------------------------------------------- inference
def _text_of(intent, brief):
    reader = (brief or {}).get("reader") or {}
    return " ".join(filter(None, [intent, reader.get("action", "")]))


def infer_k(text, axes, brief):
    for key in BRIEF_LISTS:
        items = (brief or {}).get(key)
        if isinstance(items, list) and len(items) >= 4:
            return 4, f"brief.{key} has {len(items)} items"
    for pattern, k, label in ((FOUR, 4, "four or more parallel entities"), (THREE, 3, "three pillars or stages"),
                              (BINARY, 2, "a two-sided comparison")):
        match = pattern.search(text)
        if match:
            return k, f"intent mentions {label} ({match.group(0).strip()!r})"
    task = axes.get("task")
    if task in ("decide", "scan"):
        return 2, f"task={task} without three or more entities"
    if task in ("learn", "persuade", "explore"):
        return 3, f"task={task} carries a multi-voice narrative"
    return 2, "no task or entity count; two-colour counterpoint"


def seed_hue(text, axes):
    folded = text.casefold()
    tokens = re.findall(r"[a-z]+", folded)
    digest = hashlib.sha256((text + "|" + ",".join(f"{k}={v}" for k, v in sorted(axes.items()))).encode()).digest()

    def hits(theme):
        en = sum(any(t == stem or (len(stem) >= 4 and t.startswith(stem)) for t in tokens) for stem in theme["en"])
        return 2 * (en + sum(word in folded for word in theme["zh"])) + sum(axes.get(a) == v for a, v in theme["axes"])
    scores = [hits(t) for t in THEMES]
    best = max(scores)
    pool = [t for t, s in zip(THEMES, scores) if s == best] if best else THEMES
    theme = pool[digest[0] % len(pool)]
    offset = int.from_bytes(digest[1:3], "big") % 45 - 22
    return theme, offset, digest


def entry_hue(entry):
    for item in entry["palette"]:  # sorted by area share
        L, a, b = linear_oklab(*(_decode(c / 255) for c in item["rgb"]))
        if math.hypot(a, b) > .04:
            return math.degrees(math.atan2(b, a)) % 360
    return None


def repel(h0, entries, digest, avoid_slop):
    """Rotate h0 away from hues and ground polarity the last ledger entries already used."""
    hues = [h for h in map(entry_hue, entries) if h is not None]
    polar = len(entries) == 3 and len({e["bg_class"] == "dark" for e in entries}) == 1
    step = 55 + digest[3] % 41
    clash = [round(h) for h in hues if hue_gap(h, h0) <= REPEL_WINDOW]
    info = {"checked": len(entries), "recent_hues": [round(h) for h in hues], "repelled": False, "rotation": 0, "reasons": []}
    if clash:
        info["reasons"].append(f"recent hue {clash[0]} within ±{REPEL_WINDOW:.0f}° of {round(h0)}")
    if polar:
        info["reasons"].append(f"last 3 used the same {'dark' if entries[0]['bg_class'] == 'dark' else 'light'} ground")
    if not info["reasons"]:
        return h0, info
    start = h0
    for _ in range(6):
        h0 = (h0 + step) % 360
        if avoid_slop:
            h0 = unslop(h0, forward=True)
        if all(hue_gap(h, h0) > REPEL_WINDOW for h in hues):
            break
    info.update(repelled=True, rotation=round((h0 - start) % 360))
    return h0, info


# ---------------------------------------------------------------- scheme construction
def _roles(hues, chromas, grounds, light, k, avoid_slop, paper_guard):
    """Solve each role's lightness for contrast and grayscale order; rotate hues until CVD-separable."""
    hues = [unslop(h) if avoid_slop else h % 360 for h in hues]
    ledger = _sibling("prism_ledger") if paper_guard else None
    for _ in range(80):
        step = GRAY_STEP + .006 if k <= 3 else .045
        bound = .62 if light else .72
        roles = []
        for h, C in zip(hues, chromas):
            L = solve_lightness(h, C, grounds, ROLE_MIN, light, bound)
            roles.append((L, C, h, oklch_hex(L, C, h)))
            bound = L - step if light else L + step
        hexes = [r[3] for r in roles]
        rotate = next((j for i in range(k) for j in range(i + 1, k) if cvd_delta(hexes[i], hexes[j]) < CVD_MIN), None)
        if rotate is None and ledger and ledger.default_palette({"headline_serif": True, "bg_hex": grounds[0],
                                                                  "accent_hexes": hexes}):
            # Same reference accent as prism_ledger.default_palette.
            rotate = min(range(k), key=lambda i: math.dist(ledger.oklab(hex_rgb(hexes[i])), ledger.oklab((217, 119, 87))))
        if rotate is None:
            return roles
        hues[rotate] = unslop(hues[rotate] + 7, forward=True) if avoid_slop else (hues[rotate] + 7) % 360
    raise ValueError("Could not separate these hues for colour-vision safety; pass a different --anchor.")


def _tint(h, ink, ground, light):
    L, C = (.955, .032) if light else (.3, .05)
    while contrast(ink, oklch_hex(L, C, h)) < TINT_INK_MIN:
        L += .004 if light else -.004
        if not 0 < L < 1:
            raise ValueError("No tint keeps the ink at 7:1")
    return oklch_hex(L, C, h)


def _on_fill(value):
    best = max(FILL_INKS, key=lambda ink: contrast(ink, value))
    if contrast(best, value) < FILL_MIN:
        raise ValueError(f"No text colour reaches {FILL_MIN}:1 on {value}")
    return best


def build_scheme(sid, harmony, h0, k, medium, avoid_slop, digest, theme_name):
    stage_dark = sid == "C" and medium not in ("print", "projector")
    light = not stage_dark
    if sid == "A":
        white_first = digest[4] % 2 == 0
        ground, surface = ("#FFFFFF", "#F8F9FA") if white_first else ("#F8F9FA", "#FFFFFF")
        offsets = {2: (0, 168), 3: (0, 150, 205), 4: (0, 85, 175, 265)}[k]
        chromas = [.17] * k
        focal_index = 0
        name, summary = "清爽对撞", f"白底上用 {k} 个隔开约半圈色相的颜色分清主次，面积按 {RATIOS[k]} 分配，读者一眼看出谁和谁在对比。"
    elif sid == "B":
        ground, surface = oklch_hex(.965, .014, h0), oklch_hex(.985, .008, h0)
        offsets = {2: (-26, 158), 3: (-26, 32, 158), 4: (-26, 32, 158, 212)}[k]
        chromas = [.14 if o in (158, 212) else .09 for o in offsets]
        focal_index = offsets.index(158)
        name, summary = "人文纸本", "带一点主色相的纸底，相邻两色撑结构，一枚对面的宝石色点题；比纯白更有材质感，但不落暖纸陶土的老套路。"
    elif stage_dark:
        ground, surface = oklch_hex(.175, .016, h0), oklch_hex(.215, .02, h0)
        offsets = {2: (20, 200), 3: (20, 140, 260), 4: (20, 110, 200, 290)}[k]
        chromas = [.15] * k
        focal_index = 0
        name, summary = "暗场聚光", "深墨底上用高亮度光谱色对撞，像舞台打光；适合屏幕现场与夜间阅读，不适合打印。"
    else:
        ground, surface = "#FFFFFF", oklch_hex(.972, .006, h0 + 95)
        offsets = {2: (95, 275), 3: (95, 215, 335), 4: (95, 185, 275, 5)}[k]
        chromas = [.18] * k
        focal_index = 0
        name, summary = "脆白正交", "打印与投影只用浅底：主色相转开 95° 后成正交对撞，颜色压深保证投影仍清楚。"
    grounds = [ground, surface]
    paper = sid == "B"
    roles = _roles([h0 + o for o in offsets], chromas, grounds, light, k, avoid_slop and light, paper)
    if light:
        ink = oklch_hex(solve_lightness(h0, .02, grounds, INK_MIN, True, .4), .02, h0)
        muted = oklch_hex(solve_lightness(h0, .02, grounds, MUTED_MIN, True, .6), .02, h0)
        hairline = oklch_hex(hex_oklch(ground)[0] - .1, .012, h0)
    else:
        ink = oklch_hex(solve_lightness(h0, .012, grounds, INK_MIN, False, .9), .012, h0)
        muted = oklch_hex(solve_lightness(h0, .014, grounds, MUTED_MIN, False, .7), .014, h0)
        hairline = oklch_hex(hex_oklch(ground)[0] + .12, .02, h0)
    hues = []
    for i, (L, C, h, value) in enumerate(roles):
        tint = _tint(h, ink, ground, light)
        lab_L, lab_C, lab_h = hex_oklch(value)
        hues.append({"role": f"c{i + 1}", "share": SHARES[k][i], "hex": value, "tint": tint, "on_fill": _on_fill(value),
                     "contrast_on_ground": round(contrast(value, ground), 2),
                     "contrast_on_surface": round(contrast(value, surface), 2),
                     "oklch": [round(lab_L, 3), round(lab_C, 3), round(lab_h, 1)]})
    css = {"--p-ground": ground, "--p-surface": surface, "--p-ink": ink, "--p-muted": muted, "--p-line": hairline}
    css.update({f"--p-{x['role']}": x["hex"] for x in hues})
    css.update({f"--p-{x['role']}-tint": x["tint"] for x in hues})
    scheme = {"id": sid, "recommended": sid == "A", "k": k, "harmony": harmony,
              "name_zh": f"{name} · {theme_name}", "summary_zh": summary, "ratio": RATIOS[k],
              "polarity": "light" if light else "dark", "ground": ground, "surface": surface, "ink": ink,
              "ink_muted": muted, "hairline": hairline, "focal": hues[focal_index]["hex"], "hues": hues, "css_vars": css}
    if k == 4:
        scheme["markers"] = MARKERS
    return scheme


def generate(intent="", axes=None, brief=None, k="auto", count=3, anchor=None, recent=()):
    axes = dict(axes or {})
    if not 1 <= count <= 3:
        raise ValueError("--count must be 1, 2 or 3 (schemes A, B, C)")
    text = _text_of(intent, brief)
    if k == "auto":
        k, basis = infer_k(text, axes, brief)
    else:
        k, basis = int(k), "set by --k"
    if k not in (2, 3, 4):
        raise ValueError("--k must be auto, 2, 3 or 4")
    theme, offset, digest = seed_hue(f"{text}|k={k}", axes)
    if anchor:
        if not re.fullmatch(r"#?[0-9A-Fa-f]{6}", anchor):
            raise ValueError("--anchor expects #RRGGBB")
        anchor = "#" + anchor.lstrip("#").upper()
        _, chroma, h0 = hex_oklch(anchor)
        if chroma < .02:
            raise ValueError("--anchor needs a chromatic colour; a grey has no hue to build on")
        seed = {"source": "anchor", "anchor": anchor, "hue": round(h0, 1)}
        ledger_info = {"checked": len(recent), "repelled": False, "rotation": 0,
                       "reasons": ["--anchor is explicit; recent hues are not repelled"]}
    else:
        h0 = unslop(theme["hue"] + offset)
        seed = {"source": "theme", "theme": theme["id"], "theme_zh": theme["name_zh"], "offset": offset}
        h0, ledger_info = repel(h0, list(recent), digest, True)
    medium = axes.get("medium")
    plan = [("A", "counterpoint"), ("B", "wada-analogous-clash"), ("C", "stage-contrast")][:count]
    theme_name = "品牌锚色" if anchor else theme["name_zh"]
    schemes = [build_scheme(sid, harmony, h0, k, medium, not anchor, digest, theme_name) for sid, harmony in plan]
    return {"k": k, "k_basis": basis, "h0": round(h0, 1), "seed": seed, "medium": medium, "ledger": ledger_info,
            "brief_hint": {"palette_k": k}, "schemes": schemes}


# ---------------------------------------------------------------- offline swatch
def _chart(s):
    hues, k = s["hues"], s["k"]
    bars, w, base = [], 22, 132
    values = [(58, 74, 41, 66), (82, 47, 69, 35), (39, 90, 55, 77)]
    for g in range(3):
        for i, x in enumerate(hues):
            height = values[g][i]
            bars.append(f'<rect x="{18 + g * 118 + i * (w + 4)}" y="{base - height}" width="{w}" height="{height}" '
                        f'rx="2" fill="{x["hex"]}"/>')
    pts = " ".join(f"{30 + i * 74},{base - v}" for i, v in enumerate((96, 72, 104, 88, 118)))
    marks = ""
    if k == 4:
        marks = "".join(f'<text x="{18 + i * 30}" y="16" font-size="13" fill="{x["hex"]}">{m}</text>'
                        for i, (x, m) in enumerate(zip(hues, s["markers"])))
    return (f'<svg viewBox="0 0 380 150" width="380" height="150" role="img" aria-label="多系列柱线预览">{marks}'
            f'<line x1="10" y1="{base}" x2="370" y2="{base}" stroke="{s["hairline"]}"/>{"".join(bars)}'
            f'<polyline points="{pts}" fill="none" stroke="{s["ink"]}" stroke-width="2"/>'
            f'<circle cx="326" cy="{base - 118}" r="5" fill="{s["focal"]}" stroke="{s["surface"]}" stroke-width="2"/></svg>')


def swatch_html(result, intent=""):
    panels = []
    for s in result["schemes"]:
        style = ";".join(f"{k}:{v}" for k, v in s["css_vars"].items())
        ratio = "".join(f'<span style="flex:{x["share"]};background:{x["hex"]}"></span>' for x in s["hues"])
        chips = "".join(
            f'<li><i style="background:{x["hex"]}"></i><b>{s["markers"][i] + " " if s["k"] == 4 else ""}{x["role"]}</b>'
            f'<code>{x["hex"]}</code><small>对底 {x["contrast_on_ground"]}:1</small></li>'
            for i, x in enumerate(s["hues"]))
        base = "".join(f'<li><i style="background:{s[key]};border:1px solid {s["hairline"]}"></i><b>{label}</b>'
                       f'<code>{s[key]}</code></li>' for key, label in
                       (("ground", "底"), ("surface", "卡片"), ("ink", "正文"), ("ink_muted", "注释")))
        tags = "".join(f'<span class="tag" style="background:{x["tint"]}">{t}</span>'
                       for x, t in zip(s["hues"], ("已核实", "待补证", "对照组", "备选")))
        focal = next(x for x in s["hues"] if x["hex"] == s["focal"])
        badge = '<em class="rec">推荐</em>' if s["recommended"] else ""
        panels.append(f"""<section class="plan" style="{style}">
<h2>方案 {s['id']} · {html.escape(s['name_zh'])}{badge}</h2>
<p class="sum">{html.escape(s['summary_zh'])}</p>
<div class="ratio" title="面积比例 {s['ratio']}">{ratio}</div><p class="note">面积 {s['ratio']} · {s['k']} 色 · {s['harmony']}</p>
<ul class="chips">{chips}</ul><ul class="chips base">{base}</ul>
<article class="card"><h3>季度结论：两条路径的差距在收窄</h3>
<p>正文用 ink 色排在卡片表面上，检查长段落是否舒适；颜色只负责区分对象，结论仍由文字和位置说清楚。</p>
{_chart(s)}<div class="tags">{tags}<span class="tag" style="background:{focal['hex']};color:{focal['on_fill']}">焦点</span></div>
<p class="muted">注释色示例：数据截至最近一期，未核实项单独列出。</p></article></section>""")
    count = len(result["schemes"])
    letters = "/".join(s["id"] for s in result["schemes"])
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>Prism 色系 {letters}</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#E7E8EA;color:#15171C;
font:15px/1.6 -apple-system,"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans CJK SC",sans-serif}}
header{{max-width:{count * 452 + 16}px;margin:0 auto;padding:28px 24px 8px}}header h1{{margin:0;font-size:22px}}
header p{{margin:4px 0 0;color:#4A4F59}}
.row{{display:grid;grid-template-columns:repeat({count},436px);gap:16px;justify-content:center;padding:16px 24px 40px;overflow-x:auto}}
.plan{{background:var(--p-ground);color:var(--p-ink);border:1px solid var(--p-line);border-radius:12px;padding:24px}}
.plan h2{{margin:0;font-size:19px;display:flex;align-items:center;gap:8px}}
.rec{{font-weight:600;font-size:12px;line-height:1;font-style:normal;background:var(--p-ink);color:var(--p-ground);padding:4px 8px;border-radius:99px}}
.sum{{margin:8px 0 14px;color:var(--p-muted)}}.note{{margin:6px 0 12px;font-size:13px;color:var(--p-muted)}}
.ratio{{display:flex;height:14px;border-radius:7px;overflow:hidden}}
.chips{{list-style:none;margin:0 0 10px;padding:0;display:grid;grid-template-columns:1fr 1fr;gap:6px 12px}}
.chips li{{display:flex;align-items:center;gap:6px;font-size:13px;white-space:nowrap}}.chips i{{width:22px;height:22px;border-radius:5px;flex:none}}
.chips code{{font:12px ui-monospace,Menlo,Consolas,monospace}}.chips small{{color:var(--p-muted)}}
.card{{background:var(--p-surface);border:1px solid var(--p-line);border-radius:10px;padding:18px;margin-top:6px}}
.card h3{{margin:0 0 6px;font-size:17px}}.card p{{margin:0 0 10px}}.card svg{{display:block;max-width:100%;height:auto}}
.tags{{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0}}.tag{{font-size:12px;padding:3px 9px;border-radius:99px;color:var(--p-ink)}}
.muted{{color:var(--p-muted);font-size:13px}}
</style></head><body><header><h1>选一套色系：回复 {letters}</h1>
<p>{html.escape(intent) or "未提供主题"} · 每套都已过 WCAG 对比度、灰度阶与红绿色盲检查；页面只需替换 --p-* 变量即可切换。</p></header>
<div class="row">{"".join(panels)}</div></body></html>
"""


# ---------------------------------------------------------------- CLI
def add_parsers(subs):
    p = subs.add_parser("palette", help="Generate A/B/C multi-hue palettes solved for contrast and colour vision")
    p.add_argument("--brief", type=Path, help="JSON brief; reader.action, axes and comparison lists inform the palette")
    p.add_argument("--axes", help="comma list of axis=value, e.g. audience=exec,task=decide,medium=print")
    p.add_argument("--intent", default="", help="topic text used to seed the hue and infer k")
    p.add_argument("--k", default="auto", choices=("auto", "2", "3", "4"))
    p.add_argument("--count", type=int, default=3, help="schemes to return: 1-3 (A, B, C)")
    p.add_argument("--anchor", metavar="#HEX", help="brand colour whose OKLCH hue seeds every scheme")
    p.add_argument("--swatch", type=Path, metavar="FILE.html", help="write an offline side-by-side preview")
    p.add_argument("--out", type=Path)


def command(args, brief, axes, recent):
    result = generate(args.intent, axes, brief, args.k, args.count, args.anchor, recent)
    if args.swatch:
        args.swatch.write_text(swatch_html(result, args.intent), encoding="utf-8")
        result["swatch"] = str(args.swatch.resolve())
    return result
