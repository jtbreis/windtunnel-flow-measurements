from data_acquisition import Experiment
from data_acquisition  import write_position, create_file

from traverse_controller import Traverse
from traverse_controller import load_pattern

import time
import numpy as np

experiment_name = "Wind Tunnel Flow Speed Measurement"
experiment_comment = "Measurement of flow speed"

# Measurement parameters
daqmx_device_name = 'NI PCI-6031E'  # Replace with your actual device name
sampling_rate = 1000    # in Hz
sampling_time = 1      # in sec

# Ambient conditions
temperature = 20            # in K
ambient_pressure = 101325   # in Pa

daqmx_device = 'dev1'  # Replace with your actual device name

channels = {
    'pressure_1': {
        'channel': 'ai0',
        'type': 'pressure',
        'terminal_config': 'RSE',  # Replace with actual terminal configuration if needed
        'sensor': 'PX309-015G5V',
        'serialnumber': '032719I135'
    }
}

pattern = {
    'linear': {
        'start': 0,
        'end': 100,
        'step': 10
    }
}

if __name__ == "__main__":
    experiment = Experiment(name=experiment_name, daqmx_device=daqmx_device, daqmx_device_name=daqmx_device_name, temperature=temperature, ambient_pressure=ambient_pressure)
    experiment.add_comment(experiment_comment)
    experiment.set_sampling_parameters(sampling_rate=sampling_rate, sampling_time=sampling_time)

    file = create_file(experiment)

    traverse = Traverse(axis='X', stepspersec=1000, pitch=2.5, stepsperrev=400)
    traverse.init_serial(port='COM4', baudrate=9600, timeout=1)
    traverse.home_axis(wait=1)

    measurement_points = load_pattern(pattern)

    for point in measurement_points:
        traverse.move_to(x=point)
        position = traverse.get_position()
        print(f"Measuring at position: {position}")

        # Acquire data from the specified channels
        data = experiment.acquire_data(channels)
        # Write position and data to file
        write_position(file=file, position=position, channels=channels, data=data)

        print(f"Progress: {point} / {measurement_points[-1]} - {len(measurement_points)} points measured.")