import json
import os
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path.cwd()
os.environ["SIM_SPEED"] = "100"

import h5py
import numpy as np

from webui.app.config import Config
from webui.app.runner import Busy, Runner


class Recording(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        os.chdir(self.dir.name)
        os.symlink(ROOT / "sensors", "sensors")
        self.runner = Runner()

    def tearDown(self):
        self.runner.stop()
        if self.runner.thread:
            self.runner.thread.join(10)
        os.chdir(ROOT)
        self.dir.cleanup()

    def preset(self, name, **changes):
        return Config(**{**json.loads((ROOT / "webui/presets" / f"{name}.json").read_text()), **changes})

    def finish(self):
        end = time.time() + 30
        while self.runner.active and time.time() < end:
            self.runner.proceed()
            time.sleep(0.01)
        return self.runner.status

    def test_traverse_layout_matches_scripts(self):
        config = self.preset("Wind tunnel flow speed (traverse)", points=[{"x": 0}, {"x": 2.5}])
        self.runner.record(config)
        status = self.finish()
        self.assertEqual(status["state"], "done", status["message"])
        with h5py.File(Path("output") / status["file"]) as f:
            self.assertEqual(set(f), {"X-0_Y-0_Z-0", "X-2.5_Y-0_Z-0"})
            group = f["X-2.5_Y-0_Z-0"]
            self.assertEqual(group["pressure_1/raw_data"].shape, (400 * 30,))
            self.assertEqual(group["pressure_1/Pressure in Pa"].shape, (400 * 30,))
            velocity = group["Velocity in ms-1/Velocity in ms-1"][:]
            self.assertAlmostEqual(velocity.mean(), status["results"][1]["channels"][0]["velocity"], places=6)
            self.assertTrue(f.attrs["Simulated"])
            self.assertEqual(f.attrs["Sampling Rate"], 400)

    def test_operating_conditions_three_channels_and_live_rate(self):
        config = self.preset("Hot-wire calibration with pitot", live_rate=10)
        self.runner.record(config)
        status = self.finish()
        self.assertEqual(status["state"], "done", status["message"])
        self.assertEqual(len(self.runner.live.since(0, 0)["points"]), 10 * 10)
        with h5py.File(Path("output") / status["file"]) as f:
            self.assertEqual(len(f), 6)
            self.assertEqual(set(f["Run-fans=6V"]), {"pressure_1", "hot-wire", "hot-wire-unamplified", "Velocity in ms-1"})
            self.assertEqual(f["Run-fans=6V/hot-wire"].attrs["Overheat Ratio"], "1.6")

    def test_voltage_limits(self):
        config = self.preset("Hot-wire calibration with pitot")
        self.assertEqual((config.channels[1].min_voltage, config.channels[1].max_voltage), (-5, 5))
        channels = [c.model_dump() for c in config.channels]
        channels[0].update(min_voltage=0, max_voltage=1.5)
        self.runner.record(self.preset("Hot-wire calibration with pitot", channels=channels))
        status = self.finish()
        self.assertEqual(status["state"], "done", status["message"])
        self.assertEqual([c["at_limit"] for c in status["results"][-1]["channels"]], [True, False, False])
        with h5py.File(Path("output") / status["file"]) as f:
            pressure = f["Run-fans=11V/pressure_1"]
            self.assertEqual(pressure.attrs["Maximum Voltage"], 1.5)
            self.assertLessEqual(pressure["raw_data"][:].max(), 1.5)
        for low, high in ((2, 1), (1, 1), (-11, 5), (0, 11)):
            with self.subTest(low=low, high=high), self.assertRaises(ValueError):
                channels[0].update(min_voltage=low, max_voltage=high)
                self.preset("Hot-wire calibration with pitot", channels=channels)

    def test_each_channel_keeps_its_own_range(self):
        channels = [c.model_dump() for c in self.preset("Hot-wire calibration with pitot").channels]
        ranges = [(0, 5), (-10, 10), (-2, 2)]
        for channel, (low, high) in zip(channels, ranges):
            channel.update(min_voltage=low, max_voltage=high)
        self.runner.record(self.preset("Hot-wire calibration with pitot", channels=channels))
        status = self.finish()
        self.assertEqual(status["state"], "done", status["message"])
        with h5py.File(Path("output") / status["file"]) as f:
            stored = [f["Run-fans=6V"][c["name"]].attrs for c in channels]
            self.assertEqual([(a["Minimum Voltage"], a["Maximum Voltage"]) for a in stored], ranges)

    def test_outdated_bridge_is_refused(self):
        from unittest.mock import Mock, patch
        from webui.app.devices import Bridge, DeviceError
        for extra, ok in (({}, False), ({"voltage_limits": True}, True)):
            body = {"service": "windtunnel-bridge", **extra}
            reply = Mock(text=json.dumps(body), json=lambda: body)
            with patch.object(Bridge, "_call", return_value=reply):
                if ok:
                    self.assertEqual(Bridge().health(), body)
                else:
                    self.assertRaises(DeviceError, Bridge().health)

    def test_sensor_voltage_limits_map_to_its_range(self):
        from data_acquisition import Sensor
        for path in (ROOT / "sensors").glob("*/*.json"):
            with self.subTest(sensor=path.stem):
                sensor = Sensor(path.parent.name, path.stem, "")
                self.assertAlmostEqual(sensor.process_raw_data(sensor.U_min), sensor.range_min)
                self.assertAlmostEqual(sensor.process_raw_data(sensor.U_max), sensor.range_max)

    def test_live_view_averages_full_rate_data(self):
        config = self.preset("Hot-wire calibration with pitot", live_rate=50)
        from webui.app.storage import Converter
        self.runner.live.start(config, Converter(config))
        for block in np.array_split(np.tile(np.arange(100.0), (len(config.channels), 1)), 7, axis=1):
            self.runner.live.push(block)
        points = self.runner.live.since(0, 0)["points"]
        self.assertEqual([p[2][0][0] for p in points], [9.5, 29.5, 49.5, 69.5, 89.5])
        self.assertFalse(any(p[3] for p in points))  # not recording

    def test_stop_before_first_point_leaves_no_file(self):
        self.runner.record(self.preset("Hot-wire calibration with pitot"))
        time.sleep(0.3)
        with self.assertRaises(Busy):
            self.runner.record(self.preset("Hot-wire calibration with pitot"))
        self.runner.stop()
        self.runner.thread.join(10)
        self.assertEqual(self.runner.status["state"], "stopped")
        self.assertEqual(list(Path("output").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
