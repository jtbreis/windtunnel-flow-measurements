import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["SIM_SPEED"] = "100"

import numpy as np

from webui.app import config as settings
from webui.app import hotwire
from webui.app.config import Config
from webui.app.hotwire import FitRequest
from webui.app.runner import Runner

ROOT = Path.cwd()


class HotWire(unittest.TestCase):
    """Calibrates on a simulated fan sweep, then uses the calibration on a second recording."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        os.chdir(self.dir.name)
        os.symlink(ROOT / "sensors", "sensors")
        folder = Path("calibrations")
        for module in (settings, hotwire):
            p = patch.object(module, "CALIBRATIONS", folder)
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        os.chdir(ROOT)
        self.dir.cleanup()

    def record(self, points, calibration="", **changes):
        data = json.loads((ROOT / "webui/presets/Hot-wire calibration with pitot.json").read_text())
        data.update(points=[{"label": p} for p in points], pause_each=False, sampling_time=5, **changes)
        data["channels"][2]["calibration"] = calibration
        runner = Runner()
        runner.record(Config(**data))
        end = time.time() + 30
        while runner.active and time.time() < end:
            time.sleep(0.01)
        self.assertEqual(runner.status["state"], "done", runner.status["message"])
        return runner.status

    def request(self, file, **changes):
        return FitRequest(**{"file": file, "hotwire": "hot-wire-unamplified", "reference": "pressure_1",
                             "automatic_zero": True, **changes})

    def test_calibrate_then_measure(self):
        sweep = self.record([f"fans={v}V" for v in (0, 3, 6, 9, 11, 13, 15, 18)])["file"]
        listed = hotwire.list_recordings()[0]
        self.assertEqual([p["label"] for p in listed["points"]][-3:], ["fans=13V", "fans=15V", "fans=18V"])
        self.assertEqual(listed["hotwires"], ["hot-wire", "hot-wire-unamplified"])
        for model in ("king", "polynomial"):
            with self.subTest(model=model):
                result = hotwire.save_calibration(model, self.request(sweep, model=model))
                self.assertEqual(result["zero"], "fans=0V")
                self.assertLess(result["rms_error"], 0.1)
                status = self.record(["single"], calibration=model, run_type="conditions")
                row = status["results"][0]["channels"][2]
                self.assertAlmostEqual(row["velocity"], 4, delta=0.3)  # the simulator blows at 4 m/s
                group = hotwire.open_recording(Path("output") / status["file"])["Run-single"]
                self.addCleanup(group.file.close)
                self.assertIn("Velocity in ms-1", group)  # the pitot tube keeps the name the scripts use
                velocity = group["Velocity in ms-1 (hot-wire-unamplified)/Velocity in ms-1 (hot-wire-unamplified)"][:]
                self.assertAlmostEqual(np.nanmean(velocity), row["velocity"], places=6)
                self.assertEqual(json.loads(group["hot-wire-unamplified"].attrs["Calibration"])["model"], model)
                done = hotwire.process(status["file"], "Run-single", "hot-wire-unamplified", model)
                self.assertAlmostEqual(done["stats"]["mean"], row["velocity"], places=6)
                self.assertEqual(done["warnings"], [])
                self.assertEqual(len(hotwire.process(status["file"], "Run-single", "hot-wire", model)["warnings"]), 1)
                json.dumps(done, allow_nan=False)

    def test_bad_fits_are_explained(self):
        sweep = self.record([f"fans={v}V" for v in (4, 6, 8, 10, 12)])["file"]
        self.assertIn("at least 6", hotwire.fit(self.request(sweep, degree=4))["fit_error"])
        with self.assertRaises(ValueError):
            hotwire.save_calibration("x", self.request(sweep, degree=4))
        self.assertIsNone(hotwire.fit(self.request(sweep, degree=3))["fit_error"])
        with self.assertRaises(ValueError):
            hotwire.fit(self.request("../" + sweep))
        falling = np.linspace(5, 1, 8), np.linspace(1, 6, 8)
        self.assertRaises(ValueError, hotwire.fit_curve, *falling, "king", 4)

    def test_known_king_coefficients(self):
        u = np.linspace(0, 6, 12)
        c = hotwire.fit_curve(np.sqrt(1.4 + 0.9 * u ** 0.45), u, "king", 4)
        self.assertAlmostEqual(c["A"], 1.4, places=3)
        self.assertAlmostEqual(c["B"], 0.9, places=3)
        self.assertAlmostEqual(c["n"], 0.45, places=3)

    def test_outside_the_calibration_there_is_no_velocity(self):
        calibration = {"model": "polynomial", "coefficients": [0, 1], "voltage_range": [1, 2]}
        np.testing.assert_array_equal(hotwire.apply(calibration, [0.9, 1, 1.5, 2, 2.1]), [np.nan, 1, 1.5, 2, np.nan])

    def test_spectrum_and_integral_time(self):
        rate, rng = 2000, np.random.default_rng(1)
        a, noise = np.exp(-1 / (rate * 0.02)), rng.normal(size=rate * 60)  # correlation time 20 ms
        u = np.empty_like(noise)
        u[0] = noise[0]
        for i in range(1, len(u)):
            u[i] = a * u[i - 1] + np.sqrt(1 - a * a) * noise[i]
        f, psd = hotwire.spectrum(u, rate)
        self.assertAlmostEqual(np.trapezoid(psd, f), u.var(), delta=0.15 * u.var())
        self.assertAlmostEqual(hotwire.integral_time(u, rate), 0.02, delta=0.005)

    def test_run_types(self):
        base = {"name": "x", "sampling_rate": 100, "sampling_time": 1, "temperature": 291, "ambient_pressure": 1e5,
                "channels": [{"name": "p", "channel": "ai0", "type": "pressure", "sensor": "PX653-0p1D5V"}]}
        old = lambda **kw: Config(**base, **kw).run_type
        self.assertEqual(old(use_traverse=True), "traverse")
        self.assertEqual(old(use_traverse=False, points=[{"label": "fans=6.5V"}]), "fans")
        self.assertEqual(old(points=[{"label": "X=280cm"}]), "conditions")
        for run_type, labels, ok in (("fans", ["fans=6V", "fans=6.5V"], True), ("fans", ["six"], False),
                                     ("fans", ["fans=6V", "fans=6.0V"], False), ("positions", ["X=1mm", "X=2mm"], True),
                                     ("positions", ["X=1mm", "X=1mm"], False), ("conditions", [""], False)):
            with self.subTest(run_type=run_type, labels=labels):
                config = Config(**base, run_type=run_type, points=[{"label": x} for x in labels])
                if ok:
                    config.check_points()
                else:
                    self.assertRaises(ValueError, config.check_points)


if __name__ == "__main__":
    unittest.main()
