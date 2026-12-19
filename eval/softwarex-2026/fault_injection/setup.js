import { JSDOM } from 'jsdom';
const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', { pretendToBeVisual: true });
const w = dom.window;
for (const k of ['window','document','navigator','HTMLElement','SVGElement','Element','Node','getComputedStyle','requestAnimationFrame','cancelAnimationFrame','MutationObserver']) {
  try { globalThis[k] = w[k]; } catch {}
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
w.document.fonts = { load: async () => [] };
const origCreate = w.document.createElement.bind(w.document);
w.document.createElement = (tag, ...a) => {
  const el = origCreate(tag, ...a);
  if (String(tag).toLowerCase() === 'canvas') el.getContext = () => ({ font: '12px sans', measureText(t) { const px = +((this.font.match(/(\d+(?:\.\d+)?)px/) || [0, 12])[1]); return { width: String(t).length * px * 0.55 }; } });
  return el;
};
