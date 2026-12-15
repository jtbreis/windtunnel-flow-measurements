const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];

/** el("td", {class: "num"}, "text", child) — text is always inserted as text, never as HTML. */
function el(tag, attrs = {}, ...children) {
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

async function api(path, method = "GET", body) {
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

const fmt = (v, digits = 3) => v == null || !isFinite(v) ? "–" : v.toFixed(digits);
const showError = e => { $("#error").textContent = e ? e.message : ""; };
/** Run an action from a button and show what went wrong, if anything. */
const guarded = action => async (...args) => {
  showError();
  try { await action(...args); } catch (e) { showError(e); }
};

/* ---------- setup form ---------- */
let options, config, presets = {}, status = { state: "idle", results: [] };

const get = key => key.split(".").reduce((o, k) => o[k], config);
const set = (key, value) => {
  const path = key.split("."), last = path.pop();
  path.reduce((o, k) => o[k], config)[last] = value;
};
function readInput(input) {
  if (input.type === "checkbox") return input.checked;
  if (input.type === "number" || input.dataset.key === "live_rate") return input.value === "" ? null : Number(input.value);
  return input.value;
}

function changed() {
  try { localStorage.setItem("windtunnel-setup", JSON.stringify(config)); } catch { /* private window */ }
  const t = config.traverse, n = config.points.length;
  $("#traverse").hidden = $("#generator").hidden = !config.use_traverse;
  $("#series").hidden = config.use_traverse;
  $$(".axis-x").forEach(e => e.hidden = !t.axis.includes("X"));
  $$(".axis-y").forEach(e => e.hidden = !t.axis.includes("Y"));
  $("#celsius").textContent = config.temperature ? `${(config.temperature - 273.15).toFixed(1)} °C` : "";
  $("#point-count").textContent = `(${n})`;
  const speed = t.stepspersec * t.pitch / t.stepsperrev;
  $("#homing-hint").textContent = speed > 0
    ? `Moves at ${speed.toFixed(2)} mm/s. Homing from the far end takes about ${Math.ceil(options.travel_mm / speed)} s, so raise the wait if the traverse is far out.` : "";
  let seconds = n * config.sampling_time;
  if (config.use_traverse && speed > 0) {
    let x = 0, y = 0;
    for (const p of config.points) {
      seconds += t.settle_time + Math.max(t.axis.includes("X") ? Math.abs(p.x - x) : 0, t.axis.includes("Y") ? Math.abs(p.y - y) : 0) / speed;
      x = p.x; y = p.y;
    }
    if (t.home_first) seconds += t.home_wait;
  }
  const s = Math.round(seconds), h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
  $("#estimate").textContent = n ? `${n} point${n > 1 ? "s" : ""}, about ${h ? `${h} h ${m} min` : m ? `${m} min ${s % 60} s` : `${s} s`}${config.pause_each ? " plus the time you take between points" : ""}` : "No measurement points yet";
}

function renderChannels() {
  $("#channels").replaceChildren(...config.channels.map((c, i) => {
    const types = [...new Set(options.sensors.map(s => s.type))];
    const sensor = options.sensors.find(s => s.type === c.type && s.name === c.sensor);
    const pick = (key, values, extra = {}) => el("select", { onchange: e => { c[key] = e.target.value; extra.after?.(); renderChannels(); changed(); } },
      ...values.map(v => el("option", { value: v, selected: v === c[key] }, v)));
    const text = (key, attrs = {}) => {
      const input = el("input", { value: c[key] ?? "", oninput: e => { c[key] = e.target.value; changed(); } });
      if (attrs.list) input.setAttribute("list", attrs.list);
      return input;
    };
    const typeChanged = () => {
      c.sensor = options.sensors.find(s => s.type === c.type).name;
      c.serialnumber = "";
      c.velocity = c.type === "pressure";
    };
    const range = sensor && `${sensor.manufacturer}, ${sensor.range.min} to ${sensor.range.max} ${sensor.range.unit}, ${sensor.signal.U_min} to ${sensor.signal.U_max} V`;
    return el("div", { className: "channel" },
      el("div", { className: "row" },
        el("label", {}, "Name", text("name")),
        el("label", {}, "Type", pick("type", types, { after: typeChanged })),
        el("label", {}, "Sensor", pick("sensor", options.sensors.filter(s => s.type === c.type).map(s => s.name), { after: () => c.serialnumber = "" }))),
      el("div", { className: "row" },
        el("label", {}, "Input", text("channel")),
        el("label", {}, "Wiring", pick("terminal_config", ["RSE", "NRSE", "DIFF"])),
        el("label", {}, "Serial number", text("serialnumber", { list: `cal-${i}` }),
          el("datalist", { id: `cal-${i}` }, ...(sensor?.calibrations ?? []).map(v => el("option", { value: v }))))),
      c.type === "hotwire" ? el("div", { className: "row" },
        el("label", {}, "Overheat ratio", text("overheat_ratio")),
        el("label", {}, "Measurement resistance (Ω)", text("measurement_resistance"))) : null,
      el("div", { className: "channel-foot" },
        c.type === "pressure" ? el("label", { className: "check" },
          el("input", { type: "checkbox", checked: c.velocity, onchange: e => { c.velocity = e.target.checked; changed(); } }), "Pitot tube: compute velocity")
          : el("span", { className: "hint" }, "Shown and plotted in volts"),
        el("button", { type: "button", disabled: config.channels.length < 2, onclick: () => { config.channels.splice(i, 1); renderChannels(); changed(); } }, "Remove")),
      el("p", { className: "hint" }, range ?? "Unknown sensor"));
  }));
}

function renderPoints() {
  const axes = config.use_traverse ? [...config.traverse.axis] : [];
  $("#points thead").replaceChildren(el("tr", {}, el("th", {}, "#"), ...axes.map(a => el("th", {}, `${a} (mm)`)),
    el("th", {}, config.use_traverse ? "Note" : "Operating condition"), el("th", {})));
  $("#points tbody").replaceChildren(...config.points.map((p, i) => el("tr", {},
    el("td", {}, String(i + 1)),
    ...axes.map(a => el("td", {}, el("input", { type: "number", step: "any", value: p[a.toLowerCase()], ariaLabel: `Point ${i + 1} ${a}`,
      oninput: e => { p[a.toLowerCase()] = e.target.value === "" ? null : Number(e.target.value); changed(); } }))),
    el("td", {}, el("input", { value: p.label, ariaLabel: `Point ${i + 1} label`, oninput: e => { p.label = e.target.value; changed(); } })),
    el("td", {}, el("button", { type: "button", ariaLabel: `Remove point ${i + 1}`, onclick: () => { config.points.splice(i, 1); renderPoints(); changed(); } }, "Remove")))));
}

function renderSetup() {
  $$("[data-key]").forEach(input => {
    if (input.type === "checkbox") input.checked = get(input.dataset.key);
    else input.value = get(input.dataset.key);
  });
  $$("[name=mode]").forEach(r => r.checked = r.value === config.mode);
  renderChannels(); renderPoints(); changed(); checkHardware();
}

/** start, start+step, … up to and including end; never past it. */
function range(a, b, step) {
  step = Math.abs(step);
  if (!(step > 0) && a !== b) throw new Error("Step must be larger than 0.");
  const n = a === b ? 0 : Math.floor(Math.abs(b - a) / step + 1e-9);
  if (n > 5000) throw new Error("That would be more than 5,000 points.");
  return Array.from({ length: n + 1 }, (_, i) => +(a + Math.sign(b - a) * i * step).toFixed(4));
}
function generate() {
  const r = (a, b, d) => range(...[a, b, d].map(id => Number($(id).value)));
  if (!config.use_traverse) return r("#f0", "#f1", "#df").map(v => ({ label: `fans=${v}V`, x: 0, y: 0 }));
  const { axis } = config.traverse;
  const xs = axis.includes("X") ? r("#x0", "#x1", "#dx") : [0], ys = axis.includes("Y") ? r("#y0", "#y1", "#dy") : [0];
  return xs.flatMap(x => ys.map(y => ({ label: "", x, y })));
}

async function loadPresets(selected = "") {
  presets = await api("presets");
  $("#preset").replaceChildren(el("option", { value: "" }, "Choose a saved setup"),
    ...Object.keys(presets).map(n => el("option", { value: n, selected: n === selected }, n)));
  $("#preset-delete").disabled = !selected;
}

let hardwareTimer;
async function checkHardware() {
  clearTimeout(hardwareTimer);
  if (config.mode === "simulation") {
    $("#hardware").textContent = "Invented signals for trying out a setup. Files are named SIMULATED_.";
    return;
  }
  let h;
  try { h = await api("hardware"); } catch (e) { h = { connected: false, error: e.message, devices: [], ports: [] }; }
  if (config.mode !== "hardware") return;
  $("#hardware").textContent = !h.connected ? h.error : h.daq_error ? `Bridge connected. NI driver: ${h.daq_error}`
    : `Bridge connected. DAQ: ${h.devices.map(d => `${d.name} (${d.product})`).join(", ") || "none found"}. Ports: ${h.ports.join(", ") || "none found"}.`;
  $("#daq-names").replaceChildren(...h.devices.map(d => el("option", { value: d.name })));
  $("#ports").replaceChildren(...h.ports.map(p => el("option", { value: p })));
  hardwareTimer = setTimeout(checkHardware, 10000);
}

/* ---------- charts ---------- */
function ticks(min, max, count = 4) {
  const raw = (max - min) / count, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map(m => m * mag).find(s => s >= raw);
  const out = [];
  for (let v = Math.ceil(min / step - 1e-9) * step; v <= max + step * 1e-6; v += step) out.push(v);
  return { out, digits: Math.max(0, -Math.floor(Math.log10(step) + 1e-9)) };
}

/** points: [{x, y, std?, title}]. Returns an SVG line chart with a crosshair and tooltip. */
function chart(box, points, { unit, color, height, dots, x0, x1, xLabel, names, minSpan = 0 }) {
  const width = Math.max(200, box.clientWidth), left = 52, right = 10, top = 8, bottom = xLabel ? 38 : 22;
  let lo = Math.min(...points.map(p => p.y - (p.std ?? 0))), hi = Math.max(...points.map(p => p.y + (p.std ?? 0)));
  const pad = Math.max((hi - lo) * 0.1, (minSpan - (hi - lo)) / 2, Math.abs(hi) * 1e-3, 1e-4);
  lo -= pad; hi += pad;
  if (x0 === x1) { x0 -= 1; x1 += 1; }
  const X = v => left + (v - x0) / (x1 - x0) * (width - left - right);
  const Y = v => top + (hi - v) / (hi - lo) * (height - top - bottom);
  const svg = el("svg", { height, viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": `${unit} chart`, style: `--c: var(--s${color % 8})` });
  const ty = ticks(lo, hi, height > 150 ? 5 : 3);
  for (const v of ty.out) svg.append(el("line", { class: "grid", x1: left, x2: width - right, y1: Y(v), y2: Y(v) }),
    el("text", { x: left - 6, y: Y(v) + 4, "text-anchor": "end" }, v.toFixed(ty.digits)));
  if (names) {
    const every = Math.ceil(names.length / Math.max(1, Math.floor((width - left) / 80)));
    names.forEach((n, i) => i % every || svg.append(el("text", { x: X(i), y: height - bottom + 16, "text-anchor": "middle" }, n.length > 12 ? n.slice(0, 11) + "…" : n)));
  } else {
    const tx = ticks(x0, x1, 6);
    for (const v of tx.out) svg.append(el("text", { x: X(v), y: height - bottom + 16, "text-anchor": "middle" }, v.toFixed(tx.digits)));
  }
  if (xLabel) svg.append(el("text", { x: (left + width - right) / 2, y: height - 4, "text-anchor": "middle" }, xLabel));
  if (dots) for (const p of points) svg.append(el("line", { class: "std", x1: X(p.x), x2: X(p.x), y1: Y(p.y - p.std), y2: Y(p.y + p.std) }));
  const drawn = dots ? [...points].sort((a, b) => a.x - b.x) : points;
  svg.append(el("path", { class: "trace", d: drawn.map((p, i) => `${i ? "L" : "M"}${X(p.x).toFixed(1)},${Y(p.y).toFixed(1)}`).join("") }));
  if (dots) for (const p of points) svg.append(el("circle", { class: "dot", cx: X(p.x), cy: Y(p.y), r: 5 }));
  const cross = el("line", { class: "cross", y1: top, y2: height - bottom, visibility: "hidden" });
  svg.append(cross);
  svg.onpointermove = e => {
    const px = e.clientX - svg.getBoundingClientRect().left;
    const p = points.reduce((a, b) => Math.abs(X(b.x) - px) < Math.abs(X(a.x) - px) ? b : a);
    cross.setAttribute("x1", X(p.x)); cross.setAttribute("x2", X(p.x)); cross.setAttribute("visibility", "visible");
    const tip = $("#tooltip");
    tip.replaceChildren(el("b", {}, `${fmt(p.y)}${p.std == null ? "" : ` ± ${fmt(p.std)}`} ${unit}`), p.title);
    tip.hidden = false;
    tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px";
    tip.style.top = e.clientY - tip.offsetHeight - 10 + "px";
  };
  svg.onpointerleave = () => { $("#tooltip").hidden = true; cross.setAttribute("visibility", "hidden"); };
  box.replaceChildren(svg);
}

/* ---------- live signal ---------- */
let live = { session: 0, channels: [], points: [] };
async function pollLive() {
  const seq = live.points.at(-1)?.[0] ?? 0;
  const data = await api(`live?session=${live.session}&since=${seq}`);
  if (data.session !== live.session) live = data;
  else live.points.push(...data.points);
  if (live.points.length > 3000) live.points = live.points.slice(-3000);
  if (data.points.length) drawLive();
}
function drawLive() {
  if (!live.points.length) return;
  const box = $("#live"), wanted = $("#quantity").value, span = Number($("#window").value);
  const end = live.points.at(-1)[1], shown = live.points.filter(p => p[1] >= end - span);
  const key = live.channels.map(c => c.name).join("/");
  if (box.dataset.key !== key || !$(".panel", box)) {
    box.dataset.key = key;
    box.replaceChildren(...live.channels.map((c, i) => el("div", { className: "panel", style: `--c: var(--s${i})` },
      el("div", {}, el("div", { className: "name" }, c.name), el("div", { className: "value" })), el("div", { className: "plot" }))));
  }
  $$(".panel", box).forEach((panel, i) => {
    const c = live.channels[i];
    const [index, unit] = wanted === "volts" ? [0, "V"] : wanted === "velocity" && c.velocity ? [2, "m/s"] : [1, c.unit];
    // mean of the last second, so the number is readable
    const recent = shown.filter(p => p[1] > end - 1);
    $(".value", panel).replaceChildren(fmt(recent.reduce((s, p) => s + p[2][i][index], 0) / recent.length, 2), el("small", {}, ` ${unit}`));
    if (panel.matches(":hover") && !$("#tooltip").hidden) return; // hold still while being read
    chart($(".plot", panel), shown.map(p => ({ x: p[1], y: p[2][i][index], title: `${p[1].toFixed(2)} s` })),
      { unit, color: i, height: 130, x0: Math.max(0, end - span), x1: Math.max(span, end), minSpan: 0.02 });
  });
}

/* ---------- run and results ---------- */
function drawResults() {
  const { results } = status, pick = $("#result-series");
  $("#result-pick").hidden = !results.length;
  if (!results.length) {
    $("#results").replaceChildren(el("p", { className: "empty" }, "Averages appear here after each point."));
    $("#result-table").replaceChildren();
    return;
  }
  const series = results[0].channels.flatMap((c, i) => [
    ...(c.velocity != null ? [{ i, key: "velocity", std: "velocity_std", unit: "m/s", name: `${c.name} velocity` }] : []),
    { i, key: "mean", std: "std", unit: c.unit, name: `${c.name} (${c.unit})` }]);
  const names = series.map(s => s.name);
  if ($$("option", pick).map(o => o.textContent).join() !== names.join())
    pick.replaceChildren(...names.map((n, k) => el("option", { value: k }, n)));
  const s = series[pick.value || 0], axis = status.axis, line = status.use_traverse && axis.length === 1;
  const where = r => status.use_traverse ? [...axis].map(a => `${a} = ${r[a.toLowerCase()]} mm`).join(", ") : r.label;
  const points = results.map((r, k) => ({ x: line ? r[axis.toLowerCase()] : k, y: r.channels[s.i][s.key], std: r.channels[s.i][s.std], title: where(r) }));
  const xs = points.map(p => p.x);
  chart($("#results"), points, { unit: s.unit, color: s.i, height: 240, dots: true, x0: Math.min(...xs), x1: Math.max(...xs),
    xLabel: line ? `${axis} (mm)` : status.use_traverse ? "Point number" : "Operating condition",
    names: line ? null : results.map((r, k) => status.use_traverse ? String(k + 1) : r.label), minSpan: 0.02 });
  $("#result-table").replaceChildren(
    el("thead", {}, el("tr", {}, el("th", {}, "Point"), el("th", {}, "Sensor"), ...["Volts", "Mean", "Std. dev.", "Velocity (m/s)"].map(t => el("th", { className: "num" }, t)), el("th", {}))),
    el("tbody", {}, ...results.toReversed().flatMap(r => r.channels.map((c, k) => el("tr", {},
      el("td", {}, k ? "" : where(r)), el("td", {}, c.name), el("td", { className: "num" }, fmt(c.volts)),
      el("td", { className: "num" }, `${fmt(c.mean)} ${c.unit}`), el("td", { className: "num" }, fmt(c.std)),
      el("td", { className: "num" }, c.velocity == null ? "" : fmt(c.velocity, 2)),
      el("td", {}, c.out_of_range ? "⚠ outside sensor range" : ""))))));
}

const BADGES = { idle: "Ready", starting: "Starting", moving: "Moving", waiting: "Waiting for you", settling: "Settling",
  recording: "Recording", monitoring: "Live", done: "Done", stopped: "Stopped", error: "Error" };

function applyStatus(next) {
  const before = status;
  status = next;
  const recording = status.active && status.job === "record", monitoring = status.active && status.job === "monitor";
  $("#badge").textContent = BADGES[status.state] + (status.active && status.mode === "simulation" ? ", simulated" : "");
  $("#badge").className = status.state;
  $("#message").textContent = status.message;
  $("#progress").hidden = status.job !== "record";
  $("#progress").value = !status.total ? 0 : status.state === "done" ? 1 : (status.results.length + (status.state === "recording" ? status.progress % 1 : 0)) / status.total;
  $("#record").hidden = recording;
  $("#record").disabled = status.active && !monitoring;
  $("#continue").hidden = status.state !== "waiting";
  $("#monitor").hidden = status.active;
  $("#stop").hidden = !status.active || status.job === "traverse";
  $$("[data-traverse]").forEach(b => b.disabled = status.active && !monitoring);
  const p = status.position;
  $("#position").textContent = p ? `At X = ${p.X} mm, Y = ${p.Y} mm` : "Position unknown. Home the traverse, or set the current position as zero.";
  if (status.results.length !== before.results.length || status.job !== before.job) drawResults();
  if (before.active !== status.active || status.results.length !== before.results.length) loadFiles();
}

async function loadFiles() {
  const files = await api("files");
  $("#files").replaceChildren(...(files.length ? files.map(f => el("tr", {},
    el("td", {}, el("a", { href: `/api/files/${encodeURIComponent(f.name)}` }, f.name)),
    el("td", { className: "num" }, f.size < 1e6 ? `${Math.ceil(f.size / 1e3)} kB` : `${(f.size / 1e6).toFixed(1)} MB`),
    el("td", { className: "num" }, new Date(f.modified * 1000).toLocaleString()))) : [el("tr", {}, el("td", {}, "No recordings yet."))]));
}

let lost = false;
async function poll() {
  try {
    applyStatus(await api("status"));
    await pollLive();
    if (lost) { showError(); lost = false; }
  } catch (e) { lost = true; showError(e); }
  setTimeout(poll, status.active ? 250 : 1000);
}

/* ---------- wiring ---------- */
$("#setup").addEventListener("submit", e => e.preventDefault());
$("#setup").addEventListener("input", e => {
  if (!e.target.dataset.key) return;
  set(e.target.dataset.key, readInput(e.target));
  if (["use_traverse", "traverse.axis"].includes(e.target.dataset.key)) renderPoints();
  changed();
});
$$("[name=mode]").forEach(r => r.addEventListener("change", () => { config.mode = r.value; changed(); checkHardware(); }));
$("#add-channel").onclick = () => {
  const used = config.channels.map(c => c.channel), free = Array.from({ length: 64 }, (_, i) => `ai${i}`).find(a => !used.includes(a));
  const s = options.sensors.find(s => s.type === "pressure") ?? options.sensors[0];
  config.channels.push({ name: `${s.type}_${config.channels.length + 1}`, channel: free, type: s.type, sensor: s.name, serialnumber: "",
    terminal_config: "RSE", velocity: s.type === "pressure", overheat_ratio: "", measurement_resistance: "" });
  renderChannels(); changed();
};
const setPoints = points => { config.points = points; renderPoints(); changed(); };
$("#replace-points").onclick = guarded(() => setPoints(generate()));
$("#append-points").onclick = guarded(() => setPoints([...config.points, ...generate()]));
$("#add-point").onclick = () => { setPoints([...config.points, { label: "", x: 0, y: 0 }]); $$("#points input").at(config.use_traverse ? -1 - config.traverse.axis.length : -1).focus(); };
$("#clear-points").onclick = () => setPoints([]);

$("#preset").onchange = e => {
  $("#preset-delete").disabled = !e.target.value;
  if (!e.target.value) return;
  config = { ...structuredClone(presets[e.target.value]), mode: config.mode };
  renderSetup();
};
$("#preset-save").onclick = guarded(async () => {
  const name = prompt("Name for this setup", $("#preset").value)?.trim();
  if (!name || (presets[name] && !confirm(`Replace the preset “${name}”?`))) return;
  await api(`presets/${encodeURIComponent(name)}`, "PUT", config);
  await loadPresets(name);
});
$("#preset-delete").onclick = guarded(async () => {
  const name = $("#preset").value;
  if (!confirm(`Delete the preset “${name}”?`)) return;
  await api(`presets/${encodeURIComponent(name)}`, "DELETE");
  await loadPresets();
});

const post = (path, body) => guarded(async () => applyStatus(await api(path, "POST", body?.())));
$("#record").onclick = post("record", () => config);
$("#monitor").onclick = post("monitor", () => config);
$("#continue").onclick = post("continue");
$("#stop").onclick = post("stop");
$$("[data-traverse]").forEach(b => b.onclick = post("traverse", () =>
  ({ config, action: b.dataset.traverse, x: Number($("#goto-x").value), y: Number($("#goto-y").value) })));
$("#quantity").onchange = $("#window").onchange = drawLive;
$("#result-series").onchange = drawResults;
addEventListener("resize", () => { drawLive(); drawResults(); });

try {
  options = await api("options");
  $("#daq-models").replaceChildren(...Object.keys(options.daq_devices).map(d => el("option", { value: d })));
  await loadPresets();
  try { config = JSON.parse(localStorage.getItem("windtunnel-setup")); } catch { /* start fresh */ }
  config ??= structuredClone(Object.values(presets)[0]);
  renderSetup();
  loadFiles();
  poll();
} catch (e) { showError(e); }
