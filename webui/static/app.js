import { $, $$, el, api, fmt, ticks } from "./common.js";
import { initHotwire, openCalibration, page, plot } from "./hotwire.js";

const showError = e => { $("#error").textContent = e ? e.message : ""; };
/** Run an action from a button and show what went wrong, if anything. */
const guarded = action => async (...args) => {
  showError();
  try { await action(...args); } catch (e) { showError(e); }
};

/* ---------- setup form ---------- */
let options, config, presets = {}, calibrations = {}, status = { state: "idle", results: [] };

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

const FAN = /^fans=(\d+(?:\.\d+)?)V$/;
const scanning = () => config.run_type === "traverse";
const RUN_TYPES = {
  fans: { title: "Fan voltages", column: "Fan voltage (V)", add: "Add a voltage", pause: "Wait for me to set the fans before each point",
    hint: "One recording per fan voltage. You set the fans, then press Continue. Use this to calibrate a hot wire." },
  traverse: { title: "Traverse positions", column: "Note", add: "Add a position", pause: "Wait for me at each position",
    hint: "The traverse moves the probe to each position and records there." },
  positions: { title: "Probe positions", column: "Position", add: "Add a position", pause: "Wait for me to move the probe before each point",
    hint: "One recording per position. You move the probe by hand, then press Continue." },
  conditions: { title: "Recordings", column: "Description", add: "Add a recording", pause: "Wait for me before each recording",
    hint: "One recording per row, described in your own words, for example “Q=800lpm, fans=15.2A”. Keep one row for a single recording." },
};
const pointsByType = {}; // what was entered for the other types, until the page is closed
function setRunType(type) {
  pointsByType[config.run_type] = config.points;
  config.run_type = type;
  config.points = pointsByType[type] ?? (type === "conditions" ? [{ label: "", x: 0, y: 0 }] : []);
}

function changed() {
  try { localStorage.setItem("windtunnel-setup", JSON.stringify(config)); } catch { /* private window */ }
  const t = config.traverse, n = config.points.length;
  const type = RUN_TYPES[config.run_type];
  $$("[data-run]").forEach(e => e.hidden = !e.dataset.run.split(" ").includes(config.run_type));
  $("#points-title").textContent = type.title;
  $("#run-hint").textContent = type.hint;
  $("#pause-text").textContent = type.pause;
  $("#add-point").textContent = type.add;
  $("#position-example").textContent = `Example: “${$("#before").value}${$("#v0").value}${$("#after").value}”`;
  $$(".axis-x").forEach(e => e.hidden = !t.axis.includes("X"));
  $$(".axis-y").forEach(e => e.hidden = !t.axis.includes("Y"));
  $("#celsius").textContent = config.temperature ? `${(config.temperature - 273.15).toFixed(1)} °C` : "";
  $("#point-count").textContent = `(${n})`;
  const speed = t.stepspersec * t.pitch / t.stepsperrev;
  $("#homing-hint").textContent = speed > 0
    ? `Moves at ${speed.toFixed(2)} mm/s. Homing from the far end takes about ${Math.ceil(options.travel_mm / speed)} s, so raise the wait if the traverse is far out.` : "";
  showEstimate();
}

/** The setup that the buttons act on: the one of the open page. */
const current = () => page() === "record" ? sweepConfig() : config;

function showEstimate() {
  const config = current(), t = config.traverse, n = config.points.length, speed = t.stepspersec * t.pitch / t.stepsperrev;
  let seconds = n * config.sampling_time;
  if (config.run_type === "traverse" && speed > 0) {
    let x = 0, y = 0;
    for (const p of config.points) {
      seconds += t.settle_time + Math.max(t.axis.includes("X") ? Math.abs(p.x - x) : 0, t.axis.includes("Y") ? Math.abs(p.y - y) : 0) / speed;
      x = p.x; y = p.y;
    }
    if (t.home_first) seconds += t.home_wait;
  }
  const s = Math.round(seconds), h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
  $("#estimate").textContent = n ? `${n} point${n > 1 ? "s" : ""}, about ${h ? `${h} h ${m} min` : m ? `${m} min ${s % 60} s` : `${s} s`}${config.pause_each ? " plus the time you take between points" : ""}` : "Nothing to record yet";
}

