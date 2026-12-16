"""Hardware bridge for the web interface.

Docker containers cannot use the NI-DAQmx driver or COM ports of a Windows PC. This small
server runs directly on the lab computer, in the conda environment the scripts already use,
and gives the container access to both:

    conda activate experiments
    python webui/bridge.py

It only accepts connections from this computer unless you pass --host.
"""
import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import nidaqmx
import nidaqmx.system
import numpy as np
from nidaqmx.constants import AcquisitionType, TerminalConfiguration
from serial.tools import list_ports
from traverse_controller import Traverse


class BridgeTraverse(Traverse):
    """The lab's Traverse, with waits that also hold for reverse and two-axis moves."""

    def calculate_steps(self, distance):
        # int() would drop a step when 0.1 mm comes out as 15.9999 steps
        return int(round(distance / self.pitch * self.stepsperrev))

    @property
    def mm_per_second(self):
        return self.stepspersec * self.pitch / self.stepsperrev

    def go(self, x, y):
        target = {k: v for k, v, axes in (("x", x, (1, 3)), ("y", y, (2, 3))) if self.axis in axes}
        for axis, value in target.items():
            if abs(value) > 860:
                raise ValueError(f"{axis} = {value} mm is outside the 860 mm travel")
        steps = [self.calculate_steps(v - getattr(self, k)) for k, v in target.items()]
        if not any(steps):
            return
        self.move_to(**target)
        # move_to waits for max(steps), which is too short when the longest move is negative
        time.sleep((max(map(abs, steps)) - abs(max(steps))) / self.stepspersec)


state = {"traverse": None, "key": None, "known": False, "last_error": None}
daq_lock, traverse_lock = threading.Lock(), threading.Lock()


def get_traverse(s):
    key = tuple(s[k] for k in ("axis", "port", "baudrate", "stepspersec", "pitch", "stepsperrev"))
    old = state["traverse"]
    if key != state["key"]:
        if old:
            old.serial.close()
        # parse_axis wants a list, otherwise "XY" is read as "X"
        new = BridgeTraverse(axis=[s["axis"]], stepspersec=s["stepspersec"], pitch=s["pitch"],
                             stepsperrev=s["stepsperrev"])
        state.update(traverse=None, key=None)
        new.init_serial(port=s["port"], baudrate=s["baudrate"], timeout=1)
        if old:
            new.x, new.y = old.x, old.y
        state.update(traverse=new, key=key)
    return state["traverse"]


def run_traverse(action, body):
    s = body["settings"]
    with traverse_lock:
        t = get_traverse(s)
        try:
            if action == "home":
                wait = s["home_wait"]
                if state["known"]:  # long enough for the way back from where we are
                    wait = max(wait, max(abs(t.x), abs(t.y)) / t.mm_per_second + 2)
                t.home_axis(wait=wait)
                t.x = t.y = 0
                state["known"] = True
            elif action == "move":
                t.go(body["x"], body["y"])
            elif action == "zero":
                t.x = t.y = 0
                state["known"] = False
            else:
                raise ValueError(f"unknown action {action}")
        except Exception:
            state["known"] = False
            raise
        return {"position": {k: float(v) for k, v in t.get_position().items()}}


def health():
    try:
        devices = [{"name": d.name, "product": d.product_type} for d in nidaqmx.system.System.local().devices]
        error = None
    except Exception as e:  # driver missing or not responding
        devices, error = [], str(e).strip().splitlines()[0]
    return {"service": "windtunnel-bridge", "devices": devices, "daq_error": error, "ports": [p.device for p in list_ports.comports()],
            "last_error": state["last_error"], "voltage_limits": True}


class Handler(BaseHTTPRequestHandler):
    def reply(self, body, code=200):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply(health()) if self.path == "/health" else self.reply({"error": "not found"}, 404)

    def do_POST(self):
        # Browsers may not send this type across sites, so web pages cannot move the traverse.
        if self.headers.get("Content-Type") != "application/json":
            return self.reply({"error": "send application/json"}, 415)
        self.streaming = False
        try:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path == "/acquire":
                self.acquire(body)
            elif self.path.startswith("/traverse/"):
                self.reply(run_traverse(self.path.rsplit("/", 1)[1], body))
            else:
                self.reply({"error": "not found"}, 404)
        except ConnectionError:
            self.close_connection = True  # the web interface stopped listening
        except Exception as e:
            print(f"Error: {e}")
            state["last_error"] = str(e)
            if self.streaming:
                self.close_connection = True  # headers are out; a short stream signals the failure
            else:
                self.reply({"error": str(e)}, 500)

    def acquire(self, body):
        """Stream volts as little-endian float64, one value per channel, sample after sample."""
        rate, samples = body["rate"], body["samples"]
        if not daq_lock.acquire(timeout=5):
            raise RuntimeError("the DAQ device is busy with another acquisition")
        try:
            state["last_error"] = None
            with nidaqmx.Task() as task:
                for c in body["channels"]:
                    task.ai_channels.add_ai_voltage_chan(
                        f"{body['device']}/{c['channel']}", name_to_assign_to_channel=c["name"],
                        terminal_config=TerminalConfiguration[c["terminal_config"]],
                        min_val=c["min_voltage"], max_val=c["max_voltage"])
                if samples:
                    task.timing.cfg_samp_clk_timing(rate=rate, sample_mode=AcquisitionType.FINITE,
                                                    samps_per_chan=samples)
                else:
                    task.timing.cfg_samp_clk_timing(rate=rate, sample_mode=AcquisitionType.CONTINUOUS,
                                                    samps_per_chan=max(1000, rate * 10))
                task.start()
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                if samples:
                    self.send_header("Content-Length", str(samples * len(body["channels"]) * 8))
                self.end_headers()
                self.streaming = True
                done, chunk = 0, max(1, rate // 10)
                while not samples or done < samples:
                    n = min(chunk, samples - done) if samples else chunk
                    data = np.array(task.read(number_of_samples_per_channel=n, timeout=n / rate + 5), ndmin=2)
                    self.wfile.write(data.T.astype("<f8").tobytes())
                    done += n
        finally:
            daq_lock.release()

    def log_message(self, fmt, *args):
        if self.path != "/health":
            super().log_message(fmt, *args)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Hardware bridge for the wind tunnel web interface")
    parser.add_argument("--host", default="127.0.0.1", help="address to listen on (default: this computer only)")
    parser.add_argument("--port", type=int, default=18765)
    args = parser.parse_args()
    print(f"Hardware bridge on http://{args.host}:{args.port}  (Ctrl+C to quit)")
    info = health()
    print("DAQ devices:", ", ".join(f"{d['name']} ({d['product']})" for d in info["devices"]) or info["daq_error"] or "none")
    print("Serial ports:", ", ".join(info["ports"]) or "none")
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
