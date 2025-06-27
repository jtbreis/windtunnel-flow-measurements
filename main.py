from src.experiment import Experiment
from src.h5writer import write_file

experiment_name = "Flow Speed Measurement"
experiment_comment = "Initial measurement of flow speed using PX309-015G5V pressure sensors."

# Measurement parameters
daqmx_device_name = 'NI USB-6001'  # Replace with your actual device name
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
    experiment = Experiment(name=experiment_name, daqmx_device = daqmx_device, daqmx_device_name = daqmx_device_name, temperature=temperature, ambient_pressure=ambient_pressure)
    experiment.add_comment(experiment_comment)
    experiment.set_sampling_parameters(sampling_rate=sampling_rate, sampling_time=sampling_time)

    data = experiment.acquire_data(channels)

    # experiment.change_filename('test') optional

    write_file(experiment=experiment, channels=channels, data=data)