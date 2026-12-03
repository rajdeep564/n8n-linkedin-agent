// Executed in Edge's page context. Coordinates throughout are CSS pixels
// in viewport space, including transforms on SVG children and ancestors.
module.exports = function measureSlide() {
  const errors = [];
  const violations = (rule, element, detail) => errors.push({ rule, element, detail });
  const names = new WeakMap();
  const box = r => ({ left: r.left, top: r.top, right: r.right, bottom: r.bottom });
  const outside = (a, b) => a.left < b.left - .75 || a.right > b.right + .75 ||
                              a.top < b.top - .75 || a.bottom > b.bottom + .75;
  const slides = [...document.querySelectorAll('[data-slide]')];
  if (slides.length !== 1) throw Error('Expected exactly one [data-slide] in the preview');
  const slide = slides[0];
  const bounds = box(slide.getBoundingClientRect());
  const size = [slide.getBoundingClientRect().width, slide.getBoundingClientRect().height];
  if (size[0] !== 1080 || size[1] !== 1350)
    violations('slide-size', 'canvas', size.join(' × '));
  const normalize = s => s.replace(/\s+/gu, ' ').trim();
  const visible = e => e.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });
  const textElements = [...slide.querySelectorAll('[data-text]')].filter(visible);
  if (!textElements.length) violations('text-coverage', 'canvas', 'No measurable text');
  const rectangles = [];
  const proseElements = [...slide.querySelectorAll('[data-prose]')].filter(e =>
    visible(e) && !e.parentElement.closest('[data-prose]'));
  const proseWords = (proseElements.map(e=>e.textContent).join(' ').match(/[\p{L}\p{N}]+(?:['’-][\p{L}\p{N}]+)*/gu) || []).length;
  if (proseWords > 35) violations('prose-budget', 'canvas', proseWords + ' words (maximum 35)');
  const codeElements = [...slide.querySelectorAll('pre,[data-code]')].filter(e =>
    visible(e) && !e.parentElement.closest('pre,[data-code]'));
  let codeLines = 0;
  for (const item of codeElements) {
    if (item instanceof SVGElement) {
      const lines = item.querySelectorAll('[data-code-line]').length;
      if (!lines) violations('code-coverage', 'code', 'SVG code block needs explicit lines');
      codeLines += lines;
    } else {
      const text = item.innerText.trim();
      codeLines += text ? text.split(/\r?\n/).length : 0;
    }
  }
  if (codeLines > 10) violations('code-budget', 'code', codeLines + ' lines (maximum 10)');
  const walker = document.createTreeWalker(slide, NodeFilter.SHOW_TEXT);
  const observedSizes = [], missingAnnotations = [];
  const checkedFonts = new Set();
  function record(el, owner, r) {
    if (!r || r.right<=r.left || r.bottom<=r.top) return;
    const name = names.get(owner);
    rectangles.push({ owner, rect:r, name });
    if (outside(r, bounds)) violations('outside-slide', name, 'Text extends beyond slide boundary');
    for (let a=el; a && a!==slide; a=a.parentElement) {
      const style=getComputedStyle(a);
      const clipX=/hidden|clip|auto|scroll/.test(style.overflowX);
      const clipY=/hidden|clip|auto|scroll/.test(style.overflowY);
      if (!(clipX || clipY)) continue;
      const b=a.getBoundingClientRect();
      if ((clipX && (r.left<b.left-.75 || r.right>b.right+.75)) ||
          (clipY && (r.top<b.top-.75 || r.bottom>b.bottom+.75))) {
        violations('ancestor-clip',name,'Clipped by '+a.tagName+(a.id?'#'+a.id:''));
        break;
      }
    }
  }
  textElements.forEach((e,i)=>names.set(e,e.id||normalize(e.textContent).slice(0,58)||'text '+i));
  for (let node=walker.nextNode(); node; node=walker.nextNode()) {
    const el=node.parentElement;
    if (!el || !normalize(node.textContent) || el.closest('defs,style,script,metadata,title,desc,[aria-hidden="true"]')) continue;
    // SVG text elements sometimes have no CSS box, hence check their style directly.
    const isSVG=el instanceof SVGElement;
    if (!isSVG && !visible(el)) continue;
    if (isSVG && (getComputedStyle(el).visibility==='hidden' || !el.getScreenCTM?.())) continue;
    const owner=el.closest('[data-text]');
    if (!owner) { missingAnnotations.push(normalize(node.textContent).slice(0,50)); continue; }
    if (!names.has(owner)) names.set(owner, owner.id||normalize(owner.textContent).slice(0,58));
    const css=getComputedStyle(el);
    const matrix=isSVG && el.getScreenCTM();
    const fontScale=matrix ? Math.hypot(matrix.c,matrix.d) : 1;
    const fontPx=parseFloat(css.fontSize)*fontScale;
    observedSizes.push(fontPx);
    if (fontPx<29.99) violations('min-font',names.get(owner),fontPx.toFixed(2)+'px (minimum 30px)');
    const firstFamily=css.fontFamily.split(',')[0].replace(/['"]/g,'').trim();
    const face=[...document.fonts].filter(f=>f.family.replace(/['"]/g,'').trim()===firstFamily);
    if (face.length) {
      checkedFonts.add(firstFamily);
      if (!face.some(f=>f.status==='loaded')) violations('font-load',names.get(owner),firstFamily+' not loaded');
    }
    if (isSVG && el.getBBox && matrix) {
      const b=el.getBBox();
      const points=[[b.x,b.y],[b.x+b.width,b.y],[b.x,b.y+b.height],[b.x+b.width,b.y+b.height]]
        .map(([x,y])=>new DOMPoint(x,y).matrixTransform(matrix));
      const xs=points.map(p=>p.x), ys=points.map(p=>p.y);
      record(el,owner,{left:Math.min(...xs),right:Math.max(...xs),top:Math.min(...ys),bottom:Math.max(...ys)});
    } else {
      const range=document.createRange();
      range.selectNodeContents(node);
      for (const line of range.getClientRects()) record(el,owner,box(line));
    }
  }
  for (const text of missingAnnotations) violations('text-coverage',text,'Visible text lacks [data-text]');
  const pairs=new Set();
  for (let i=0;i<rectangles.length;i++) for (let j=i+1;j<rectangles.length;j++) {
    const a=rectangles[i], b=rectangles[j];
    if (a.owner===b.owner) continue;
    const width = Math.min(a.rect.right,b.rect.right)-Math.max(a.rect.left,b.rect.left);
    const height = Math.min(a.rect.bottom,b.rect.bottom)-Math.max(a.rect.top,b.rect.top);
    if (width<=.75 || height<=.75) continue;
    const key=a.name+' × '+b.name;
    if (!pairs.has(key)) violations('text-overlap',key,width.toFixed(1)+' × '+height.toFixed(1)+'px');
    pairs.add(key);
  }
  const routes=[...slide.querySelectorAll('[data-route]')];
  for (const route of routes) {
    const len=route.getTotalLength(), matrix=route.getScreenCTM();
    const steps=Math.ceil(len*Math.max(Math.hypot(matrix.a,matrix.b),Math.hypot(matrix.c,matrix.d))/2);
    const hits=new Set();
    for (let s=0;s<=steps;s++) {
      const point=route.getPointAtLength(steps ? len*s/steps : 0).matrixTransform(matrix);
      for (const {owner,rect,name} of rectangles) {
        if (route.id && (owner.dataset.allowRoute||'').split(/\s+/).includes(route.id)) continue;
        if (point.x>rect.left+.75 && point.x<rect.right-.75 && point.y>rect.top+.75 && point.y<rect.bottom-.75)
          hits.add(name);
      }
    }
    for (const name of hits) violations('route-text-overlap',name,'Crossed by '+(route.id||'an SVG route'));
  }
  return { size, textBlocks:textElements.length, textFragments:rectangles.length, proseWords, codeLines,
    minimumFontPx: Math.min(...observedSizes), loadedUsedWebFonts:[...checkedFonts], routes:routes.length,
    errors, pass: errors.length===0 };
}