const customLimits = new WeakSet(); // channels where the user chose to type the limits
const rangeName = ([lo, hi]) => lo === -hi ? `±${hi} V` : `${lo} to ${hi} V`;

/** Sensor editor, for the setup form or the calibration form. */
function renderChannels(box = $("#channels"), cfg = config, done = changed) {
  const again = () => renderChannels(box, cfg, done);
  const card = options.daq_ranges[cfg.daqmx_device_name];
  const stepOf = ([lo, hi]) => `${+((hi - lo) / 2 ** card.bits * 1000).toPrecision(3)} mV steps`;
  box.replaceChildren(...cfg.channels.map((c, i) => {
    const types = [...new Set(options.sensors.map(s => s.type))];
    const sensor = options.sensors.find(s => s.type === c.type && s.name === c.sensor);
    const pick = (key, values, extra = {}) => el("select", { onchange: e => { c[key] = e.target.value; extra.after?.(); again(); done(); } },
      ...values.map(v => el("option", { value: v, selected: v === c[key] }, v)));
    const text = (key, attrs = {}) => {
      const input = el("input", { value: c[key] ?? "", oninput: e => { c[key] = e.target.value; done(); } });
      if (attrs.list) input.setAttribute("list", attrs.list);
      return input;
    };
    const typeChanged = () => {
      c.sensor = options.sensors.find(s => s.type === c.type).name;
      c.serialnumber = "";
      c.velocity = c.type === "pressure";
      c.calibration = "";
    };
    const calibration = calibrations[c.calibration];
    const calibrationHint = cfg !== config ? "Shown in volts" : !c.calibration ? "Shown in volts. Choose a calibration to also get the velocity."
      : !calibration ? "This calibration does not exist any more."
      : `Gives velocity from ${fmt(calibration.velocity_range[0], 2)} to ${fmt(calibration.velocity_range[1], 2)} m/s (${fmt(calibration.voltage_range[0], 2)} to ${fmt(calibration.voltage_range[1], 2)} V).`
        + (calibration.hotwire === c.name ? "" : ` ⚠ It was made for “${calibration.hotwire}”.`);
    const limitWarning = el("p", { className: "hint warn" });
    const cardRange = el("p", { className: "hint" });
    const same = r => r[0] === c.min_voltage && r[1] === c.max_voltage;
    const custom = !card?.ranges.some(same) || customLimits.has(c);
    const checkLimits = () => {
      // the card uses the narrowest range that covers the limits
      const used = card?.ranges.filter(r => r[0] <= c.min_voltage && r[1] >= c.max_voltage).sort((a, b) => (a[1] - a[0]) - (b[1] - b[0]))[0];
      cardRange.textContent = custom && used && c.min_voltage != null && c.max_voltage != null && c.min_voltage < c.max_voltage
        ? `The card will use ${rangeName(used)}, ${stepOf(used)}.` : "";
      const { U_min, U_max } = sensor?.signal ?? {};
      limitWarning.textContent = c.min_voltage == null || c.max_voltage == null ? "Enter both limits."
        : c.min_voltage >= c.max_voltage ? "The lower limit must be below the upper limit."
        : c.type !== "hotwire" && (U_min < c.min_voltage || U_max > c.max_voltage)
          ? `⚠ This sensor gives ${U_min} to ${U_max} V. Anything outside the limits can be cut off.` : "";
    };
    const limit = key => el("input", { type: "number", min: -10, max: 10, step: "any", value: c[key] ?? "",
      oninput: e => { c[key] = e.target.value === "" ? null : Number(e.target.value); checkLimits(); done(); } });
    checkLimits();
    const range = sensor && `${sensor.manufacturer}, ${sensor.range.min} to ${sensor.range.max} ${sensor.range.unit}, ${sensor.signal.U_min} to ${sensor.signal.U_max} V`;
    return el("div", { className: "channel" },
      el("div", { className: "row" },
        el("label", {}, "Name", text("name")),
        el("label", {}, "Type", pick("type", types, { after: typeChanged })),
        el("label", {}, "Sensor", pick("sensor", options.sensors.filter(s => s.type === c.type).map(s => s.name), { after: () => c.serialnumber = "" }))),
      el("div", { className: "row" },
        el("label", {}, "Input", text("channel")),
        el("label", {}, "Wiring", pick("terminal_config", ["RSE", "NRSE", "DIFF"])),
        el("label", {}, "Serial number", text("serialnumber", { list: `${box.id}-cal-${i}` }),
          el("datalist", { id: `${box.id}-cal-${i}` }, ...(sensor?.calibrations ?? []).map(v => el("option", { value: v }))))),
      card ? el("label", {}, "Voltage range", el("select", { onchange: e => {
        const r = card.ranges[e.target.value];
        if (r) { [c.min_voltage, c.max_voltage] = r; customLimits.delete(c); } else customLimits.add(c);
        again(); done();
      } }, ...card.ranges.map((r, k) => el("option", { value: k, selected: !custom && same(r) }, `${rangeName(r)} (${stepOf(r)})`)),
        el("option", { value: "custom", selected: custom }, "Custom limits"))) : null,
      custom ? el("div", { className: "row" },
        el("label", {}, "Lower limit (V)", limit("min_voltage")),
        el("label", {}, "Upper limit (V)", limit("max_voltage"))) : null,
      cardRange,
      limitWarning,
      c.type === "hotwire" ? el("div", { className: "row" },
        el("label", {}, "Overheat ratio", text("overheat_ratio")),
        el("label", {}, "Measurement resistance (Ω)", text("measurement_resistance"))) : null,
      c.type === "hotwire" && cfg === config ? el("label", {}, "Calibration", el("select", { onchange: e => { c.calibration = e.target.value; again(); done(); } },
        el("option", { value: "" }, "None"),
        ...[...new Set([...Object.keys(calibrations), ...(c.calibration ? [c.calibration] : [])])].map(n => el("option", { value: n, selected: n === c.calibration }, n)))) : null,
      el("div", { className: "channel-foot" },
        c.type === "pressure" ? el("label", { className: "check" },
          el("input", { type: "checkbox", checked: c.velocity, onchange: e => { c.velocity = e.target.checked; done(); } }), "Pitot tube: compute velocity")
          : el("span", { className: "hint" }, calibrationHint),
        el("button", { type: "button", disabled: cfg.channels.length < 2, onclick: () => { cfg.channels.splice(i, 1); again(); done(); } }, "Remove")),
      el("p", { className: "hint" }, range ?? "Unknown sensor"));
  }));
}

