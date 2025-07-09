import h5py
from src.sensor import Sensor

def create_file(experiment):
    file = h5py.File(experiment.filename, 'w')
    write_metadata(file, experiment)
    return file

def write_file(experiment, channels, data):
    file = create_file(experiment, channels)
    with file:
        i = 0
        for channel_name, channel_info in channels.items():
            sensor = Sensor(type=channel_info['type'], name=channel_info['sensor'], serialnumber=channel_info['serialnumber'])
            write_channel(file, channel_name, sensor, raw_data=data[i])
            i += 1

def write_position(file, position, channels, data):
    grp = file.create_group('Position')
    grp.attrs['X'] = position.x
    grp.attrs['Y'] = position.y
    grp.attrs['Z'] = position.z

    for channel_name, channel_info in channels.items():
            sensor = Sensor(type=channel_info['type'], name=channel_info['sensor'], serialnumber=channel_info['serialnumber'])
            write_channel(file, channel_name, sensor, raw_data=data[i])
            i += 1

def write_metadata(file, experiment):
    file.attrs['Experiment Name'] = experiment.name
    file.attrs['DAQmx Device'] = experiment.daqmx_device_name
    file.attrs['Sampling Rate'] = experiment.sampling_rate
    file.attrs['Sampling Time'] = experiment.sampling_time
    file.attrs['Date'] = experiment.date
    file.attrs['Ambient Pressure'] = experiment.ambient_pressure
    file.attrs['Ambient Temperature'] = experiment.temperature
    file.attrs['Comments'] = getattr(experiment, 'comments', [])
    # Add any additional metadata as needed

def write_channel(file, channel_name, sensor, raw_data):
    grp = file.create_group(channel_name)

    grp.attrs['Measurement Type'] = sensor.type
    grp.attrs['Sensor'] = sensor.model
    grp.attrs['Manufacturer'] = sensor.manufacturer
    grp.attrs['Serial Number'] = sensor.serialnumber
    grp.attrs['Calibration Date'] = sensor.calibration_date
    grp.attrs['Measurement Range'] = f"{sensor.range_min} to {sensor.range_max} {sensor.range_unit}"
    grp.attrs['Accuracy'] = sensor.accuracy

    grp.create_dataset('raw_data', data=raw_data, compression='gzip', compression_opts=9)
    grp.create_dataset(f'{sensor.type} in {sensor.range_unit}', data=sensor.process_raw_data(raw_data), compression='gzip', compression_opts=9)