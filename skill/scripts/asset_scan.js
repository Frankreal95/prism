async assets => {
  const visible = e => e.checkVisibility({opacityProperty:true,visibilityProperty:true});
  // Match the text walker in DOM_SCAN: a display:contents node can own painted text without a box.
  const textVisible = e => visible(e) || (getComputedStyle(e).display==='contents' &&
    getComputedStyle(e).visibility==='visible' && e.parentElement && textVisible(e.parentElement));
  const docWidth = document.documentElement.scrollWidth, docHeight = document.documentElement.scrollHeight;
  function box(r) {
    return [r.left+scrollX, r.top+scrollY, r.right+scrollX, r.bottom+scrollY];
  }
  const intersects = (a,b) => a[0]<b[2] && a[2]>b[0] && a[1]<b[3] && a[3]>b[1];
  const shown = e => visible(e) && e.getBoundingClientRect().width>0 && e.getBoundingClientRect().height>0 &&
    intersects(box(e.getBoundingClientRect()),[0,0,docWidth,docHeight]);
  const paint = document.createElement("canvas").getContext("2d", {willReadFrequently:true});
  const alphas = new Map();
  function hasInk(color) {
    if (!alphas.has(color)) {
      paint.clearRect(0,0,1,1); paint.fillStyle=color; paint.fillRect(0,0,1,1);
      alphas.set(color,paint.getImageData(0,0,1,1).data[3]);
    }
    return alphas.get(color)>0;
  }
  const pictures = [...document.body.querySelectorAll("*")].filter(e => {
    if (!shown(e)) return false;
    const url = e.currentSrc || e.getAttribute("href") || getComputedStyle(e).backgroundImage;
    return (e.matches("img,svg image") || /url\(/.test(getComputedStyle(e).backgroundImage)) &&
      !/\.svg(?:[?#")]|$)|data:image\/svg\+xml/i.test(url);
  });
  function visibleText(scope) {
    const walker = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT), words = [];
    let node;
    while (node=walker.nextNode()) {
      const e = node.parentElement;
      if (e.closest("script,style,template,title,desc,defs") || !textVisible(e)) continue;
      const ink = getComputedStyle(e).webkitTextFillColor;
      if (!hasInk(ink)) continue;
      const range = document.createRange(); range.selectNodeContents(node);
      let clip = [0,0,docWidth,docHeight];
      for (let p=e; p; p=p.parentElement) {
        const css=getComputedStyle(p), bounds=box(p.getBoundingClientRect());
        if (/rect\(0px,? 0px,? 0px,? 0px\)|inset\(50%\)/.test(css.clip+" "+css.clipPath)) {clip=null; break;}
        if (/(clip|hidden|auto|scroll)/.test(css.overflowX)) {
          clip[0]=Math.max(clip[0],bounds[0]); clip[2]=Math.min(clip[2],bounds[2]);
        }
        if (/(clip|hidden|auto|scroll)/.test(css.overflowY)) {
          clip[1]=Math.max(clip[1],bounds[1]); clip[3]=Math.min(clip[3],bounds[3]);
        }
      }
      if (clip && clip[2]>clip[0] && clip[3]>clip[1] && [...range.getClientRects()].some(r =>
          r.width>0 && r.height>0 && intersects(box(r),clip))) words.push(node.textContent);
    }
    return words.join(" ").replace(/\s+/g," ").trim();
  }
  const matched = new Map(), bindings = [];
  for (const asset of assets) {
    const selector = asset.selector || ("#" + CSS.escape(asset.id) + ",[data-asset=" + CSS.escape(asset.id) + "]");
    const targets = [...document.querySelectorAll(selector)];
    const found = pictures.filter(pic => targets.some(el=>el===pic || el.contains(pic)));
    if (found.length!==1 || matched.has(found[0])) {
      bindings.push({id:asset.id, problem:found.length ? "ambiguous_asset" : "asset_not_found"});
      continue;
    }
    const pic = found[0]; matched.set(pic,asset.id);
    try {
      if (pic.matches("img")) {pic.loading="eager"; await pic.decode();}
      else {
        const urls = pic.matches("svg image") ? [pic.href.baseVal] :
          [...getComputedStyle(pic).backgroundImage.matchAll(/url\("([^"]+)"\)/g)].map(m=>m[1]);
        await Promise.all(urls.map(url=>{const img=new Image(); img.src=url; return img.decode();}));
      }
    } catch {bindings.push({id:asset.id,problem:"broken_asset"}); continue;}
    const scope = asset.caption_selector ? document.querySelector(asset.caption_selector) : pic.closest("figure") || document.body;
    bindings.push({id:asset.id, text:scope ? visibleText(scope) : ""});
  }
  const images = pictures.map((pic,i) => ({id:matched.get(pic) || pic.id || "image-"+(i+1),
    bound:matched.has(pic), box:box(pic.getBoundingClientRect())}));
  const runs = [], walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node, index=0;
  while (node=walker.nextNode()) {
    const e=node.parentElement, text=node.textContent.trim();
    if (!text || !textVisible(e) || e.closest("script,style,template,defs,title,desc")) continue;
    const svg = !!e.closest("svg");
    if (svg && !e.closest("text")) continue;
    const range=document.createRange(); range.selectNodeContents(node);
    const boxes=[...range.getClientRects()].filter(r=>r.width>0 && r.height>0).map(box);
    if (!boxes.length) continue;
    const ink = svg ? null : index++;
    const overlaps=images.filter(im=>boxes.some(b=>intersects(b,im.box)));
    if (!overlaps.length) continue;
    let opacity=1;
    for (let p=e; p; p=p.parentElement) opacity*=Number(getComputedStyle(p).opacity);
    runs.push({index:ink,text,boxes,opacity,images:overlaps});
  }
  return {bindings,images,runs};
}
