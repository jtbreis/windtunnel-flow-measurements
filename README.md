# Getting Started

## Install Conda environment
conda env create -f environment.yml

## Activate Conda environment
conda activate data-acquisition

## How to use?
Copy main file into experiments folder and modify file

# Web interface

Set up and run measurements from a browser: sensors, sampling, traverse, measurement points, a live
signal view and HDF5 downloads. Needs [Docker](https://www.docker.com/products/docker-desktop/).

```bash
git clone --recurse-submodules git@github.com:jtbreis/windtunnel-flow-measurements.git
cd windtunnel-flow-measurements
docker compose up -d --build
```

Open http://localhost:8080. It starts in **Simulation**, which needs no hardware.
If you already cloned without submodules, run `git submodule update --init` first.

## Using the lab hardware

Docker containers cannot use the NI-DAQmx driver or COM ports of a Windows PC, so a small bridge runs
next to Docker on the lab computer, in the conda environment from above:

```bash
conda activate experiments
python webui/bridge.py
```

Leave it running and switch the page to **Lab hardware**. The top of the page shows the devices and ports it found.

If port 18765 is taken, use `python webui/bridge.py --port 18766` and start the container with
`BRIDGE_URL=http://host.docker.internal:18766`. On a Linux host, add `--host` with the address of the Docker
network (usually `172.17.0.1`).

**Stop** ends a recording at once, but a traverse move that has started runs to its end. Keep the
controller's own emergency stop within reach.

## Files

- Recordings go to `output/`, in the same HDF5 layout as the scripts. Each also stores the full setup.
  Files from the simulator start with `SIMULATED_` and have the attribute `Simulated = True`.
- Add a sensor by putting its JSON file in `sensors/<type>/`, then reload the page.
- Saved setups are JSON files in `webui/presets/`.

## Tests

```bash
docker compose run --rm webui python -m unittest webui.tests.test_recording
```
