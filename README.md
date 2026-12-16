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

Open http://localhost:18080. It starts in **Simulation**, which needs no hardware.
If you already cloned without submodules, run `git submodule update --init` first.
If port 18080 is taken, put `PORT=<another port>` in a `.env` file next to `compose.yaml` and run the command again.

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

## What to record

Choose what changes between recordings: the **fan speed** (stored as `fans=6V`), the **traverse position**, the
**probe position by hand** (stored as you write it, for example `X=280cm`), or **something else**, described in words.

## Hot-wire calibration

1. On **Record calibration**, choose the fan voltages and follow the prompts, with the hot wire next to a pitot tube.
   Start with the fans off, which sets the pressure zero.
2. On **Fit calibration**, pick the recording, check the points and save the curve. Use a polynomial for the
   amplified signal. King's law is only for the unamplified bridge voltage. Each signal needs its own calibration.
3. Choose the calibration for the hot wire on **Measure** to see the velocity live and store it in the file, or on
   **Hot-wire velocity** to process a recording you already have, including those made with the scripts.

Voltages outside the calibrated range give no velocity (NaN in the file). There is no temperature correction.

## Voltage limits

Each sensor has its own **voltage range**, picked from the ranges of the DAQ card. Choose **Custom limits** to type
a lower and upper limit between -10 and 10 V; the card then uses its narrowest range that covers them. A narrower
range resolves small signals better, but a signal beyond the range is cut off. The default is -5 to 5 V, as in the scripts. Results are marked when a
signal reached a limit, and the limits are stored with each channel in the file.
Restart `webui/bridge.py` after updating to a version with this setting.

## Files

- Recordings go to `output/`, in the same HDF5 layout as the scripts. Each also stores the full setup.
  Files from the simulator start with `SIMULATED_` and have the attribute `Simulated = True`.
- Add a sensor by putting its JSON file in `sensors/<type>/`, then reload the page.
- Saved setups are JSON files in `webui/presets/`, hot-wire calibrations in `webui/calibrations/`.

## Tests

```bash
docker compose run --rm webui python -m unittest webui.tests.test_recording webui.tests.test_hotwire
```