function renderPoints() {
  const axes = scanning() ? [...config.traverse.axis] : [], fans = config.run_type === "fans";
  $("#points thead").replaceChildren(el("tr", {}, el("th", {}, "#"), ...axes.map(a => el("th", {}, `${a} (mm)`)),
    el("th", {}, RUN_TYPES[config.run_type].column), el("th", {})));
  $("#points tbody").replaceChildren(...config.points.map((p, i) => el("tr", {},
    el("td", {}, String(i + 1)),
    ...axes.map(a => el("td", {}, el("input", { type: "number", step: "any", value: p[a.toLowerCase()], ariaLabel: `Point ${i + 1} ${a}`,
      oninput: e => { p[a.toLowerCase()] = e.target.value === "" ? null : Number(e.target.value); changed(); } }))),
    el("td", {}, fans
      ? el("input", { type: "number", min: 0, step: "any", value: FAN.exec(p.label)?.[1] ?? "", ariaLabel: `Point ${i + 1} fan voltage`,
        oninput: e => { p.label = e.target.value === "" ? "" : `fans=${Number(e.target.value)}V`; changed(); } })
      : el("input", { value: p.label, ariaLabel: `Point ${i + 1} ${RUN_TYPES[config.run_type].column.toLowerCase()}`, oninput: e => { p.label = e.target.value; changed(); } })),
    el("td", {}, el("button", { type: "button", ariaLabel: `Remove point ${i + 1}`, onclick: () => { config.points.splice(i, 1); renderPoints(); changed(); } }, "Remove")))));
}

