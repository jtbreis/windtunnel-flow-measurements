"""Hot-wire calibration against a pitot tube, and velocity statistics from calibrated recordings."""
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Literal

import CoolProp.CoolProp as CP
import h5py
import numpy as np
from data_acquisition import Sensor
from pydantic import BaseModel, Field

from .config import FAN_LABEL, OUTPUT, calibration_path, CALIBRATIONS

TO_PASCAL = {"Pa": 1, "kPa": 1e3, "mbar": 100, "bar": 1e5, "psi": 6894.757}
CLIPPED = 0.01  # points with more samples at a voltage limit than this are left out by default
_scans = {}


def air_density(temperature, pressure):
    return CP.PropsSI("D", "T", float(temperature), "P", float(pressure), "Air")


def pitot_velocity(pressure, rho):
    return np.sign(pressure) * np.sqrt(2 * np.abs(pressure) / rho)


# ---------- calibrations ----------

def load_calibration(name):
    path = calibration_path(name)
    if not path.is_file():
        raise ValueError(f"the calibration '{name}' does not exist")
    return json.loads(path.read_text(encoding="utf-8"))


def list_calibrations():
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(CALIBRATIONS.glob("*.json"))}


def evaluate(calibration, volts):
    """The fitted curve, also outside the range it was fitted on."""
    c = calibration["coefficients"]
    if calibration["model"] == "king":  # E^2 = A + B U^n
        return (np.maximum(np.square(volts) - c["A"], 0) / c["B"]) ** (1 / c["n"])
    return np.polynomial.polynomial.polyval(volts, c)


def apply(calibration, volts):
    """Velocity in m/s. NaN outside the calibrated voltages: the curve means nothing there."""
    volts = np.asarray(volts, dtype=float)
    low, high = calibration["voltage_range"]
    return np.where((volts >= low) & (volts <= high), evaluate(calibration, volts), np.nan)


def fit_curve(volts, velocity, model, degree):
    if model == "polynomial":
        if len(volts) < degree + 2:
            raise ValueError(f"a polynomial of degree {degree} needs at least {degree + 2} points; {len(volts)} are selected")
        return [float(c) for c in np.polynomial.Polynomial.fit(volts, velocity, degree).convert().coef]
    if len(volts) < 5:
        raise ValueError(f"King's law needs at least 5 points; {len(volts)} are selected")
    hint = "King's law needs a bridge voltage that is positive and rises with velocity. Use a polynomial for an amplified signal"
    if min(volts) <= 0 or min(velocity) < 0 or np.corrcoef(volts, velocity)[0, 1] <= 0:
        raise ValueError(hint)
    best = None
    for n in np.arange(0.2, 0.801, 0.005):
        x = np.column_stack([np.ones(len(velocity)), velocity ** n])
        (a, b), *_ = np.linalg.lstsq(x, volts ** 2, rcond=None)
        error = np.sum((x @ [a, b] - volts ** 2) ** 2)
        if b > 0 and (best is None or error < best[0]):
            best = error, a, b, n
    if best is None:
        raise ValueError(hint)
    return dict(zip(("A", "B", "n"), map(float, best[1:])))


# ---------- recordings ----------

def recording_path(name):
    path = OUTPUT / name
    if Path(name).name != name or path.suffix != ".h5" or not path.is_file():
        raise ValueError("no such recording")
    return path


def open_recording(path):
    return h5py.File(path, "r", locking=False)


def _kind(group):
    return str(group.attrs.get("Measurement Type", "")).lower() if isinstance(group, h5py.Group) and "raw_data" in group else ""


def _order(label):
    """Numbers by size, so 10V comes after 9V."""
    return [(0, float(t), "") if re.fullmatch(r"\d+(\.\d+)?", t) else (1, 0.0, t)
            for t in re.split(r"(\d+(?:\.\d+)?)", label) if t]


def label_of(group):
    return group.removeprefix("Run-")


def scan(path):
    stat = path.stat()
    key = (path.name, stat.st_mtime_ns, stat.st_size)
    if key not in _scans:
        try:
            with open_recording(path) as f:
                groups = [g for g in f if isinstance(f[g], h5py.Group) and any(_kind(f[g][c]) for c in f[g])]
                kinds = {c: _kind(f[groups[0]][c]) for c in f[groups[0]]} if groups else {}
                _scans[key] = {"groups": sorted(groups, key=lambda g: _order(label_of(g))),
                               "hotwires": [c for c, k in kinds.items() if k == "hotwire"],
                               "pressures": [c for c, k in kinds.items() if k == "pressure"]}
        except OSError:  # not closed properly
            _scans[key] = {"groups": [], "hotwires": [], "pressures": []}
    return _scans[key]


def list_recordings(skip=None):
    """Recordings that contain a hot wire, newest first."""
    found = []
    for path in sorted(OUTPUT.glob("*.h5"), key=lambda p: -p.stat().st_mtime):
        if path.name == skip:
            continue
        info = scan(path)
        if info["groups"] and info["hotwires"]:
            found.append({"name": path.name, "points": [{"group": g, "label": label_of(g)} for g in info["groups"]],
                          "hotwires": info["hotwires"], "pressures": info["pressures"]})
    return found


