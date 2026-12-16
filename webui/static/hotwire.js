/* Hot-wire calibration page and hot-wire velocity page. */
import { $, $$, el, api, fmt, ticks } from "./common.js";

const PAGES = ["measure", "record", "calibration", "processing"];
let app, recordings = [], calibrations = {}, wanted = null; // wanted: recording to open on the calibration page

export const page = () => PAGES.includes(location.hash.slice(1)) ? location.hash.slice(1) : "measure";
export function openCalibration(file) { wanted = file; location.hash = "calibration"; }
function showPage() {
  const open = page();
  $("#page-measure").hidden = !["measure", "record"].includes(open); // both show the live signal and the controls
  $$("[data-page]").forEach(e => e.hidden = e.dataset.page !== open);
  for (const p of ["calibration", "processing"]) $(`#page-${p}`).hidden = p !== open;
  $$("nav a").forEach(a => a.hash === "#" + open ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  dispatchEvent(new Event("pageopened"));
  if (["calibration", "processing"].includes(open)) refresh(open);
}

/** Fill a select and keep the previous choice if it is still there. items: [[value, text]] */
function fill(select, items, wanted = select.value) {
  select.replaceChildren(...items.map(([value, text]) => el("option", { value, selected: value === wanted }, text)));
  select.disabled = !items.length;
}
const strings = list => list.map(v => [v, v]);

/* ---------- plot ---------- */
/** layers: [{kind: "line"|"dots"|"band", cls, points: [[x, y, y2?]]}]; tip: [{x, title, text}] */
export function plot(box, { layers, tip, xLabel, yLabel, height = 300, log = false, zero = false }) {
  const width = Math.max(260, box.clientWidth), left = 62, right = 14, top = 24, bottom = 40;
  const t = log ? Math.log10 : v => v;
  const visible = l => l.points.filter(p => !log || (p[0] > 0 && p[1] > 0));
  const all = layers.flatMap(visible);
  const xs = all.map(p => t(p[0])), ys = all.flatMap(p => p.slice(1).map(t));
  const min = v => v.reduce((a, b) => Math.min(a, b)), max = v => v.reduce((a, b) => Math.max(a, b));
  let x0 = min(xs), x1 = max(xs), y0 = zero ? 0 : min(ys), y1 = max(ys);
  const px = (x1 - x0 || 1) * 0.03, py = (y1 - y0 || 1) * 0.06;
  x0 -= px; x1 += px; y1 += py;
  if (!zero) y0 -= py;
  const X = v => left + (t(v) - x0) / (x1 - x0) * (width - left - right);
  const Y = v => top + (y1 - t(v)) / (y1 - y0) * (height - top - bottom);
  const svg = el("svg", { height, viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": `${yLabel} against ${xLabel}`, style: "--c: var(--s0)" });
  const scale = (a, b, n) => {
    if (!log) { const s = ticks(a, b, n); return s.out.map(v => [v, v.toFixed(s.digits)]); }
    const out = [], every = Math.ceil((b - a) / 7);
    for (let d = Math.ceil(a); d <= b; d += every) out.push([10 ** d, Math.abs(d) > 3 ? `1e${d}` : String(+(10 ** d).toPrecision(1))]);
    return out;
  };
  for (const [v, text] of scale(y0, y1, 5)) svg.append(el("line", { class: "grid", x1: left, x2: width - right, y1: Y(v), y2: Y(v) }),
    el("text", { x: left - 6, y: Y(v) + 4, "text-anchor": "end" }, text));
  for (const [v, text] of scale(x0, x1, 7)) svg.append(el("text", { x: X(v), y: height - bottom + 16, "text-anchor": "middle" }, text));
  svg.append(el("text", { x: 0, y: 12 }, yLabel), el("text", { x: (left + width - right) / 2, y: height - 4, "text-anchor": "middle" }, xLabel));
  const path = points => points.map((p, i) => `${i ? "L" : "M"}${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join("");
  for (const l of layers) {
    const points = visible(l);
    if (l.kind === "dots") svg.append(...points.map(p => el("circle", { class: l.cls, cx: X(p[0]), cy: Y(p[1]), r: 5 })));
    else if (l.kind === "band") svg.append(el("path", { class: "band", d: path(points) + path(points.map(p => [p[0], p[2]]).reverse()).replace("M", "L") + "Z" }));
    else svg.append(el("path", { class: l.cls, d: path(points) }));
  }
  const cross = el("line", { class: "cross", y1: top, y2: height - bottom, visibility: "hidden" });
  svg.append(cross);
  svg.onpointermove = e => {
    const mx = e.clientX - svg.getBoundingClientRect().left;
    const p = tip.reduce((a, b) => Math.abs(X(b.x) - mx) < Math.abs(X(a.x) - mx) ? b : a);
    cross.setAttribute("x1", X(p.x)); cross.setAttribute("x2", X(p.x)); cross.setAttribute("visibility", "visible");
    const note = $("#tooltip");
    note.replaceChildren(el("b", {}, p.title), p.text);
    note.hidden = false;
    note.style.left = Math.min(e.clientX + 14, innerWidth - note.offsetWidth - 8) + "px";
    note.style.top = Math.max(4, e.clientY - note.offsetHeight - 10) + "px";
  };
  svg.onpointerleave = () => { $("#tooltip").hidden = true; cross.setAttribute("visibility", "hidden"); };
  box.replaceChildren(svg);
}

/* ---------- calibration page ---------- */
// chosen: labels of the ticked points, null until the user changes one
let fit, chosen = null, automaticZero = true, request = 0;

const recording = id => recordings.find(r => r.name === $(id).value);
const body = () => ({
  file: $("#cal-file").value, hotwire: $("#cal-hotwire").value, reference: $("#cal-reference").value,
  reference_sensor: $("#cal-sensor").value, model: $("#cal-model").value, degree: Number($("#cal-degree").value), use: chosen,
  automatic_zero: automaticZero, zero: automaticZero || !$("#cal-zero").value ? null : $("#cal-zero").value.slice(1),
});

function calibrationFileChanged() {
  const r = recording("#cal-file");
  fill($("#cal-hotwire"), strings(r?.hotwires ?? []));
  fill($("#cal-reference"), strings(r?.pressures ?? []));
  $("#cal-sensor").value = "";
  chosen = null;
  automaticZero = true;
  return updateFit();
}

async function updateFit() {
  const mine = ++request, king = $("#cal-model").value === "king";
  $("#cal-saved").textContent = "";
  $("#cal-save").disabled = true;
  $("#cal-degree-label").hidden = king;
  $("#cal-model-hint").textContent = king ? "E² = A + B·Uⁿ. Only for the unamplified bridge voltage."
    : "Velocity as a polynomial in the voltage. Works for both signals, and is the one to use for the amplified one.";
  if (!recording("#cal-file")) {
    $("#cal-error").textContent = "No recording has both a hot wire and a pitot tube at 4 or more points yet.";
    return;
  }
  $("#cal-busy").textContent = "Reading…";
  try {
    const next = await api("calibration-fit", "POST", body());
    if (mine !== request) return; // a newer request is on its way
    fit = next;
    drawFit();
  } catch (e) {
    if (mine !== request) return;
    fit = null;
    $("#cal-error").textContent = e.message;
    for (const id of ["#cal-warnings", "#cal-chart", "#cal-points", "#cal-equation"]) $(id).replaceChildren();
  } finally {
    if (mine === request) $("#cal-busy").textContent = "";
  }
}

function equation(c) {
  const n = v => String(+v.toPrecision(5));
  if (c.model === "king") return `E² = ${n(c.coefficients.A)} + ${n(c.coefficients.B)} · U^${fmt(c.coefficients.n, 3)}`;
  return "U = " + c.coefficients.map((v, i) => i ? `${v < 0 ? " − " : " + "}${n(Math.abs(v))} E${i > 1 ? "^" + i : ""}` : n(v)).join("");
}

function drawFit() {
  const { points } = fit, used = points.filter(p => p.used), out = points.filter(p => !p.used);
  $("#cal-error").textContent = fit.fit_error ? fit.fit_error + "." : "";
  $("#cal-warnings").replaceChildren(...[...(fit.simulated ? ["This recording is simulated."] : []), ...fit.warnings].map(w => el("li", {}, w)));
  // values start with "=" so that "no correction" can be the empty one
  fill($("#cal-zero"), [["", "No correction"], ...points.map(p => ["=" + p.label, `Subtract the pressure at ${p.label}`])],
    fit.zero == null ? "" : "=" + fit.zero);
  plot($("#cal-chart"), {
    layers: [...(fit.curve ? [{ kind: "line", cls: "fit", points: fit.curve }] : []),
      { kind: "dots", cls: "out", points: out.map(p => [p.volts, p.velocity]) },
      { kind: "dots", cls: "dot", points: used.map(p => [p.volts, p.velocity]) }],
    tip: points.map(p => ({ x: p.volts, title: p.label, text: `${fmt(p.volts)} V, ${fmt(p.velocity)} m/s${p.used ? "" : ", left out"}` })),
    xLabel: `${fit.hotwire} (V)`, yLabel: "Pitot velocity (m/s)", height: 340,
  });
  $("#cal-chart").prepend(el("div", { className: "legend" }, el("span", {}, "Used"),
    ...(out.length ? [el("span", { className: "out" }, "Left out")] : []), ...(fit.curve ? [el("span", { className: "fit" }, "Fit")] : [])));
  $("#cal-equation").textContent = fit.curve
    ? `${equation(fit)}. Typical error ${fmt(fit.rms_error)} m/s. Valid from ${fmt(fit.voltage_range[0])} to ${fmt(fit.voltage_range[1])} V, `
      + `${fmt(fit.velocity_range[0], 2)} to ${fmt(fit.velocity_range[1], 2)} m/s.` : "";
  const toggle = p => e => {
    chosen = points.filter(q => q === p ? e.target.checked : q.used).map(q => q.label);
    updateFit();
  };
  $("#cal-points").replaceChildren(
    el("thead", {}, el("tr", {}, el("th", {}, "Use"), el("th", {}, "Point"),
      ...["Pitot (Pa)", "Velocity (m/s)", "Hot wire (V)", "Fit error (m/s)", "At limit"].map(x => el("th", { className: "num" }, x)))),
    el("tbody", {}, ...points.map(p => el("tr", {},
      el("td", {}, el("input", { type: "checkbox", checked: p.used, ariaLabel: `Use ${p.label}`, onchange: toggle(p) })),
      el("td", {}, p.label), el("td", { className: "num" }, fmt(p.pressure - fit.offset, 2)), el("td", { className: "num" }, fmt(p.velocity)),
      el("td", { className: "num" }, fmt(p.volts)), el("td", { className: "num" }, fmt(p.error)),
      el("td", { className: "num" }, p.clipped > 0 ? `${fmt(100 * p.clipped, p.clipped < 0.01 ? 2 : 0)}%` : "")))));
  $("#cal-save").disabled = !fit.curve;
}

async function saveCalibration() {
  const name = $("#cal-name").value.trim();
  try {
    if (!name) throw new Error("Enter a name first.");
    if (calibrations[name] && !confirm(`Replace the calibration “${name}”?`)) return;
    await api(`calibrations/${encodeURIComponent(name)}`, "PUT", body());
    await calibrationsChanged();
    $("#cal-saved").textContent = `Saved “${name}”. You can now choose it for a hot wire on Measure and Hot-wire velocity.`;
  } catch (e) { $("#cal-saved").textContent = e.message; }
}

async function deleteCalibration(name) {
  if (!confirm(`Delete the calibration “${name}”?`)) return;
  try {
    await api(`calibrations/${encodeURIComponent(name)}`, "DELETE");
    await calibrationsChanged();
  } catch (e) { $("#cal-saved").textContent = e.message; }
}

async function calibrationsChanged() {
  calibrations = await api("calibrations");
  await app.calibrationsChanged();
  listCalibrations();
}

function listCalibrations() {
  const rows = Object.entries(calibrations).map(([name, c]) => el("tr", {},
    el("td", {}, name, el("br"), el("small", {}, `${c.hotwire}, ${fmt(c.velocity_range[0], 1)} to ${fmt(c.velocity_range[1], 1)} m/s, recorded ${c.recorded.slice(0, 10)}`)),
    el("td", { className: "num" }, el("button", { type: "button", onclick: () => deleteCalibration(name) }, "Delete"))));
  $("#cal-list").replaceChildren(...(rows.length ? rows : [el("tr", {}, el("td", {}, "None yet."))]));
}

/* ---------- velocity page ---------- */
let processed = null, job = 0;

function processingFileChanged() {
  const r = recording("#pro-file");
  fill($("#pro-point"), (r?.points ?? []).map(p => [p.group, p.label]));
  fill($("#pro-hotwire"), strings(r?.hotwires ?? []));
  return updateProcessing();
}

async function updateProcessing() {
  const mine = ++job, c = calibrations[$("#pro-calibration").value], r = recording("#pro-file");
  let next = null, problem = "";
  $("#pro-hint").textContent = c ? `Made from ${c.file}, ${fmt(c.velocity_range[0], 2)} to ${fmt(c.velocity_range[1], 2)} m/s.` : "";
  if (!r) problem = "There is no recording with a hot wire yet.";
  else if (!c) problem = Object.keys(calibrations).length ? "Choose a calibration." : "Save a calibration on the Fit calibration page first.";
  else {
    $("#pro-busy").textContent = "Processing…";
    try {
      next = await api("process?" + new URLSearchParams({ file: r.name, point: $("#pro-point").value,
        hotwire_channel: $("#pro-hotwire").value, calibration: $("#pro-calibration").value }));
      if (!next.stats) problem = "Almost no sample is inside the calibrated voltages, so there is no velocity to show.";
    } catch (e) { problem = e.message; }
  }
  if (mine !== job) return; // a newer choice is being processed
  $("#pro-busy").textContent = "";
  $("#pro-error").textContent = problem;
  processed = next;
  drawProcessing();
}

function drawProcessing() {
  const d = processed, s = d?.stats;
  $("#pro-warnings").replaceChildren(...(d?.warnings ?? []).map(w => el("li", {}, w)));
  $$("[data-result]").forEach(e => e.hidden = !s);
  $("#pro-trace").replaceChildren();
  $("#pro-stats").replaceChildren();
  if (!s) return;
  const tile = (name, value, unit, title = "") => el("div", { title }, el("dt", {}, name), el("dd", {}, value, el("small", {}, ` ${unit}`)));
  const scaled = (v, by, digits) => fmt(v == null ? null : v * by, digits);
  $("#pro-stats").append(
    tile("Mean velocity", fmt(s.mean), "m/s"), tile("Fluctuation (rms)", fmt(s.rms), "m/s"),
    tile("Turbulence intensity", scaled(s.intensity, 100, 1), "%"),
    tile("Integral time scale", scaled(s.integral_time, 1000, 1), "ms", "Autocorrelation integrated to its first zero crossing"),
    tile("Integral length scale", scaled(s.integral_length, 1000, 1), "mm", "Time scale × mean velocity (Taylor’s hypothesis)"),
    tile("Skewness", fmt(s.skewness, 2), ""), tile("Flatness", fmt(s.flatness, 2), "", "3 for a normal distribution"));
  plot($("#pro-trace"), {
    layers: [{ kind: "band", points: d.trace.map(p => [p[0], p[2], p[3]]) }, { kind: "line", cls: "trace", points: d.trace }].map((l, i) => i ? { ...l, points: l.points.map(p => [p[0], p[1]]) } : l),
    tip: d.trace.map(p => ({ x: p[0], title: `${fmt(p[1])} m/s`, text: `${fmt(p[0], 2)} s, ${fmt(p[2], 2)} to ${fmt(p[3], 2)} m/s` })),
    xLabel: "Time (s)", yLabel: "Velocity (m/s). Line: average, shading: minimum to maximum",
  });
  plot($("#pro-histogram"), {
    layers: [{ kind: "band", points: d.histogram.map(p => [p[0], 0, p[1]]) }, { kind: "line", cls: "trace", points: d.histogram }], zero: true, height: 260,
    tip: d.histogram.map(p => ({ x: p[0], title: `${fmt(p[0])} m/s`, text: `density ${fmt(p[1])} s/m` })),
    xLabel: "Velocity (m/s)", yLabel: "Probability density (s/m)",
  });
  plot($("#pro-spectrum"), {
    layers: [{ kind: "line", cls: "trace", points: d.spectrum }], log: true,
    tip: d.spectrum.map(p => ({ x: p[0], title: `${p[1].toExponential(2)} m²/s²/Hz`, text: `${p[0].toPrecision(4)} Hz` })),
    xLabel: "Frequency (Hz)", yLabel: "Power spectral density (m²/s²/Hz)",
  });
}

/* ---------- wiring ---------- */
async function refresh(open) {
  const short = open === "calibration" ? "cal" : "pro", busy = $(`#${short}-busy`);
  busy.textContent = "Looking through the recordings…";
  try { [recordings, calibrations] = await Promise.all([api("recordings"), api("calibrations")]); }
  catch (e) { $(`#${short}-error`).textContent = e.message; return; }
  finally { busy.textContent = ""; }
  const select = $(`#${short}-file`), before = select.value;
  if (open === "calibration") {
    fill(select, strings(recordings.filter(r => r.pressures.length && r.points.length >= 4).map(r => r.name)), wanted ?? before);
    wanted = null;
    listCalibrations();
    if (select.value !== before || !fit) await calibrationFileChanged(); else drawFit();
  } else {
    fill(select, strings(recordings.map(r => r.name)));
    fill($("#pro-calibration"), [["", "Choose a calibration"], ...strings(Object.keys(calibrations))]);
    await (select.value !== before ? processingFileChanged() : updateProcessing());
  }
}

export function initHotwire(shared) {
  app = shared;
  fill($("#cal-sensor"), [["", "As recorded"], ...app.options.sensors.filter(s => s.type === "pressure").map(s => [s.name, `Convert again as ${s.name}`])], "");
  $("#cal-new").onclick = () => { location.hash = "record"; };
  $("#cal-file").onchange = calibrationFileChanged;
  for (const id of ["#cal-hotwire", "#cal-reference"]) $(id).onchange = () => { chosen = null; updateFit(); };
  for (const id of ["#cal-sensor", "#cal-model", "#cal-degree"]) $(id).onchange = updateFit;
  $("#cal-zero").onchange = () => { automaticZero = false; updateFit(); };
  $("#cal-save").onclick = saveCalibration;
  $("#pro-file").onchange = processingFileChanged;
  for (const id of ["#pro-point", "#pro-hotwire", "#pro-calibration"]) $(id).onchange = updateProcessing;
  addEventListener("hashchange", showPage);
  addEventListener("resize", () => {
    if (!$("#page-calibration").hidden && fit) drawFit();
    if (!$("#page-processing").hidden && processed) drawProcessing();
  });
  showPage();
}
