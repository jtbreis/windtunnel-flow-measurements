"""Writes HDF5 files in the same layout as the scripts in experiments/."""
import re

import CoolProp.CoolProp as CP
import numpy as np
from data_acquisition import Experiment, Sensor, create_file, write_channel
from data_acquisition.h5writer import write_derived_quantity

from .config import OUTPUT

TO_PASCAL = {"Pa": 1, "kPa": 1e3, "mbar": 100, "bar": 1e5, "psi": 6894.757}
VELOCITY = "Velocity in ms-1"


class Converter:
    """Volts to the quantity shown on screen, using the lab package's own conversion."""

    def __init__(self, config):
        self.channels = config.channels
        self.sensors = [Sensor(type=c.type, name=c.sensor, serialnumber=c.serialnumber) for c in config.channels]
        self.rho = CP.PropsSI("D", "T", config.temperature, "P", config.ambient_pressure, "Air")

    def unit(self, i):
        # A hot wire has no calibration yet, so its bridge voltage is the meaningful number.
        return "V" if self.channels[i].type == "hotwire" else self.sensors[i].range_unit

    def value(self, i, raw):
        return raw if self.channels[i].type == "hotwire" else self.sensors[i].process_raw_data(raw)

    def velocity(self, i, raw):
        if not self.channels[i].velocity:
            return None
        pressure = self.sensors[i].process_raw_data(raw) * TO_PASCAL[self.sensors[i].range_unit]
        return np.sign(pressure) * np.sqrt(2 * np.abs(pressure) / self.rho)

    def summary(self, data):
        rows = []
        for i, channel in enumerate(self.channels):
            raw, sensor = data[i], self.sensors[i]
            value, velocity = self.value(i, raw), self.velocity(i, raw)
            margin = 0.02 * (sensor.U_max - sensor.U_min)
            rows.append({
                "name": channel.name, "unit": self.unit(i),
                "volts": float(raw.mean()), "mean": float(value.mean()), "std": float(value.std()),
                "velocity": None if velocity is None else float(velocity.mean()),
                "velocity_std": None if velocity is None else float(velocity.std()),
                "out_of_range": channel.type != "hotwire" and
                                bool(raw.mean() < sensor.U_min - margin or raw.mean() > sensor.U_max + margin),
            })
        return rows


class RunFile:
    def __init__(self, config, converter):
        OUTPUT.mkdir(exist_ok=True)
        self.config, self.converter = config, converter
        experiment = Experiment(name=config.name, daqmx_device=config.daqmx_device,
                                daqmx_device_name=config.daqmx_device_name, temperature=config.temperature,
                                ambient_pressure=config.ambient_pressure)
        simulated = config.mode == "simulation"
        safe_name = re.sub(r"[^\w.-]+", "_", config.name)
        experiment.change_filename(("SIMULATED_" if simulated else "")
                                   + f"{safe_name}_{experiment.date.replace(':', '-')}")
        experiment.set_sampling_parameters(config.sampling_rate, config.sampling_time)
        if config.comment:
            experiment.add_comment(config.comment)
        self.path = OUTPUT / experiment.filename.removeprefix("output/")
        self.file = create_file(experiment)
        self.file.attrs["Simulated"] = simulated
        self.file.attrs["Web UI Configuration"] = config.model_dump_json()
        self.points = 0

    def write(self, point, position, data):
        if self.config.use_traverse:
            # whole millimetres are written as integers, like the scripts do
            xyz = {a: int(v) if float(v).is_integer() else round(v, 4) for a, v in position.items()}
            group = self.file.create_group(f"X-{xyz['X']}_Y-{xyz['Y']}_Z-{xyz['Z']}")
            group.attrs.update(xyz)
            if point.label:
                group.attrs["label"] = point.label
        else:
            group = self.file.create_group(f"Run-{point.label}")
            group.attrs["run name"] = point.label

        several = sum(c.velocity for c in self.config.channels) > 1
        for i, (channel, sensor) in enumerate(zip(self.config.channels, self.converter.sensors)):
            write_channel(group, channel.name, sensor, data[i])
            attrs = group[channel.name].attrs
            attrs["Terminal Configuration"] = channel.terminal_config
            if channel.type == "hotwire":
                attrs["Overheat Ratio"] = channel.overheat_ratio
                attrs["Measurement Resistance"] = channel.measurement_resistance
            velocity = self.converter.velocity(i, data[i])
            if velocity is not None:
                write_derived_quantity(group, f"{VELOCITY} ({channel.name})" if several else VELOCITY, velocity)
        self.file.flush()
        self.points += 1

    def close(self):
        self.file.close()
        if not self.points:
            self.path.unlink()  # nothing was recorded
