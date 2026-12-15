"""What a measurement looks like, and where its files live."""
import json
import os
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

# data_acquisition reads "sensors/" and writes "output/" relative to the working directory.
SENSORS = Path("sensors")
OUTPUT = Path("output")
PRESETS = Path(os.environ.get("PRESETS_DIR", "webui/presets"))
TRAVEL_MM = 860  # limit in traverse_controller

# Total samples/s shared by all channels, from the NI data sheets.
DAQ_DEVICES = {"NI PCI-6031E": 100_000, "NI USB-6001": 20_000}
MAX_SAMPLES = 50_000_000


def list_sensors():
    found = []
    for path in sorted(SENSORS.glob("*/*.json")):
        info = json.loads(path.read_text(encoding="utf-8"))
        found.append({
            "type": path.parent.name,
            "name": path.stem,
            "model": info["model"],
            "manufacturer": info["manufacturer"],
            "range": info["measurement_range"],
            "signal": info["output_signal"],
            "calibrations": sorted(p.stem for p in (path.parent / "calibrations").glob("*.json")
                                   if json.loads(p.read_text(encoding="utf-8")).get("model") == path.stem),
        })
    return found


def h5_name(value):
    value = value.strip()
    if not value or "/" in value or value in (".", ".."):
        raise ValueError("must not be empty or contain '/'")
    return value


class Channel(BaseModel):
    name: str
    channel: str = Field(pattern=r"^ai\d{1,3}$")
    type: str
    sensor: str
    serialnumber: str = Field("", pattern=r"^[\w .-]*$")
    terminal_config: Literal["RSE", "NRSE", "DIFF"] = "RSE"
    velocity: bool = False
    overheat_ratio: str = ""
    measurement_resistance: str = ""

    _name = field_validator("name")(h5_name)

    @model_validator(mode="after")
    def known_sensor(self):
        if not any(s["type"] == self.type and s["name"] == self.sensor for s in list_sensors()):
            raise ValueError(f"unknown {self.type} sensor '{self.sensor}'")
        if self.velocity and self.type != "pressure":
            raise ValueError("velocity can only be derived from a pressure sensor")
        return self


class TraverseSettings(BaseModel):
    axis: Literal["X", "Y", "XY"] = "X"
    port: str = "COM6"
    baudrate: int = Field(9600, gt=0)
    stepspersec: int = Field(1000, gt=0, le=10_000)
    pitch: float = Field(2.5, gt=0)
    stepsperrev: int = Field(400, gt=0)
    home_first: bool = True
    home_wait: float = Field(20, ge=0, le=600)
    settle_time: float = Field(1, ge=0, le=600)


class Point(BaseModel):
    label: str = ""
    x: float = Field(0, ge=-TRAVEL_MM, le=TRAVEL_MM)
    y: float = Field(0, ge=-TRAVEL_MM, le=TRAVEL_MM)


class Config(BaseModel):
    mode: Literal["simulation", "hardware"] = "simulation"
    name: str = Field(min_length=1, max_length=120)
    comment: str = ""
    daqmx_device: str = Field("dev1", pattern=r"^[\w-]+$")
    daqmx_device_name: str = "NI PCI-6031E"
    sampling_rate: int = Field(gt=0)
    sampling_time: float = Field(gt=0, le=86_400)
    live_rate: int = Field(20, ge=1, le=50)
    temperature: float = Field(ge=200, le=400)           # K
    ambient_pressure: float = Field(ge=50_000, le=120_000)  # Pa
    channels: list[Channel] = Field(min_length=1, max_length=8)
    use_traverse: bool = False
    traverse: TraverseSettings = TraverseSettings()
    pause_each: bool = True
    points: list[Point] = Field([], max_length=5000)

    @property
    def samples(self):
        return int(round(self.sampling_rate * self.sampling_time))

    @model_validator(mode="after")
    def check(self):
        for attr, what in (("name", "name"), ("channel", "input")):
            values = [getattr(c, attr) for c in self.channels]
            if len(set(values)) < len(values):
                raise ValueError(f"two channels share the same {what}")
        limit = DAQ_DEVICES.get(self.daqmx_device_name)
        total = self.sampling_rate * len(self.channels)
        if limit and total > limit:
            raise ValueError(f"{self.daqmx_device_name} samples at most {limit:,} S/s over all channels; "
                             f"this setup needs {total:,}")
        if self.samples < 2:
            raise ValueError("sampling rate × sampling time must give at least 2 samples")
        if self.samples * len(self.channels) > MAX_SAMPLES:
            raise ValueError(f"more than {MAX_SAMPLES:,} samples per point; lower the rate or time")
        return self

    def check_points(self):
        """Only needed to record, not to watch the live signal."""
        if not self.points:
            raise ValueError("add at least one measurement point")
        seen = set()
        for number, p in enumerate(self.points, 1):
            if self.use_traverse:
                if self.traverse.home_first and min(p.x, p.y) < 0:
                    raise ValueError(f"point {number} is behind the home position")
                key = (p.x if "X" in self.traverse.axis else 0, p.y if "Y" in self.traverse.axis else 0)
            else:
                try:
                    key = p.label = h5_name(p.label)
                except ValueError as e:
                    raise ValueError(f"point {number}: label {e}")
            if key in seen:
                raise ValueError(f"point {number} is a duplicate")
            seen.add(key)


def preset_path(name):
    if not re.fullmatch(r"[\w(][\w ().+-]{0,79}", name):
        raise ValueError("use letters, digits, spaces and ( ) . + - in preset names")
    return PRESETS / f"{name}.json"
