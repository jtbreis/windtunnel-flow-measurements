"""Runs one job at a time (recording, live monitor or traverse move) in a background thread."""
import logging
import threading
import time
from collections import deque

import numpy as np

from .devices import DEVICES
from .storage import Converter, RunFile

log = logging.getLogger("uvicorn.error")


class Stopped(Exception):
    pass


class Busy(Exception):
    pass


class Live:
    """Signal averaged down to live_rate points per second, for the screen only."""

    def __init__(self):
        self.lock = threading.Lock()
        self.session = 0
        self.points, self.channels = deque(), []
        self.recording = False  # marks the points that go into the file

    def start(self, config, converter):
        with self.lock:
            self.session += 1
            self.converter, self.rate = converter, config.sampling_rate
            self.size = max(1, round(config.sampling_rate / config.live_rate))
            self.points = deque(maxlen=60 * config.live_rate)
            self.seq = self.count = 0
            self.rest = np.empty((len(config.channels), 0))
            self.channels = [{"name": c.name, "unit": converter.unit(i), "velocity": converter.has_velocity(i)}
                             for i, c in enumerate(config.channels)]

    def push(self, block):
        data = np.concatenate([self.rest, block], axis=1)
        bins = data.shape[1] // self.size
        self.rest = data[:, bins * self.size:]
        means = data[:, :bins * self.size].reshape(len(data), bins, self.size).mean(axis=2)
        with self.lock:
            for k in range(bins):
                self.seq += 1
                self.count += self.size
                row = []
                for i, volts in enumerate(means[:, k]):
                    u = self.converter.velocity(i, volts)
                    row.append([float(volts), float(self.converter.value(i, volts)), None if u is None or not np.isfinite(u) else float(u)])
                self.points.append((self.seq, round(self.count / self.rate, 4), row, self.recording))

    def since(self, session, seq):
        with self.lock:
            if session != self.session:
                seq = 0
            return {"session": self.session, "channels": self.channels,
                    "points": [p for p in self.points if p[0] > seq]}


class Runner:
    def __init__(self):
        self.lock = threading.Lock()
        self.stop_event, self.continue_event = threading.Event(), threading.Event()
        self.thread = None
        self.live = Live()
        self.status = {"job": None, "state": "idle", "message": "Ready", "results": [], "position": None}

    def update(self, **changes):
        self.status = {**self.status, **changes}  # replaced, never mutated, so readers see a whole one

    @property
    def active(self):
        return self.thread is not None and self.thread.is_alive()

    def _start(self, job, config, work, **status):
        with self.lock:
            if self.active:
                if self.status["job"] != "monitor":
                    raise Busy("Something is already running. Stop it first.")
                self.stop_event.set()
                self.thread.join(40)
                if self.thread.is_alive():
                    raise Busy("The live monitor has not stopped yet. Try again in a moment.")
            self.stop_event.clear()
            self.continue_event.clear()
            self.update(job=job, state="starting", message="Starting", mode=config.mode, **status)
            self.thread = threading.Thread(target=self._guard, args=(work, config), daemon=True)
            self.thread.start()

    def _guard(self, work, config):
        try:
            device = DEVICES[config.mode]
            device.health()  # fail now rather than halfway into a run
            self.update(state="done", message=work(config, device))
        except Stopped:
            job = self.status["job"]
            self.update(state="stopped", message="Live monitor stopped" if job == "monitor" else
                        f"Stopped. {len(self.status['results'])} point(s) saved." if job == "record" else "Stopped")
        except Exception as e:
            log.exception("job failed")
            self.update(state="error", message=str(e) or type(e).__name__)

    def stop(self):
        if self.active:
            self.stop_event.set()
            self.update(message="Stopping once the traverse has arrived" if self.status["state"] == "moving" else "Stopping")

    def proceed(self):
        if self.active and self.status["state"] == "waiting":
            self.continue_event.set()

    def _check_stop(self):
        if self.stop_event.is_set():
            raise Stopped

    def record(self, config):
        config.check_points()
        self._start("record", config, self._record, results=[], total=len(config.points), index=0, file=None,
                    run_type=config.run_type, use_traverse=config.use_traverse, axis=config.traverse.axis, progress=0)

    def monitor(self, config):
        self._start("monitor", config, self._monitor)

    def traverse(self, config, action, x, y):
        def work(config, device):
            self.update(state="moving", message={"home": "Homing", "move": "Moving", "zero": "Setting zero"}[action])
            self.update(position=device.traverse(action, config.traverse, x, y)["position"])
            return "Traverse ready"
        self._start("traverse", config, work)

    def _watch(self, config, device, until=None):
        for block in device.stream(config):
            self.live.push(block)
            self._check_stop()
            if until and until.is_set():
                return

    def _monitor(self, config, device):
        self.live.start(config, Converter(config))
        self.update(state="monitoring", message="Live signal, not recording")
        self._watch(config, device)

    def _acquire(self, config, device):
        blocks, got = [], 0
        self.live.recording = True
        try:
            for block in device.stream(config, config.samples):
                self._check_stop()
                blocks.append(block)
                got += block.shape[1]
                self.live.push(block)
                self.update(progress=got / config.samples)
        finally:
            self.live.recording = False
        return np.concatenate(blocks, axis=1)

    def _record(self, config, device):
        converter = Converter(config)
        file, t = RunFile(config, converter), config.traverse
        self.update(file=file.path.name, point_time=config.sampling_time)
        try:
            if config.use_traverse and t.home_first:
                self.update(state="moving", message="Homing traverse")
                self.update(position=device.traverse("home", t)["position"])
            for index, point in enumerate(config.points):
                self._check_stop()
                position = None
                where = point.label
                self.update(index=index, progress=0)
                if config.use_traverse:
                    where = ", ".join(f"{a} = {getattr(point, a.lower()):g} mm" for a in t.axis)
                    self.update(state="moving", message=f"Moving to {where}")
                    position = device.traverse("move", t, point.x, point.y)["position"]
                    self.update(position=position)
                    self._check_stop()
                device.set_condition(point)
                self.live.start(config, converter)
                if config.pause_each:
                    self.continue_event.clear()
                    self.update(state="waiting", message={
                        "fans": f"Set the fans to {point.label.removeprefix('fans=').removesuffix('V')} V, then press Continue",
                        "traverse": f"At {where}. Press Continue to record",
                        "positions": f"Move the probe to {where}, then press Continue",
                        "conditions": f"Set up “{where}”, then press Continue"}[config.run_type])
                    self._watch(config, device, self.continue_event)
                    self.live.start(config, converter)
                if config.use_traverse and t.settle_time:
                    self.update(state="settling", message=f"Letting the flow settle at {where}")
                    if self.stop_event.wait(t.settle_time):
                        raise Stopped
                self.update(state="recording", message=f"Recording {where}")
                data = self._acquire(config, device)
                self.update(state="saving", message=f"Saving {where}. Wait before changing anything")
                file.write(point, position, data)
                self.update(results=self.status["results"] + [{
                    "label": point.label, "x": position and position["X"], "y": position and position["Y"],
                    "time": time.time(), "channels": converter.summary(data)}])
            return f"Finished. {len(config.points)} point(s) saved."
        finally:
            self.update(state="saving", message="Saving the file")
            file.close()
            if not file.points:
                self.update(file=None)
