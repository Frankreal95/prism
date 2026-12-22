// Runs in Chromium with the user's reduced-motion preference enabled.
({styleSources, diagnose}) => {
  const all = selector => [...document.querySelectorAll(selector)];
  const css = e => getComputedStyle(e);
  const visible = e => e.checkVisibility({opacityProperty:true, visibilityProperty:true});
  const label = e => e.id ? '#' + e.id : e.localName + ' ' + (e.textContent || '').trim().slice(0, 48);
  const ownText = e => [...e.childNodes].filter(n => n.nodeType === Node.TEXT_NODE).map(n => n.textContent).join('').trim();
  function intentionallyHidden(e) {
    for (let p = e; p; p = p.parentElement) {
      const s = css(p);
      if (p.matches('[hidden],[inert],[aria-hidden="true"],dialog:not([open]),.sr-only,.visually-hidden') ||
          s.display === 'none' || s.visibility !== 'visible') return true;
      const rect = p.getBoundingClientRect();
      if (rect.width <= 1 && rect.height <= 1 && (s.clip !== 'auto' || s.clipPath !== 'none' || s.overflow === 'hidden')) return true;
      if (p.matches('details:not([open])') && !p.querySelector(':scope > summary')?.contains(e)) return true;
      if (p.matches('[role="tabpanel"]')) {
        if (p.matches('[data-state="inactive"],[aria-expanded="false"],.inactive')) return true;
        const controls = p.id ? all('[role="tab"][aria-controls~="' + CSS.escape(p.id) + '"]') : [];
        const named = (p.getAttribute('aria-labelledby') || '').split(/\s+/).map(id => document.getElementById(id));
        if ([...controls, ...named].some(t => t?.matches('[role="tab"][aria-selected="false"]'))) return true;
      }
    }
    return false;
  }
  const hidden = [];
  for (const e of all('main,section,article,h1,h2,h3,[class*="reveal"],[data-reveal]')) {
    let transparent = false;
    for (let p = e; p && !transparent; p = p.parentElement) transparent = Number(css(p).opacity) === 0;
    if (!transparent || intentionallyHidden(e)) continue;
    const content = [e, ...e.querySelectorAll('*')].some(child =>
      !child.matches('style,script,template') && (ownText(child) || child.matches('img,svg,video,canvas,picture,iframe')) &&
      !intentionallyHidden(child));
    if (content) hidden.push(label(e));
  }
  // First-screen headings and lead copy must already be solid at rest; a partial fade washes out every capture.
  // "First screen" is any overlap with the full viewport in both axes, so off-canvas carousel items are exempt.
  for (const e of all('h1,h2,h3,[role="heading"],main p,article p,section p')) {
    const rect = e.getBoundingClientRect();
    const onScreen = rect.right > 0 && rect.left < innerWidth && rect.bottom > 0 && rect.top < innerHeight;
    if (!onScreen || !e.textContent.trim() || intentionallyHidden(e)) continue;
    let opacity = 1;
    for (let p = e; p; p = p.parentElement) opacity *= Number(css(p).opacity);
    if (opacity < .85 && !hidden.includes(label(e))) hidden.push(label(e));
  }

  const occlusions = [], paintSamples = [];
  function coverAt(e, x, y, text) {
    let opacity = 1;
    for (let p = e; p; p = p.parentElement) {
      const s = css(p);
      if (['fixed','sticky'].includes(s.position)) return false;
      opacity *= Number(s.opacity);
    }
    if (opacity <= .85) return false;
    const s = css(e), color = s.backgroundColor;
    const alpha = color.match(/(?:\/\s*|,\s*)([\d.]+|none)(%?)\s*\)$/);
    const transparent = color.startsWith('rgba(') || color.includes('/');
    const a = transparent ? (alpha[1] === 'none' ? 0 : Number(alpha[1]) / (alpha[2] ? 100 : 1)) : 1;
    if (opacity * a > .85) return true;
    if (s.backgroundImage !== 'none' || e.matches('img,canvas,video,svg,svg *')) {
      const parts = [];
      for (let p = e; p !== document.body && p; p = p.parentElement) {
        parts.unshift(':nth-child(' + ([...p.parentElement.children].indexOf(p) + 1) + ')');
      }
      paintSamples.push({selector:'body > ' + parts.join(' > '), x:Math.floor(x), y:Math.floor(y),
                         text, covered_by:label(e)});
    }
    return false;
  }
  // Hit testing normally ignores painted pointer-events:none overlays.
  const hitStyle = document.createElement('style');
  hitStyle.textContent = 'body, body * { pointer-events:auto!important }';
  document.head.append(hitStyle);
  try {
    for (const e of all('h1,h2,h3,p,td,th,button,a').filter(visible)) {
      for (const node of e.childNodes) {
        if (node.nodeType !== Node.TEXT_NODE || !node.textContent.trim()) continue;
        const range = document.createRange();
        range.selectNodeContents(node);
        let blocker;
        for (const r of range.getClientRects()) {
          const x = (r.left + r.right) / 2, y = (r.top + r.bottom) / 2;
          if (!r.width || !r.height || x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) continue;
          const layers = document.elementsFromPoint(x, y);
          const at = layers.indexOf(e);
          if (at < 0) continue;
          blocker = layers.slice(0, at).find(p => !p.contains(e) && !e.contains(p) && coverAt(p,x,y,node.textContent.trim().slice(0,80)));
          if (blocker) break;
        }
        if (blocker) {
          occlusions.push({text:node.textContent.trim().slice(0,80), covered_by:label(blocker)});
          break;
        }
      }
    }
  } finally {
    hitStyle.remove();
  }
  if (!diagnose) return {hidden, occlusions, paintSamples};

  const reflex = {};
  function hit(id, evidence) {
    (reflex[id] ??= []).push(evidence);
  }
  const elements = all('body *').filter(e => visible(e) && !e.closest('svg,script,style,template'));
  const headings = elements.filter(e => e.matches('h1,h2,h3,h4'));
  const textRuns = elements.filter(e => ownText(e));
  for (const e of textRuns) {
    const s = css(e), fs = parseFloat(s.fontSize), r = e.getBoundingClientRect();
    const text = s.textTransform === 'uppercase' ? ownText(e).toUpperCase() : ownText(e);
    const latin = (text.match(/\p{Script=Latin}/gu) || []).join('');
    if (fs > 15 || !(parseFloat(s.letterSpacing)/fs >= .06) || latin.length < 2 || latin !== latin.toUpperCase() ||
        e.closest('h1,h2,h3,h4,th,label,figcaption,nav a,[role="tab"],header [class*="logo" i],header [class*="wordmark" i],header .brand,header [rel="home"],header a[href="/"]')) continue;
    if (headings.some(h => {
      if (!(e.compareDocumentPosition(h) & Node.DOCUMENT_POSITION_FOLLOWING)) return false;
      const box = h.getBoundingClientRect(), gap = box.top - r.bottom;
      return gap >= -2 && gap <= 48 && r.left < box.right && box.left < r.right;
    })) hit('R-eyebrow', label(e));
  }

  let dotCount = 0;
  const stateful = '[aria-pressed],[aria-selected],[role="tab"]';
  const bullet = s => /^["']?[•·●◦∙]["']?$/.test(s);
  const dotShape = s => parseFloat(s.width) > 0 && parseFloat(s.width) <= 12 &&
    Math.abs(parseFloat(s.height) - parseFloat(s.width)) < 2 && parseFloat(s.borderRadius) > 0 &&
    s.backgroundColor !== 'rgba(0, 0, 0, 0)';
  for (const e of elements) {
    const text = e.innerText?.trim() || '';
    if (((text.match(/\s·(?=\s)/g) || []).length >= 2 &&
         [...e.children].every(child => css(child).display.startsWith('inline'))) ||
        (e.matches('a[href],a[onclick],button:enabled') && !e.closest('[inert],[aria-disabled="true"]') &&
         text.endsWith('→'))) hit('R-template-punct', label(e));
    const control = e.closest(stateful);
    if (control && (control.closest('[role="group"],[role="tablist"]') ||
        control.parentElement?.querySelectorAll(':scope > :is(' + stateful + ')').length > 1)) continue;
    const before = getComputedStyle(e, '::before'), first = e.firstElementChild;
    if (bullet(before.content) || (before.content === '""' && dotShape(before)) ||
        (first?.matches('span') && (bullet(first.textContent.trim()) || (!first.textContent.trim() && dotShape(css(first))))))
      dotCount++;
  }
  if (dotCount >= 3) hit('R-template-punct', dotCount + ' decorative dot prefixes');

  for (const h of headings.filter(e => e.matches('h1,h2'))) {
    const s = css(h), length = [...h.innerText.trim()].length;
    for (const part of h.querySelectorAll('em,i,span,strong,mark')) {
      const n = [...part.innerText.trim()].length, accent = css(part);
      if (visible(part) && n && n <= .4 * length && (accent.color !== s.color || accent.fontFamily !== s.fontFamily ||
          (accent.fontStyle !== s.fontStyle && accent.fontStyle !== 'normal'))) {
        hit('R-accent-word', label(part));
        break;
      }
    }
  }
  const numbers = textRuns.filter(e => {
    const text = e.innerText?.trim() || '';
    if (text.length > 6 || !/^0\d([\s./—-]|$)/.test(text) || e.closest('ol')) return false;
    for (let p = e; p; p = p.parentElement)
      if ([p.id, p.className, p.getAttribute('aria-label'), p.getAttribute('data-component'), ...p.getAttributeNames()]
          .some(s => /(?:time[-_ ]?line|(?:^|[\s_-])steps?(?:$|[\s_-]))/i.test(s))) return false;
    return true;
  });
  if (numbers.length >= 3) hit('R-nonseq-num', numbers.map(label).join(', '));

  const boxes = new Set(), signatures = new Map(), radii = new Set();
  for (const e of elements.filter(e => e.matches('div,section,article,aside,main,ul,li,figure,fieldset,a'))) {
    const s = css(e);
    if (s.boxShadow === 'none' && !['Top','Bottom','Left','Right'].every(side => parseFloat(s['border'+side+'Width']) > 0)) continue;
    boxes.add(e);
    const rect = e.getBoundingClientRect();
    if (rect.width && rect.height) {
      for (const corner of ['TopLeft','TopRight','BottomLeft','BottomRight']) {
        const [x, y=x] = s['border'+corner+'Radius'].split(' ');
        for (const [value, extent] of [[x, rect.width], [y, rect.height]]) {
          const px = Math.round(parseFloat(value) * (value.endsWith('%') ? extent/100 : 1));
          if (px > 0) radii.add(px);
        }
      }
    }
    for (let p = e.parentElement; p; p = p.parentElement) {
      if (boxes.has(p)) { hit('R-nested-card', label(p) + ' > ' + label(e)); break; }
    }
    if (s.boxShadow !== 'none' || parseFloat(s.borderRadius) > 0) {
      const key = s.borderRadius + ' / ' + s.boxShadow;
      signatures.set(key, (signatures.get(key) || 0) + 1);
    }
  }
  for (const [key, n] of signatures) if (n >= 6) hit('R-nested-card', n + ' cards: ' + key);
  if (radii.size > 3) hit('R-nested-card', radii.size + ' border-radius tiers: ' +
    [...radii].sort((a,b) => a-b).map(n => n+'px').join(', '));

  const crowded = [];
  for (const h of headings.filter(e => !e.matches('h1'))) {
    let compact = false;
    for (let p = h.parentElement; p && p !== document.body; p = p.parentElement) {
      const box = p.getBoundingClientRect();
      if (box.width < 200 || (boxes.has(p) && box.height < 200)) { compact = true; break; }
    }
    if (compact) continue;
    function neighbour(side) {
      for (let p = h; p && p !== document.body; p = p.parentElement)
        for (let q = p[side]; q; q = q[side]) if (visible(q) && q.getBoundingClientRect().height) return q;
    }
    const prev = neighbour('previousElementSibling'), next = neighbour('nextElementSibling');
    if (!prev || !next) continue;
    const rect = h.getBoundingClientRect(), above = rect.top - prev.getBoundingClientRect().bottom;
    const below = next.getBoundingClientRect().top - rect.bottom;
    if (above >= 0 && above < .75 * below && below - above >= 10) crowded.push(label(h));
  }
  if (crowded.length >= 2) hit('R-crowded-head', crowded.join(', '));

  const mono = family => /monospace|courier|consolas|menlo|monaco|\bmono\b/i.test(family);
  if (!mono(css(document.body).fontFamily)) {
    const labels = textRuns.filter(e => {
      const text = ownText(e), s = css(e);
      return !e.closest('code,pre,kbd,samp') && parseFloat(s.fontSize) <= 14 && mono(s.fontFamily) &&
        [...text].length <= 40 && !/[\d=+*/\\<>|&{}\[\]_:;]/u.test(text) &&
        (text.match(/\p{L}/gu) || []).length > [...text].length / 2;
    });
    if (labels.length >= 3) hit('R-mono-costume', labels.map(label).join(', '));
  }
  const motion = new Set(), transitionAll = new Set(), fonts = new Map(), resets = new Set();
  const globalResets = [];
  const animating = style => style && (style.animationName.split(",").some(name => name.trim() && name.trim() !== "none") ||
    /var\(/.test(style.animation));
  const hasTransitionAll = style => {
    if (!style || !style.transitionProperty) return false;
    const props = style.transitionProperty.split(",").map(s => s.trim().toLowerCase());
    const durs = (style.transitionDuration || "").split(",").map(s => parseFloat(s) || 0);
    return Boolean(durs.length) && props.some((p, i) => p === "all" && durs[i % durs.length] > 0);
  };
  function optIn(query) {
    return query && query.split(",").every(branch =>
      (/\(\s*prefers-reduced-motion\s*:\s*no-preference\s*\)/i.test(branch) && !/\b(?:not|or)\b/i.test(branch)) ||
      /^\s*not\s*(?:all\s+and\s*)?\(\s*prefers-reduced-motion(?:\s*:\s*reduce)?\s*\)\s*$/i.test(branch));
  }
  const reduced = q => /prefers-reduced-motion\s*(?::\s*reduce\s*)?\)/i.test(q) && matchMedia(q).matches;
  const stopped = s => s.animationName === "none" || s.animationPlayState === "paused" ||
    (s.animationDuration && s.animationDuration.split(",").every(v=>parseFloat(v)===0));
  function rules(list, guarded, inReset) {
    for (const rule of list) {
      if (rule instanceof CSSImportRule) {
        sheet(rule.styleSheet, guarded || optIn(rule.media.mediaText), inReset || reduced(rule.media.mediaText));
        continue;
      }
      const query = rule instanceof CSSMediaRule ? rule.conditionText : "";
      const guard = guarded || optIn(query);
      const reduce = inReset || reduced(query);
      if (rule.selectorText) {
        if (hasTransitionAll(rule.style)) transitionAll.add(rule.selectorText);
        if (!guard) {
          if (animating(rule.style)) motion.add(rule.selectorText);
          if (reduce && stopped(rule.style)) {
            const sels = rule.selectorText.split(",").map(s=>s.trim());
            sels.forEach(s=>resets.add(s));
            if (["animation-name","animation-duration","animation-play-state"].some(p=>rule.style.getPropertyPriority(p)==="important"))
              globalResets.push(...sels);
          }
        }
      }
      if (rule.cssRules) rules(rule.cssRules, guard, reduce);
    }
  }
  function sheet(s, guard = false, reset = false) {
    if (!s || s.disabled) return;
    let list;
    try { list = s.cssRules; }
    catch (error) {
      if (error.name !== "SecurityError" || !(s.href in styleSources)) throw error;
      const parsed = new CSSStyleSheet();
      parsed.replaceSync(styleSources[s.href]);
      list = parsed.cssRules;
    }
    rules(list, guard || optIn(s.media.mediaText), reset || reduced(s.media.mediaText));
  }
  [...document.styleSheets, ...document.adoptedStyleSheets].forEach(s => sheet(s));
  for (const e of document.querySelectorAll("[style]")) {
    const tag = e.id ? "#" + CSS.escape(e.id) : e.localName + "[style]";
    if (animating(e.style)) motion.add(tag);
    if (hasTransitionAll(e.style)) transitionAll.add(tag);
  }

  // A reduced-motion override is effective only if it actually wins the cascade.
  const unguarded = [...motion].filter(selector => {
    const pseudo = selector.match(/::(before|after)$/)?.[0] || "";
    if (!resets.size) return true;
    let nodes;
    try { nodes = document.querySelectorAll(pseudo ? selector.slice(0, -pseudo.length) : selector); }
    catch { return true; } // A nested selector cannot be proved safe outside its parent.
    if (!nodes.length) return !resets.has(selector) && !globalResets.includes("*" + pseudo);
    return [...nodes].some(e=>{const s=getComputedStyle(e,pseudo || null);return animating(s) && !stopped(s);});
  });

  // D-font-fallback: stack-aware font loading check (full non-generic prefix + document.fonts errors).
  const GENERIC_FONTS = new Set([
    "sans-serif", "serif", "monospace", "cursive", "fantasy", "system-ui",
    "ui-sans-serif", "ui-serif", "ui-monospace", "ui-rounded", "emoji", "math", "fangsong"
  ]);
  const fontFallback = [], seenFallback = new Set(), checkedFamilies = new Set();
  if (document.fonts) {
    for (const f of document.fonts) {
      if (f.status === "error") {
        const msg = "error:" + f.family;
        if (!seenFallback.has(msg)) { seenFallback.add(msg); fontFallback.push(msg); }
      }
    }
  }
  const probeCanvas = typeof OffscreenCanvas !== "undefined" ? new OffscreenCanvas(600, 80) : document.createElement("canvas");
  const probeCtx = probeCanvas.getContext("2d");
  const PROBE_TEXT = "mmmmlli Ag01 永国";
  const measureStack = stack => { probeCtx.font = "40px " + stack; return probeCtx.measureText(PROBE_TEXT).width; };
  const baseMono = probeCtx ? measureStack("monospace") : 0;
  const baseSerif = probeCtx ? measureStack("serif") : 0;
  const canProbeFonts = Boolean(probeCtx && Math.abs(baseMono - baseSerif) > 0.5);

  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node, hasCJK = /^(zh|ja|ko)\b/i.test(document.documentElement.lang);
  while (node = walker.nextNode()) {
    const e = node.parentElement, text = node.textContent.trim();
    if (!text || e.closest("script,style,template,defs,title,desc") || !e.checkVisibility({opacityProperty:true,visibilityProperty:true})) continue;
    const range = document.createRange(); range.selectNodeContents(node);
    if (!range.getClientRects().length) continue;
    if (/[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Hangul}]/u.test(text)) hasCJK = true;
    const role = e.closest("[data-voice]")?.dataset.voice ||
      (e.closest("h1,h2,h3,h4,h5,h6,[role=heading]") ? "title" :
        e.closest("code,time,output,.mono,.metric,.date,[data-metric]") || /^[\d$€£¥+−]/.test(text) ? "data" : "body");
    const family = getComputedStyle(e).fontFamily;
    const key = role + "/" + family;
    if (!fonts.has(key)) fonts.set(key, {role, family, sample:text.slice(0,48)});
    if (canProbeFonts && !checkedFamilies.has(family)) {
      checkedFamilies.add(family);
      const nonGeneric = family.split(",").map(s => s.trim()).filter(Boolean)
        .filter(p => !GENERIC_FONTS.has(p.replace(/^["']|["']$/g, "").toLowerCase()));
      if (nonGeneric.length) {
        const prefix = nonGeneric.join(", ");
        const wMono = measureStack(prefix + ", monospace");
        const wSerif = measureStack(prefix + ", serif");
        if (Math.abs(wMono - baseMono) < 0.05 && Math.abs(wSerif - baseSerif) < 0.05) {
          const msg = "fallback:" + prefix;
          if (!seenFallback.has(msg)) { seenFallback.add(msg); fontFallback.push(msg); }
        }
      }
    }
  }

  // D-placeholder-box: empty low-chroma grey boxes in media slots; exempt border-style:dashed and aria-hidden="true".
  const placeholderBoxes = [];
  const MEDIA_HINT = /\b(?:photo|image|img|hero|device|screen|cover|placeholder|mockup|media|thumbnail|avatar|banner|figure)\b/i;
  const parseRgba = color => {
    const m = color && color.match(/rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)/i);
    if (!m) return null;
    const a = m[4] === undefined ? 1 : (m[4].endsWith("%") ? parseFloat(m[4]) / 100 : parseFloat(m[4]));
    return {r: +m[1], g: +m[2], b: +m[3], a};
  };
  for (const e of elements) {
    if (e.matches("img,svg,video,canvas,picture,iframe,input,textarea,select,button,hr,br,script,style,template")) continue;
    if (e.getAttribute("aria-hidden") === "true" || e.closest('[aria-hidden="true"]')) continue;
    const r = e.getBoundingClientRect();
    if (r.width < 100 || r.height < 80 || (e.textContent || "").trim()) continue;
    if (e.querySelector("img,svg,video,canvas,picture,iframe")) continue;
    const s = css(e);
    if (s.backgroundImage !== "none") continue;
    if ([s.borderTopStyle, s.borderRightStyle, s.borderBottomStyle, s.borderLeftStyle].includes("dashed")) continue;
    const bg = parseRgba(s.backgroundColor);
    if (!bg || bg.a <= 0.05) continue;
    const mx = Math.max(bg.r, bg.g, bg.b), mn = Math.min(bg.r, bg.g, bg.b);
    if (mx - mn >= 14 || mn > 250) continue;
    const hintText = [e.id, typeof e.className === "string" ? e.className : "",
      e.getAttribute("aria-label") || "", e.getAttribute("data-asset") || "",
      e.getAttribute("data-role") || "", e.getAttribute("data-testid") || ""].join(" ").replace(/[_-]+/g, " ");
    if (e.getAttribute("role") === "img" || MEDIA_HINT.test(hintText)) {
      placeholderBoxes.push(label(e) + " (" + Math.round(r.width) + "x" + Math.round(r.height) + ")");
    }
  }

  // D-overlay-overscroll: scrollable modals, drawers and overlays missing overscroll-behavior: contain.
  const overlayOverscroll = [];
  for (const e of all('dialog, [role="dialog"], [role="alertdialog"], aside, .drawer, .modal, [data-overlay]').filter(visible)) {
    const s = css(e);
    const scrollY = ["auto", "scroll"].includes(s.overflowY) && e.scrollHeight > e.clientHeight + 4;
    const scrollX = ["auto", "scroll"].includes(s.overflowX) && e.scrollWidth > e.clientWidth + 4;
    if (!scrollY && !scrollX) continue;
    const badY = scrollY && !["contain", "none"].includes(s.overscrollBehaviorY);
    const badX = scrollX && !["contain", "none"].includes(s.overscrollBehaviorX);
    if (badY || badX) overlayOverscroll.push(label(e));
  }

  return {
    hidden, occlusions, paintSamples, reflex, motion:unguarded, voices:hasCJK ? [...fonts.values()] : [],
    fontFallback, placeholderBoxes, transitionAll:[...transitionAll], overlayOverscroll
  };
}
