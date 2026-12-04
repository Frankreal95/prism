// Runs in Chromium with the user's reduced-motion preference enabled.
(styleSources) => {
  const motion = new Set(), fonts = new Map(), resets = new Set();
  const globalResets = [];
  const animating = style => style && (style.animationName.split(",").some(name => name.trim() && name.trim() !== "none") ||
    /var\(/.test(style.animation));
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
      if (rule.selectorText && !guard) {
        if (animating(rule.style)) motion.add(rule.selectorText);
        if (reduce && stopped(rule.style)) {
          const sels = rule.selectorText.split(",").map(s=>s.trim());
          sels.forEach(s=>resets.add(s));
          if (["animation-name","animation-duration","animation-play-state"].some(p=>rule.style.getPropertyPriority(p)==="important"))
            globalResets.push(...sels);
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
  for (const e of document.querySelectorAll("[style]"))
    if (animating(e.style)) motion.add(e.id ? "#" + CSS.escape(e.id) : e.localName + "[style]");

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
  }
  return {motion:unguarded, voices:hasCJK ? [...fonts.values()] : []};
}
