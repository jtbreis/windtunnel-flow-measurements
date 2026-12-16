/* Shared by the measurement, calibration and velocity pages. */
export const $ = (s, root = document) => root.querySelector(s);
export const $$ = (s, root = document) => [...root.querySelectorAll(s)];

/** el("td", {class: "num"}, "text", child) — text is always inserted as text, never as HTML. */
export function el(tag, attrs = {}, ...children) {
  const node = /^(svg|g|line|path|circle|rect|text)$/.test(tag)
    ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k in node && !(node instanceof SVGElement) && k !== "list") node[k] = v;
    else node.setAttribute(k === "className" ? "class" : k, v);
  }
  node.append(...children.filter(c => c != null));
  return node;
}

export async function api(path, method = "GET", body) {
  const options = method === "GET" ? {} :
    { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) };
  let r;
  try { r = await fetch("/api/" + path, options); }
  catch { throw new Error("The web interface is not responding. Is the container still running?"); }
  const data = await r.json();
  if (!r.ok) {
    throw new Error(Array.isArray(data.detail)
      ? data.detail.map(d => {
          const where = d.loc.slice(1).filter(x => x !== "config")
            .map(x => typeof x === "number" ? x + 1 : x.replaceAll("_", " ")).join(" ");
          return (where ? where + ": " : "") + d.msg.replace("Value error, ", "");
        }).join("\n")
      : data.detail);
  }
  return data;
}

export const fmt = (v, digits = 3) => v == null || !isFinite(v) ? "–" : v.toFixed(digits);
export function ticks(min, max, count = 4) {
  const raw = (max - min) / count, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map(m => m * mag).find(s => s >= raw);
  const out = [];
  for (let v = Math.ceil(min / step - 1e-9) * step; v <= max + step * 1e-6; v += step) out.push(v);
  return { out, digits: Math.max(0, -Math.floor(Math.log10(step) + 1e-9)) };
}
