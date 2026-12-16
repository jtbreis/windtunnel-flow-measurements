"""Writes HDF5 files in the same layout as the scripts in experiments/."""
import json
import re

import numpy as np
from data_acquisition import Experiment, Sensor, create_file, write_channel
from data_acquisition.h5writer import write_derived_quantity

from .config import OUTPUT
from .hotwire import TO_PASCAL, air_density, apply, load_calibration, pitot_velocity

VELOCITY = "Velocity in ms-1"


class Converter:
    """Volts to the quantity shown on screen, using the lab package's own conversion."""

    def __init__(self, config):
        self.channels = config.channels
        self.sensors = [Sensor(type=c.type, name=c.sensor, serialnumber=c.serialnumber) for c in config.channels]
        self.rho = air_density(config.temperature, config.ambient_pressure)
        self.calibrations = [load_calibration(c.calibration) if c.calibration else None for c in config.channels]

    def has_velocity(self, i):
        return self.channels[i].velocity or self.calibrations[i] is not None

    def unit(self, i):
        # The sensor file has no meaningful conversion for a hot wire; velocity comes from its calibration.
        return "V" if self.channels[i].type == "hotwire" else self.sensors[i].range_unit

    def value(self, i, raw):
        return raw if self.channels[i].type == "hotwire" else self.sensors[i].process_raw_data(raw)

    def velocity(self, i, raw):
        if self.calibrations[i]:
            return apply(self.calibrations[i], raw)  # NaN outside the calibrated voltages
        if not self.channels[i].velocity:
            return None
        pressure = self.sensors[i].process_raw_data(raw) * TO_PASCAL[self.sensors[i].range_unit]
        return pitot_velocity(pressure, self.rho)

    @staticmethod
    def at_limit(channel, raw):
        margin = 0.001 * (channel.max_voltage - channel.min_voltage)
        return bool(raw.min() <= channel.min_voltage + margin or raw.max() >= channel.max_voltage - margin)

    def summary(self, data):
        rows = []
        for i, channel in enumerate(self.channels):
            raw, sensor = data[i], self.sensors[i]
            value, velocity = self.value(i, raw), self.velocity(i, raw)
            valid = None if velocity is None else velocity[np.isfinite(velocity)]
            margin = 0.02 * (sensor.U_max - sensor.U_min)
            rows.append({
                "name": channel.name, "unit": self.unit(i),
                "volts": float(raw.mean()), "mean": float(value.mean()), "std": float(value.std()),
                "has_velocity": velocity is not None,
                "velocity": float(valid.mean()) if valid is not None and len(valid) else None,
                "velocity_std": float(valid.std()) if valid is not None and len(valid) else None,
                "outside_calibration": 1 - len(valid) / len(raw) if self.calibrations[i] else 0,
                "out_of_range": channel.type != "hotwire" and
                                bool(raw.mean() < sensor.U_min - margin or raw.mean() > sensor.U_max + margin),
                # 0.1 % margin: a saturated card reads a hair inside the limit after its calibration scaling
                "at_limit": self.at_limit(channel, raw),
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
            attrs["Minimum Voltage"] = channel.min_voltage
            attrs["Maximum Voltage"] = channel.max_voltage
            if channel.type == "hotwire":
                attrs["Overheat Ratio"] = channel.overheat_ratio
                attrs["Measurement Resistance"] = channel.measurement_resistance
            velocity = self.converter.velocity(i, data[i])
            if self.converter.calibrations[i]:
                attrs["Calibration Name"] = channel.calibration
                attrs["Calibration"] = json.dumps(self.converter.calibrations[i])
                write_derived_quantity(group, f"{VELOCITY} ({channel.name})", velocity)
            elif velocity is not None:
                write_derived_quantity(group, f"{VELOCITY} ({channel.name})" if several else VELOCITY, velocity)
        self.file.flush()
        self.points += 1

    def close(self):
        self.file.close()
        if not self.points:
            self.path.unlink()  # nothing was recorded
