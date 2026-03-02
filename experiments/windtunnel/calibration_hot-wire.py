from data_acquisition import Experiment
from data_acquisition.h5writer import write_run, create_file

import time
import numpy as np

import CoolProp.CoolProp as CP

experiment_name = "New Diffuser Hot-Wire Calibration with Pitot"
experiment_comment = "3 Hot-Wire Calibration with Pitot"

# Measurement parameters
daqmx_device_name = 'NI PCI-6031E'  # Replace with your actual device name
sampling_rate = 1000    # in Hz
sampling_time = 10      # in sec

# Ambient conditions
temperature = 291            # in K
ambient_pressure = 101493   # in Pa

daqmx_device = 'dev1'  # Replace with your actual device name

channels = {
    'pressure_1': {
        'channel': 'ai0',
        'type': 'pressure',
        'terminal_config': 'RSE',  # Replace with actual terminal configuration if needed
        'sensor': 'PX653-0p1D5V',
        'serialnumber': 'X12420046'
    },
    'hot-wire': {
        'channel': 'ai1',
        'type': 'hotwire',
        'terminal_config': 'RSE',
        'sensor': 'AN1005',
        'serialnumber': 'XXXXXXXXX',
        'Overheat Ratio': '1.6',
        'Measurement Resistance': '6.5'
        }
    }

measurement_points = [
    'fans=6V',
    'fans=7V',
    'fans=8V',
    'fans=9V',
    'fans=10V',
    'fans=11V',
    # 'fans=12V',
    # 'fans=13V',
    # 'fans=14V',
    # 'fans=15V',
    # 'fans=16V',
    # 'fans=17V',
    # 'fans=18V',
    # 'fans=19V',
    # 'fans=20V',
    # 'fans=21V',
    # 'fans=22V',
    # 'fans=23V',
    # 'fans=24V',
    # 'fans=25V',
    # 'fans=26V',
    # 'fans=27V',
    # 'fans=28V',
]

def velocity(pressure):
    rho = CP.PropsSI('D', 'T', temperature, 'P', ambient_pressure, 'Air')
    U = np.sign(pressure) * np.sqrt(2*np.abs(pressure) / rho)
    return U

if __name__ == "__main__":
    experiment = Experiment(name=experiment_name, daqmx_device=daqmx_device, daqmx_device_name=daqmx_device_name, temperature=temperature, ambient_pressure=ambient_pressure)
    experiment.add_comment(experiment_comment)
    experiment.set_sampling_parameters(sampling_rate=sampling_rate, sampling_time=sampling_time)

    file = create_file(experiment)

    for idx, measurement_point in enumerate(measurement_points):
        print(f"Set windtunnel to operating conditions: {measurement_point}")
        input("Press Enter to continue...")
        print(f"Acquiring data... for {sampling_time} seconds")
        # Acquire data from the specified channels
        data = experiment.acquire_data(channels)
        time.sleep(sampling_time)
        # Write position and data to file
        write_run(file=file, runname=measurement_point, channels=channels, data=data, derived_quantity=['Velocity in ms-1', None], process_data_func=velocity)

        print(f"Progress: {idx+1} / {len(measurement_points)} - {len(measurement_points)} points collected.")