function renderSetup() {
  // setups saved by older versions
  if (!config.run_type) {
    config.run_type = config.use_traverse ? "traverse" : config.points.length && config.points.every(p => FAN.test(p.label)) ? "fans" : "conditions";
    delete config.use_traverse;
  }
  for (const c of config.channels) {
    if (c.min_voltage === undefined) c.min_voltage = -5;
    if (c.max_voltage === undefined) c.max_voltage = 5;
  }
  $$("[data-key]").forEach(input => {
    if (input.type === "checkbox") input.checked = get(input.dataset.key);
    else input.value = get(input.dataset.key);
  });
  $$("[name=mode]").forEach(r => r.checked = r.value === config.mode);
  $$("[name=run_type]").forEach(r => r.checked = r.value === config.run_type);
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
  const named = (values, name) => values.map(v => ({ label: name(v), x: 0, y: 0 }));
  if (config.run_type === "fans") return named(r("#f0", "#f1", "#df"), v => `fans=${v}V`);
  if (config.run_type === "positions") return named(r("#v0", "#v1", "#dv"), v => `${$("#before").value}${v}${$("#after").value}`);
  const { axis } = config.traverse;
  const xs = axis.includes("X") ? r("#x0", "#x1", "#dx") : [0], ys = axis.includes("Y") ? r("#y0", "#y1", "#dy") : [0];
  return xs.flatMap(x => ys.map(y => ({ label: "", x, y })));
}

async function loadCalibrations() { calibrations = await api("calibrations"); }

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

/* ---------- calibration recording ---------- */
let sweep; // {config, fans: {from, to, step, zero}}

function newSweep() {
  const all = Object.values(presets), hot = p => p.channels.some(c => c.type === "hotwire");
  const base = structuredClone(all.find(p => hot(p) && p.channels.some(c => c.velocity)) ?? all.find(hot) ?? config);
  // the widest range: a calibration is useless where the signal is cut off
  for (const c of base.channels) if (c.type === "hotwire") Object.assign(c, { min_voltage: -10, max_voltage: 10, calibration: "" });
  return { config: { ...base, name: "Hot-Wire Calibration with Pitot", comment: "" }, fans: { from: 6, to: 28, step: 2, zero: true } };
}

function sweepVoltages() {
  const { from, to, step, zero } = sweep.fans;
  if (from == null || to == null || step == null) return [];
  const values = range(from, to, step);
  return zero && !values.includes(0) ? [0, ...values] : values;
}

function sweepConfig() {
  let values = [];
  try { values = sweepVoltages(); } catch { /* explained next to the fields */ }
  return { ...sweep.config, mode: config.mode, run_type: "fans", pause_each: true, points: values.map(v => ({ label: `fans=${v}V`, x: 0, y: 0 })) };
}

function checkSweep() {
  const c = sweepConfig();
  if (!c.channels.some(x => x.type === "hotwire")) throw new Error("Add the hot wire as a sensor.");
  if (!c.channels.some(x => x.type === "pressure" && x.velocity)) throw new Error("Add the pitot tube as a sensor, with “compute velocity” ticked.");
  if (c.points.length < 5) throw new Error("A calibration needs at least 5 fan voltages.");
  return c;
}

