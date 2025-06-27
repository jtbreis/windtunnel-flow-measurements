def write_metadata(file, experiment):
    file.attrs['Experiment Name'] = experiment.name
    file.attrs['DAQmx Device'] = experiment.daqmx_device
    file.attrs['Sampling Rate'] = experiment.sampling_rate
    file.attrs['Sampling Time'] = experiment.sampling_time
    file.attrs['Date'] = experiment.date
    file.attrs['Ambient Pressure'] = experiment.ambient_pressure
    file.attrs['Ambient Temperature'] = experiment.temperature
    file.attrs['Comments'] = getattr(experiment, 'comments', [])
    # Add any additional metadata as needed

def write_channel(file, sensor, raw_data, processed_data=None):
    file.attrs['Measurement Type'] = sensor.type
    file.attrs['Sensor'] = sensor.model
    file.attrs['Manufacturer'] = sensor.manufacturer
    file.attrs['Serial Number'] = sensor.serialnumber
    file.attrs['Calibration Date'] = sensor.calibration_date
    file.attrs['Measurement Range'] = f"{sensor.range_min} to {sensor.range_max} {sensor.range_unit}"
    file.attrs['Accuracy'] = sensor.accuracy

    file.create_dataset('raw_data', data=raw_data, compression='gzip', compression_opts=9)
    file.create_dataset(f'{sensor.type} in {sensor.range_unit}', data=sensor.process_raw_data(raw_data), compression='gzip', compression_opts=9)