def _at_limit(group, raw):
    # the scripts never set limits, so their files have the driver's +-5 V
    low, high = float(group.attrs.get("Minimum Voltage", -5)), float(group.attrs.get("Maximum Voltage", 5))
    margin = 0.001 * (high - low)
    return float(np.mean((raw <= low + margin) | (raw >= high - margin)))


def calibration_points(file, hotwire, reference, reference_sensor=""):
    """Mean hot-wire voltage and pitot pressure of every point in a recording."""
    path = recording_path(file)
    sensor = Sensor("pressure", reference_sensor, "") if reference_sensor else None
    points = []
    with open_recording(path) as f:
        for name in scan(path)["groups"]:
            group = f[name]
            if hotwire not in group or reference not in group:
                continue
            volts, raw = group[hotwire]["raw_data"][:], group[reference]["raw_data"][:]
            if sensor:
                pressure = sensor.process_raw_data(raw.mean()) * TO_PASCAL[sensor.range_unit]
            else:
                dataset = next(d for d in group[reference] if d.startswith("Pressure in "))
                pressure = group[reference][dataset][:].mean() * TO_PASCAL[dataset.removeprefix("Pressure in ")]
            label = label_of(name)
            fan = FAN_LABEL.fullmatch(label)
            points.append({"label": label, "volts": float(volts.mean()), "volts_std": float(volts.std()),
                           "pressure": float(pressure), "reference_volts": float(raw.mean()),
                           "clipped": max(_at_limit(group[hotwire], volts), _at_limit(group[reference], raw)),
                           "no_wind": bool(fan and float(fan[1]) == 0)})
        if not points:
            raise ValueError("this recording has no point with both the hot wire and the pitot tube")
        attrs = f.attrs
        return {"points": points, "temperature": float(attrs["Ambient Temperature"]),
                "ambient_pressure": float(attrs["Ambient Pressure"]), "recorded": str(attrs.get("Date", "")),
                "simulated": bool(attrs.get("Simulated", False)),
                "sensor": reference_sensor or str(f[scan(path)["groups"][0]][reference].attrs.get("Sensor", ""))}


class FitRequest(BaseModel):
    file: str
    hotwire: str
    reference: str
    reference_sensor: str = Field("", pattern=r"^[\w .-]*$")  # empty: as recorded
    model: Literal["polynomial", "king"] = "polynomial"
    degree: int = Field(4, ge=2, le=5)
    zero: str | None = None         # label of the point without wind, None for no correction
    use: list[str] | None = None    # labels to fit, None for all that were not clipped
    automatic_zero: bool = False


def fit(request):
    data = calibration_points(request.file, request.hotwire, request.reference, request.reference_sensor)
    points = data["points"]
    zero = request.zero
    if request.automatic_zero:
        zero = next((p["label"] for p in points if p["no_wind"]), None)
    offset = next((p["pressure"] for p in points if p["label"] == zero), None) if zero is not None else 0.0
    if offset is None:
        raise ValueError(f"there is no point '{zero}'")
    rho = air_density(data["temperature"], data["ambient_pressure"])
    for p in points:
        p["velocity"] = float(pitot_velocity(p["pressure"] - offset, rho))
        p["used"] = p["clipped"] <= CLIPPED if request.use is None else p["label"] in request.use
    result = {**data, "zero": zero, "offset": offset, "hotwire": request.hotwire, "reference": request.reference,
              "model": request.model, "degree": request.degree, "file": request.file, "warnings": [], "fit_error": None}
    warnings = result["warnings"]
    resting = next((p for p in points if p["no_wind"]), None)
    if resting and abs(resting["pressure"]) > 1:
        warnings.append(f"Without wind the pitot tube reads {resting['pressure']:.1f} Pa ({resting['reference_volts']:.3f} V). "
                        "Check that the right pressure sensor is selected: a wrong one also gives a wrong slope, "
                        "which the zero correction cannot repair.")
    if any(p["used"] and p["clipped"] > CLIPPED for p in points):
        warnings.append("Some selected points reached a voltage limit, so their averages are wrong.")

    used = [p for p in points if p["used"]]
    volts, velocity = (np.array([p[k] for p in used]) for k in ("volts", "velocity"))
    try:
        result["coefficients"] = fit_curve(volts, velocity, request.model, request.degree)
    except ValueError as e:
        result["fit_error"] = str(e)
        return result
    result["voltage_range"] = [float(volts.min()), float(volts.max())]
    result["velocity_range"] = [float(velocity.min()), float(velocity.max())]
    for p in points:
        p["error"] = float(evaluate(result, p["volts"]) - p["velocity"]) if p["used"] else None
    result["rms_error"] = float(np.sqrt(np.mean([p["error"] ** 2 for p in used])))
    e = np.linspace(*result["voltage_range"], 200)
    u = evaluate(result, e)
    result["curve"] = [[float(a), float(b)] for a, b in zip(e, u)]
    if np.ptp(np.sign(np.diff(u))) > 0:
        warnings.append("The curve turns around, so one voltage does not mean one velocity. "
                        "Lower the degree or leave out points.")
    return result