function sweepChanged() {
  try { localStorage.setItem("windtunnel-sweep", JSON.stringify(sweep)); } catch { /* private window */ }
  const list = $("#sweep-list");
  try {
    const values = sweepVoltages();
    list.textContent = values.length ? `${values.length} points: ${values.join(", ")} V` : "Enter all three numbers.";
  } catch (e) { list.textContent = e.message; }
  $("#sweep-celsius").textContent = sweep.config.temperature ? `${(sweep.config.temperature - 273.15).toFixed(1)} °C` : "";
  showEstimate();
}

function renderSweep() {
  $$("[data-sweep]").forEach(i => i.value = sweep.config[i.dataset.sweep]);
  $$("[data-fans]").forEach(i => i.type === "checkbox" ? i.checked = sweep.fans[i.dataset.fans] : i.value = sweep.fans[i.dataset.fans]);
  renderChannels($("#sweep-channels"), sweep.config, sweepChanged);
  sweepChanged();
}

const PASCAL = { Pa: 1, kPa: 1e3, mbar: 100, bar: 1e5, psi: 6894.757 };

/** The curve so far. Only a preview: the fit reads the file again. */
function drawSweep() {
  const box = $("#sweep-charts"), table = $("#sweep-table"), results = status.run_type === "fans" ? status.results : [];
  const sensors = results[0]?.channels ?? [], pitot = sensors.findIndex(c => c.has_velocity && c.unit in PASCAL);
  const wires = sensors.flatMap((c, i) => c.unit === "V" ? [i] : []);
  const recording = status.active && status.job === "record";
  $("#sweep-fit").hidden = recording || !status.file || results.length < 5 || pitot < 0 || !wires.length;
  if (!results.length || pitot < 0 || !wires.length) {
    box.replaceChildren(el("p", { className: "empty" }, "The curve appears here point by point while you record."));
    table.replaceChildren();
    return;
  }
  const fan = r => Number(FAN.exec(r.label)[1]), pressure = r => r.channels[pitot].mean * PASCAL[r.channels[pitot].unit];
  const still = results.find(r => fan(r) === 0), zero = still ? pressure(still) : 0;
  const rho = sweep.config.ambient_pressure / (287.05 * sweep.config.temperature);
  const velocity = r => { const p = pressure(r) - zero; return Math.sign(p) * Math.sqrt(2 * Math.abs(p) / rho); };
  const cut = (r, i) => r.channels[i].at_limit || r.channels[pitot].at_limit;
  box.replaceChildren(...wires.map(() => el("div", { className: "sweep-chart" })));
  wires.forEach((i, k) => plot(box.children[k], {
    layers: [{ kind: "dots", cls: "out", points: results.filter(r => cut(r, i)).map(r => [r.channels[i].mean, velocity(r)]) },
      { kind: "dots", cls: "dot", points: results.filter(r => !cut(r, i)).map(r => [r.channels[i].mean, velocity(r)]) }],
    tip: results.map(r => ({ x: r.channels[i].mean, title: r.label, text: `${fmt(r.channels[i].mean)} V, ${fmt(velocity(r))} m/s${cut(r, i) ? ", reached a voltage limit" : ""}` })),
    xLabel: `${sensors[i].name} (V)`, yLabel: "Pitot velocity (m/s)", height: 240,
  }));
  if (results.some(r => wires.some(i => cut(r, i)))) box.prepend(el("div", { className: "legend" }, el("span", {}, "Good"), el("span", { className: "out" }, "Reached a voltage limit")));
  table.replaceChildren(
    el("thead", {}, el("tr", {}, ...["Fans (V)", "Pitot (Pa)", "Velocity (m/s)", ...wires.map(i => `${sensors[i].name} (V)`)].map(t => el("th", { className: "num" }, t)), el("th", {}))),
    el("tbody", {}, ...results.toReversed().map(r => el("tr", {},
      ...[String(fan(r)), fmt(pressure(r) - zero, 2), fmt(velocity(r), 2), ...wires.map(i => fmt(r.channels[i].mean))].map(t => el("td", { className: "num" }, t)),
      el("td", {}, r.channels.filter(c => c.at_limit).map(c => `⚠ ${c.name} reached a voltage limit`).join(", "))))));
}

