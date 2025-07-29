from data_acquisition import Experiment
from data_acquisition  import write_position, create_file

from traverse_controller import Traverse
from traverse_controller import load_pattern

import time
import numpy as np

import CoolProp.CoolProp as CP

experiment_name = "Wind Tunnel Flow Speed Measurement"
experiment_comment = "Reference with injectors - 2 - U = 30.2V, I = 14.4A, Q=800LPM, p=44psi, compressor=normal, X0=53.34mm, X=Y, injector=rows 6 half, 7-9 blocked"

# Measurement parameters
daqmx_device_name = 'NI PCI-6031E'  # Replace with your actual device name
sampling_rate = 400    # in Hz
sampling_time = 20      # in sec

# Ambient conditions
temperature = 295            # in K
ambient_pressure = 101710   # in Pa

daqmx_device = 'dev1'  # Replace with your actual device name

channels = {
    'pressure_1': {
        'channel': 'ai0',
        'type': 'pressure',
        'terminal_config': 'RSE',  # Replace with actual terminal configuration if needed
        'sensor': 'PX653-0p1D5V',
        'serialnumber': 'X12420046'
    }
}

pattern = {
    'linear': {
        'start': 400,
        'end': 500,
        'step': 20
    }
}

def velocity(pressure):
    rho = CP.PropsSI('D', 'T', temperature, 'P', ambient_pressure, 'Air')
    U = np.sign(pressure) * np.sqrt(2*np.abs(pressure) / rho)
    return U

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
        time.sleep(sampling_time)
        # Write position and data to file
        write_position(file=file, position=position, channels=channels, data=data, derived_quantity='Velocity in ms-1', process_data_func=velocity)

        print(f"Progress: {point} / {measurement_points[-1]} - {len(measurement_points)} points measured.")