def save_calibration(name, request):
    result = fit(request)
    if result["fit_error"]:
        raise ValueError(result["fit_error"])
    del result["curve"], result["fit_error"]
    result["created"] = datetime.now().isoformat(timespec="seconds")
    CALIBRATIONS.mkdir(parents=True, exist_ok=True)
    calibration_path(name).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


# ---------- processing ----------

def spectrum(u, rate):
    """One-sided power spectral density (Welch, Hann windows of about 1 s), averaged into logarithmic bins."""
    size = min(len(u), 2 ** int(np.ceil(np.log2(rate))))
    window = np.hanning(size)
    starts = range(0, len(u) - size + 1, max(1, size // 2))
    psd = sum(np.abs(np.fft.rfft((u[s:s + size] - u[s:s + size].mean()) * window)) ** 2 for s in starts)
    psd = 2 * psd / (len(starts) * rate * np.sum(window ** 2))
    frequency = np.fft.rfftfreq(size, 1 / rate)[1:-1]
    bins = np.digitize(frequency, np.geomspace(frequency[0], frequency[-1], 160))
    count = np.bincount(bins)
    keep = count > 0
    return (np.bincount(bins, frequency)[keep] / count[keep], np.bincount(bins, psd[1:-1])[keep] / count[keep])


def integral_time(u, rate):
    """Integral of the autocorrelation up to its first zero crossing, from blocks of about 4 s."""
    size = min(len(u), 4 * rate)
    u = u - u.mean()
    total = np.zeros(size)
    for s in range(0, len(u) - size + 1, size):
        f = np.fft.rfft(u[s:s + size], 2 * size)
        total += np.fft.irfft(np.abs(f) ** 2)[:size] / np.arange(size, 0, -1)
    if total[0] <= 0:
        return None
    rho = total / total[0]
    negative = np.flatnonzero(rho <= 0)
    if not len(negative):
        return None
    rho = rho[:negative[0] + 1]
    return float((rho.sum() - (rho[0] + rho[-1]) / 2) / rate)


def process(file, group_name, hotwire, calibration_name):
    path, calibration = recording_path(file), load_calibration(calibration_name)
    with open_recording(path) as f:
        if group_name not in scan(path)["groups"] or hotwire not in f[group_name]:
            raise ValueError("this recording has no such point or hot wire")
        group = f[group_name][hotwire]
        raw, clipped = group["raw_data"][:], None
        clipped = _at_limit(group, raw)
        rate, temperature = int(f.attrs["Sampling Rate"]), float(f.attrs["Ambient Temperature"])
    u = apply(calibration, raw)
    valid = np.isfinite(u)
    outside = float(1 - valid.mean())
    low, high = calibration["voltage_range"]
    warnings = []
    if clipped > 0:
        warnings.append(f"{clipped:.1%} of the samples reached a voltage limit.")
    if outside > 0.001:
        warnings.append(f"{outside:.1%} of the samples are outside the calibrated {low:.3f} to {high:.3f} V and are left out. "
                        + ("The statistics are not reliable." if outside > 0.05 else "This slightly biases the statistics."))
    if calibration["hotwire"] != hotwire:
        warnings.append(f"This calibration was made for '{calibration['hotwire']}', not '{hotwire}'. "
                        "The amplified and unamplified signals need their own calibrations.")
    if abs(temperature - calibration["temperature"]) > 2:
        warnings.append(f"The air was {temperature - calibration['temperature']:+.1f} K compared with the calibration. "
                        "No temperature correction is applied.")
    result = {"warnings": warnings, "outside": outside, "clipped": clipped, "rate": rate, "seconds": len(raw) / rate, "stats": None}
    if valid.sum() < 100:
        return result

    good = u[valid]
    mean, std = good.mean(), good.std()
    z = (good - mean) / std if std > 0 else np.zeros_like(good)
    # gaps are bridged only where a continuous signal is needed
    filled = u if valid.all() else np.interp(np.arange(len(u)), np.flatnonzero(valid), good)
    time_scale = integral_time(filled, rate)
    result["stats"] = {"mean": float(mean), "rms": float(std), "intensity": float(std / mean) if mean > 0 else None,
                       "skewness": float(np.mean(z ** 3)), "flatness": float(np.mean(z ** 4)),
                       "integral_time": time_scale, "integral_length": time_scale and float(time_scale * mean)}
    size = max(1, len(u) // 1000)
    blocks = filled[:len(filled) // size * size].reshape(-1, size)
    t = (np.arange(len(blocks)) + 0.5) * size / rate
    result["trace"] = np.round(np.column_stack([t, blocks.mean(1), blocks.min(1), blocks.max(1)]), 5).tolist()
    density, edges = np.histogram(good, 60, density=True)
    result["histogram"] = np.column_stack([(edges[1:] + edges[:-1]) / 2, density]).tolist()
    f, psd = spectrum(filled, rate)
    result["spectrum"] = np.column_stack([f, psd]).tolist()
    return result
