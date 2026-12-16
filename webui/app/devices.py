"""Two interchangeable back ends: a simulator, and the bridge on the lab computer."""
import json
import math
import os
import re
import time
from pathlib import Path

import numpy as np
import requests

BRIDGE_URL = os.environ.get("BRIDGE_URL", "http://host.docker.internal:18765").rstrip("/")


class DeviceError(Exception):
    pass


class Bridge:
    """Talks to webui/bridge.py, which runs where the NI driver and COM ports are."""

    def _call(self, path, body=None, timeout=900, **kw):
        try:
            if body is None:
                r = requests.get(BRIDGE_URL + path, timeout=timeout)
            else:
                r = requests.post(BRIDGE_URL + path, json=body, timeout=(5, timeout), **kw)
        except requests.RequestException as e:
            raise DeviceError(f"No answer from the hardware bridge at {BRIDGE_URL}. "
                              "Is webui/bridge.py running on the lab computer?") from e
        if r.status_code != 200:
            try:
                message = r.json()["error"]
            except (ValueError, KeyError):
                message = f"HTTP {r.status_code}"
            raise DeviceError(f"Hardware bridge: {message}")
        return r

    def health(self):
        r = self._call("/health", timeout=5)
        if '"windtunnel-bridge"' not in r.text:
            raise DeviceError(f"Another program is answering at {BRIDGE_URL}. "
                              "Start webui/bridge.py with a different --port and set BRIDGE_URL to match.")
        health = r.json()
        if not health.get("voltage_limits"):  # an older bridge would silently ignore them
            raise DeviceError("The hardware bridge is out of date and would ignore the voltage limits. "
                              "Stop webui/bridge.py on the lab computer and start it again.")
        return health

    def set_condition(self, point):
        pass

    def stream(self, config, samples=None):
        """Yield (channels, n) blocks of volts. samples=None runs until the caller stops iterating."""
        n_ch = len(config.channels)
        body = {"device": config.daqmx_device, "rate": config.sampling_rate, "samples": samples,
                "channels": [c.model_dump(include={"name", "channel", "terminal_config", "min_voltage", "max_voltage"})
                             for c in config.channels]}
        got, rest = 0, b""
        with self._call("/acquire", body, timeout=30, stream=True) as r:
            try:
                # reads of one bridge chunk (0.1 s), so the live view updates as data arrives
                for data in r.iter_content(8 * n_ch * max(1, config.sampling_rate // 10)):
                    data = rest + data
                    whole = len(data) // (8 * n_ch) * 8 * n_ch
                    data, rest = data[:whole], data[whole:]
                    if data:
                        block = np.frombuffer(data, "<f8").reshape(-1, n_ch).T
                        got += block.shape[1]
                        yield block
            except requests.RequestException:
                pass  # a short stream is reported below, with the bridge's own reason
        if got != samples:
            reason = self.health().get("last_error") or "the data stream ended early"
            raise DeviceError(f"Acquisition failed: {reason}")

    def traverse(self, action, settings, x=0.0, y=0.0):
        return self._call(f"/traverse/{action}", {"settings": settings.model_dump(), "x": x, "y": y}).json()


class Simulator:
    """Plausible signals so a setup can be rehearsed anywhere. Not a flow model."""

    def __init__(self):
        self.speed = float(os.environ.get("SIM_SPEED", 1))
        self.rng = np.random.default_rng()
        self.position = {"X": 0.0, "Y": 0.0, "Z": 0.0}
        self.u = 4.0

    def health(self):
        return {"devices": [], "ports": [], "daq_error": None}

    def set_condition(self, point):
        fan = re.search(r"([\d.]+)\s*V\b", point.label) if point.label else None
        self.u = min(6.0, 0.3 * float(fan[1])) if fan else 4.0

    def stream(self, config, samples=None):
        rate, done = config.sampling_rate, 0
        # boundary-layer-like profile along the traverse
        wall = math.hypot(self.position["X"], self.position["Y"])
        u = self.u * (1 - 0.7 * math.exp(-wall / 60)) if config.use_traverse else self.u
        block = max(1, rate // 10)
        slow, start = 0.0, time.monotonic()
        signals = [json.loads(Path(f"sensors/{c.type}/{c.sensor}.json").read_text(encoding="utf-8")) for c in config.channels]
        while samples is None or done < samples:
            n = block if samples is None else min(block, samples - done)
            slow = 0.9 * slow + 0.02 * self.rng.normal()
            v = np.maximum(u * (1 + slow + 0.03 * self.rng.normal(size=n)), 0)
            out = []
            for c, info in zip(config.channels, signals):
                sig, span = info["output_signal"], info["measurement_range"]
                if c.type == "hotwire":
                    out.append(np.sqrt(1.4 + 0.9 * v ** 0.45))
                else:
                    p = 0.5 * 1.2 * v ** 2 / (6894.757 if span["unit"] == "psi" else 1)
                    volts = sig["U_min"] + (p - span["min"]) / (span["max"] - span["min"]) * (sig["U_max"] - sig["U_min"])
                    out.append(volts + self.rng.normal(0, 0.002, n))
            done += n
            delay = start + done / rate / self.speed - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            yield np.array([np.clip(volts, c.min_voltage, c.max_voltage) for c, volts in zip(config.channels, out)])

    def traverse(self, action, settings, x=0.0, y=0.0):
        target = {"X": x if "X" in settings.axis else self.position["X"],
                  "Y": y if "Y" in settings.axis else self.position["Y"], "Z": 0.0}
        if action == "move":
            distance = max(abs(target[a] - self.position[a]) for a in "XY")
            mm_per_s = settings.stepspersec * settings.pitch / settings.stepsperrev
            time.sleep(min(3, distance / mm_per_s) / self.speed)
            self.position = target
        else:
            time.sleep((1 if action == "home" else 0) / self.speed)
            self.position = {"X": 0.0, "Y": 0.0, "Z": 0.0}
        return {"position": self.position}


DEVICES = {"simulation": Simulator(), "hardware": Bridge()}
