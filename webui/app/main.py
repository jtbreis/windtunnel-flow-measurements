import json
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import hotwire
from .config import (DAQ_DEVICES, DAQ_RANGES, OUTPUT, PRESETS, TRAVEL_MM, Config, calibration_path, list_sensors,
                     preset_path)
from .devices import DEVICES, DeviceError
from .runner import Busy, Runner

app = FastAPI(title="Wind tunnel measurements")
runner = Runner()


@app.middleware("http")
async def json_only(request: Request, call_next):
    """Other websites cannot send this content type here, so they cannot start the hardware."""
    if request.method not in ("GET", "HEAD") and \
            request.headers.get("content-type", "").split(";")[0] != "application/json":
        return JSONResponse({"detail": "Send application/json"}, 415)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.exception_handler(ValueError)
async def bad_value(_, e):
    return JSONResponse({"detail": str(e)}, 422)


@app.exception_handler(Busy)
async def busy(_, e):
    return JSONResponse({"detail": str(e)}, 409)


@app.get("/api/options")
def options():
    return {"sensors": list_sensors(), "daq_devices": DAQ_DEVICES, "daq_ranges": DAQ_RANGES, "travel_mm": TRAVEL_MM}


@app.get("/api/hardware")
def hardware():
    try:
        return {"connected": True, **DEVICES["hardware"].health()}
    except DeviceError as e:
        return {"connected": False, "error": str(e), "devices": [], "ports": []}


@app.get("/api/status")
def status():
    return {**runner.status, "active": runner.active}


@app.get("/api/live")
def live(session: int = 0, since: int = 0):
    return runner.live.since(session, since)


@app.post("/api/record")
def record(config: Config):
    runner.record(config)
    return status()


@app.post("/api/monitor")
def monitor(config: Config):
    runner.monitor(config)
    return status()


@app.post("/api/continue")
def proceed():
    runner.proceed()
    return status()


@app.post("/api/stop")
def stop():
    runner.stop()
    return status()


class TraverseCommand(BaseModel):
    config: Config
    action: Literal["home", "move", "zero"]
    x: float = Field(0, ge=-TRAVEL_MM, le=TRAVEL_MM)
    y: float = Field(0, ge=-TRAVEL_MM, le=TRAVEL_MM)


@app.post("/api/traverse")
def traverse(command: TraverseCommand):
    runner.traverse(command.config, command.action, command.x, command.y)
    return status()


@app.get("/api/presets")
def presets():
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(PRESETS.glob("*.json"))}


@app.put("/api/presets/{name}")
def save_preset(name: str, config: Config):
    PRESETS.mkdir(parents=True, exist_ok=True)
    preset_path(name).write_text(config.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return {"saved": name}


@app.delete("/api/presets/{name}")
def delete_preset(name: str):
    preset_path(name).unlink(missing_ok=True)
    return {"deleted": name}


@app.get("/api/recordings")
def recordings():
    return hotwire.list_recordings(skip=runner.status.get("file") if runner.active else None)


@app.post("/api/calibration-fit")
def calibration_fit(request: hotwire.FitRequest):
    return hotwire.fit(request)


@app.get("/api/calibrations")
def calibrations():
    return hotwire.list_calibrations()


@app.put("/api/calibrations/{name}")
def save_calibration(name: str, request: hotwire.FitRequest):
    return hotwire.save_calibration(name, request)


@app.delete("/api/calibrations/{name}")
def delete_calibration(name: str):
    calibration_path(name).unlink(missing_ok=True)
    return {"deleted": name}


@app.get("/api/process")
def process(file: str, point: str, hotwire_channel: str, calibration: str):
    return hotwire.process(file, point, hotwire_channel, calibration)


@app.get("/api/files")
def files():
    writing = runner.status.get("file") if runner.active else None
    found = [{"name": p.name, "size": p.stat().st_size, "modified": p.stat().st_mtime}
             for p in OUTPUT.glob("*.h5") if p.name != writing]
    return sorted(found, key=lambda f: -f["modified"])


@app.get("/api/files/{name}")
def download(name: str):
    if name not in {f["name"] for f in files()}:
        raise HTTPException(404, "No such file")
    return FileResponse(OUTPUT / name, filename=name, media_type="application/x-hdf5")


app.mount("/", StaticFiles(directory=Path(__file__).parent.parent / "static", html=True))
