
import h5py
import numpy as np
from CoolProp.CoolProp import PropsSI
from sensor import Sensor
from experiment import Experiment
from h5writer import write_metadata, write_channel

experiment_name = "Flow Speed Measurement"
experiment_comment = "Initial measurement of flow speed using PX309-015G5V pressure sensors."

# Measurement parameters
daqmx_device = 'NI DAQ Device'  # Replace with your actual device name
sampling_rate = 1000    # in Hz
sampling_time = 10      # in sec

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
    },
    'pressure_2': {
        'channel': 'ai1',
        'type': 'pressure',
        'terminal_config': 'RSE',  # Replace with actual terminal configuration if needed
        'sensor': 'PX309-015G5V',
        'serialnumber': '032719I135'
    }
}

if __name__ == "__main__":
    experiment = Experiment(name=experiment_name, daqmx_device = daqmx_device, temperature=temperature, ambient_pressure=ambient_pressure)
    experiment.add_comment(experiment_comment)
    experiment.set_sampling_parameters(sampling_rate=sampling_rate, sampling_time=sampling_time)

    data = experiment.acquire_data(channels)

    filename = f'output/{experiment.name.replace(" ", "_")}_{experiment.date}.h5'

    with h5py.File(filename, 'w') as f:
        write_metadata(f, experiment)
        for channel_name, channel_info in channels.items():
            sensor = Sensor(type=channel_info['type'], name=channel_info['sensor'], serialnumber=channel_info['serialnumber'])
            write_channel(f, sensor, raw_data=data[channel_info['channel']], processed_data=processed_data[channel_info['channel']])