/* ---------- charts ---------- */
/** points: [{x, y, std?, title}]. Returns an SVG line chart with a crosshair and tooltip. */
function chart(box, points, { unit, color, height, dots, x0, x1, xLabel, names, minSpan = 0, bands = [] }) {
  points = points.filter(p => p.y != null); // a hot wire outside its calibration has no velocity
  if (!points.length) {
    box.replaceChildren(el("p", { className: "empty" }, "No velocity: the voltage is outside the calibration."));
    return;
  }
  const width = Math.max(200, box.clientWidth), left = 52, right = 10, top = 8, bottom = xLabel ? 38 : 22;
  let lo = Math.min(...points.map(p => p.y - (p.std ?? 0))), hi = Math.max(...points.map(p => p.y + (p.std ?? 0)));
  const pad = Math.max((hi - lo) * 0.1, (minSpan - (hi - lo)) / 2, Math.abs(hi) * 1e-3, 1e-4);
  lo -= pad; hi += pad;
  if (x0 === x1) { x0 -= 1; x1 += 1; }
  const X = v => left + (v - x0) / (x1 - x0) * (width - left - right);
  const Y = v => top + (hi - v) / (hi - lo) * (height - top - bottom);
  const svg = el("svg", { height, viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": `${unit} chart`, style: `--c: var(--s${color % 8})` });
  // stretches of time that go into the file
  for (const [a, b] of bands) {
    const l = X(Math.max(a, x0)), r = X(Math.min(b, x1));
    if (r > l) svg.append(el("rect", { class: "rec", x: l, y: top, width: r - l, height: height - top - bottom }),
      el("text", { class: "rec", x: l + 4, y: top + 12 }, "● Recorded"));
  }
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
  if (!live.points.length || $("#page-measure").hidden) return;
  const box = $("#live"), wanted = $("#quantity").value, span = Number($("#window").value);
  const end = live.points.at(-1)[1], shown = live.points.filter(p => p[1] >= end - span);
  const key = live.channels.map(c => c.name).join("/");
  const bands = [];
  for (const p of shown) if (p[3]) { if (bands.at(-1)?.open) bands.at(-1)[1] = p[1]; else bands.push(Object.assign([p[1], p[1]], { open: true })); }
    else if (bands.at(-1)) bands.at(-1).open = false;
  if (box.dataset.key !== key || !$(".panel", box)) {
    box.dataset.key = key;
    box.replaceChildren(...live.channels.map((c, i) => el("div", { className: "panel", style: `--c: var(--s${i})` },
      el("div", {}, el("div", { className: "name" }, c.name), el("div", { className: "value" })), el("div", { className: "plot" }))));
  }
  $$(".panel", box).forEach((panel, i) => {
    const c = live.channels[i];
    const [index, unit] = wanted === "volts" ? [0, "V"] : wanted === "velocity" && c.velocity ? [2, "m/s"] : [1, c.unit];
    // mean of the last second, so the number is readable
    const recent = shown.filter(p => p[1] > end - 1 && p[2][i][index] != null);
    $(".value", panel).replaceChildren(fmt(recent.length ? recent.reduce((s, p) => s + p[2][i][index], 0) / recent.length : null, 2), el("small", {}, ` ${unit}`));
    if (panel.matches(":hover") && !$("#tooltip").hidden) return; // hold still while being read
    chart($(".plot", panel), shown.map(p => ({ x: p[1], y: p[2][i][index], title: `${p[1].toFixed(2)} s` })),
      { unit, color: i, height: 130, x0: Math.max(0, end - span), x1: Math.max(span, end), minSpan: 0.02, bands });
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
    ...(c.has_velocity ? [{ i, key: "velocity", std: "velocity_std", unit: "m/s", name: `${c.name} velocity` }] : []),
    { i, key: "mean", std: "std", unit: c.unit, name: `${c.name} (${c.unit})` }]);
  const names = series.map(s => s.name);
  if ($$("option", pick).map(o => o.textContent).join() !== names.join())
    pick.replaceChildren(...names.map((n, k) => el("option", { value: k }, n)));
  const s = series[pick.value || 0], axis = status.axis, fans = status.run_type === "fans", line = fans || (status.use_traverse && axis.length === 1);
  const where = r => status.use_traverse ? [...axis].map(a => `${a} = ${r[a.toLowerCase()]} mm`).join(", ") : r.label;
  const points = results.map((r, k) => ({ x: fans ? Number(FAN.exec(r.label)[1]) : line ? r[axis.toLowerCase()] : k, y: r.channels[s.i][s.key], std: r.channels[s.i][s.std], title: where(r) }));
  const xs = points.map(p => p.x);
  chart($("#results"), points, { unit: s.unit, color: s.i, height: 240, dots: true, x0: Math.min(...xs), x1: Math.max(...xs),
    xLabel: fans ? "Fan voltage (V)" : line ? `${axis} (mm)` : status.use_traverse ? "Point number" : status.run_type === "positions" ? "Probe position" : "Recording",
    names: line ? null : results.map((r, k) => status.use_traverse ? String(k + 1) : r.label), minSpan: 0.02 });
  $("#result-table").replaceChildren(
    el("thead", {}, el("tr", {}, el("th", {}, "Point"), el("th", {}, "Sensor"), ...["Volts", "Mean", "Std. dev.", "Velocity (m/s)", "Turbulence (%)"].map(t => el("th", { className: "num" }, t)), el("th", {}))),
    el("tbody", {}, ...results.toReversed().flatMap(r => r.channels.map((c, k) => el("tr", {},
      el("td", {}, k ? "" : where(r)), el("td", {}, c.name), el("td", { className: "num" }, fmt(c.volts)),
      el("td", { className: "num" }, `${fmt(c.mean)} ${c.unit}`), el("td", { className: "num" }, fmt(c.std)),
      el("td", { className: "num" }, c.has_velocity ? fmt(c.velocity, 2) : ""),
      // only for the hot wire: a pitot tube is too slow to measure turbulence
      el("td", { className: "num" }, c.has_velocity && c.unit === "V" ? fmt(c.velocity > 0 ? 100 * c.velocity_std / c.velocity : null, 1) : ""),
      el("td", {}, [c.at_limit && "⚠ reached a voltage limit", c.outside_calibration > 0.001 && `⚠ ${fmt(100 * c.outside_calibration, 1)}% outside calibration`, c.out_of_range && "⚠ outside sensor range"].filter(Boolean).join(", ")))))));
}

const BADGES = { idle: "Ready", starting: "Starting", moving: "Moving", waiting: "Waiting for you", settling: "Settling",
  recording: "Recording", saving: "Saving", monitoring: "Live, not recording", done: "Done", stopped: "Stopped", error: "Error" };

function applyStatus(next) {
  const before = status;
  status = next;
  const recording = status.active && status.job === "record", monitoring = status.active && status.job === "monitor";
  $("#badge").textContent = BADGES[status.state] + (status.active && status.mode === "simulation" ? ", simulated" : "");
  $("#badge").className = status.state;
  const busy = status.active && ["recording", "saving"].includes(status.state);
  $("#run .control").className = "control" + (busy ? " " + status.state : "");
  const seconds = status.state === "recording" && status.point_time ? ` · ${Math.floor(status.progress * status.point_time)} of ${status.point_time} s` : "";
  $("#message").textContent = status.message + seconds;
  document.title = (busy ? (status.state === "recording" ? "● Recording · " : "Saving · ") : "") + "Wind tunnel measurements";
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
  if (status.results.length !== before.results.length || status.job !== before.job || status.active !== before.active) { drawResults(); drawSweep(); }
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
  if (e.target.dataset.key === "daqmx_device_name") renderChannels();
  if (e.target.dataset.key === "traverse.axis") renderPoints();
  changed();
});
$$("[name=mode]").forEach(r => r.addEventListener("change", () => { config.mode = r.value; changed(); checkHardware(); }));
$$("[name=run_type]").forEach(r => r.addEventListener("change", () => { setRunType(r.value); renderPoints(); changed(); }));
for (const id of ["#before", "#v0", "#after"]) $(id).addEventListener("input", changed);
$("#add-channel").onclick = () => {
  const used = config.channels.map(c => c.channel), free = Array.from({ length: 64 }, (_, i) => `ai${i}`).find(a => !used.includes(a));
  const s = options.sensors.find(s => s.type === "pressure") ?? options.sensors[0];
  config.channels.push({ name: `${s.type}_${config.channels.length + 1}`, channel: free, type: s.type, sensor: s.name, serialnumber: "",
    terminal_config: "RSE", min_voltage: -5, max_voltage: 5, velocity: s.type === "pressure", overheat_ratio: "", measurement_resistance: "" });
  renderChannels(); changed();
};
$("#sweep").addEventListener("submit", e => e.preventDefault());
$("#sweep").addEventListener("input", e => {
  const { sweep: key, fans } = e.target.dataset;
  if (key) sweep.config[key] = readInput(e.target);
  else if (fans) sweep.fans[fans] = readInput(e.target);
  else return;
  sweepChanged();
});
$("#sweep-reset").onclick = () => { if (confirm("Go back to the default calibration setup?")) { sweep = newSweep(); renderSweep(); } };
$("#sweep-fit").onclick = () => openCalibration(status.file);
const setPoints = points => { config.points = points; renderPoints(); changed(); };
$("#replace-points").onclick = guarded(() => setPoints(generate()));
$("#append-points").onclick = guarded(() => setPoints([...config.points, ...generate()]));
$("#add-point").onclick = () => { setPoints([...config.points, { label: "", x: 0, y: 0 }]); $$("#points input").at(scanning() ? -1 - config.traverse.axis.length : -1).focus(); };
$("#clear-points").onclick = () => setPoints([]);

function usePreset(name) {
  config = { ...structuredClone(presets[name]), mode: config.mode };
  for (const type of Object.keys(pointsByType)) delete pointsByType[type];
  renderSetup();
}
$("#preset").onchange = e => {
  $("#preset-delete").disabled = !e.target.value;
  if (!e.target.value) return;
  usePreset(e.target.value);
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
$("#record").onclick = post("record", () => page() === "record" ? checkSweep() : config);
$("#monitor").onclick = post("monitor", current);
$("#continue").onclick = post("continue");
$("#stop").onclick = post("stop");
$$("[data-traverse]").forEach(b => b.onclick = post("traverse", () =>
  ({ config, action: b.dataset.traverse, x: Number($("#goto-x").value), y: Number($("#goto-y").value) })));
$("#quantity").onchange = $("#window").onchange = drawLive;
$("#result-series").onchange = drawResults;
const redraw = () => {
  if ($("#page-measure").hidden) return;
  $("#record").textContent = page() === "record" ? "Start calibration" : "Start recording";
  showEstimate(); drawLive();
  if (page() === "record") drawSweep(); else drawResults();
};
addEventListener("resize", redraw);
addEventListener("pageopened", redraw);

try {
  options = await api("options");
  $("#daq-models").replaceChildren(...Object.keys(options.daq_devices).map(d => el("option", { value: d })));
  await loadPresets();
  await loadCalibrations();
  try { config = JSON.parse(localStorage.getItem("windtunnel-setup")); } catch { /* start fresh */ }
  config ??= structuredClone(Object.values(presets)[0]);
  try { sweep = JSON.parse(localStorage.getItem("windtunnel-sweep")); } catch { /* start fresh */ }
  sweep ??= newSweep();
  renderSetup();
  renderSweep();
  loadFiles();
  poll();
  initHotwire({
    options,
    calibrationsChanged: async () => { await loadCalibrations(); renderChannels(); },
  });
} catch (e) { showError(e); }
