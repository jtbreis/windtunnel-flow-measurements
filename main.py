import nidaqmx
from nidaqmx.constants import AcquisitionType, TerminalConfiguration
import h5py
import numpy as np
from datetime import datetime
from CoolProp.CoolProp import PropsSI

sensor_type = "Pitot-Tube-Grid"
sampling_rate = 1000    # in Hz
sampling_time = 10      # in sec
date = datetime.now().isoformat()


temperature = 20            # in K
ambient_pressure = 101325   # in Pa

measurement_location = {
    'X': 10,
    'Y': 10,
    'Z': 10
}
fan_settings = {
    'U': 10,
    'I': 10
}
flow_rate = 1 # in L/min

class Sensor():
    name = 'Omega'
    min_U = 1
    max_U = 5
    p_range = 15
    # TODO: include error propagation

def calc_flowspeed(data, sensor):
    rho_air = PropsSI('D', 'T', temperature, 'P', ambient_pressure, 'Air') # density of air
    dynamics_pressure = (data - sensor.min) / sensor.max * sensor.p_range
    u = np.sqrt(2 * dynamics_pressure / rho_air)
    return u

with nidaqmx.Task() as task:
    task.ai_channels.add_ai_voltage_chan('dev1/ai0', terminal_config=TerminalConfiguration.RSE)

    samples = sampling_rate*sampling_time
    task.timing.cfg_samp_clk_timing(rate=sampling_rate, sample_mode=AcquisitionType.FINITE, samps_per_chan=samples)

    data = task.read(number_of_samples_per_channel=samples)

filename = f'{sensor_type}_Loc-{measurement_location['X']}X-{measurement_location['Y']}Y-{measurement_location['Z']}Z_{fan_settings['U']}V-{fan_settings['I']}A_{flow_rate}LpMin.h5'

with h5py.File(filename, 'w') as f:
    sensor = Sensor()
    dset = f.create_dataset('raw-data', data=data)
    dset = f.create_dataset('flow-speed', data=calc_flowspeed(data, sensor))

    dset.attrs['Measurement Type'] = sensor_type
    dset.attrs['Sensor'] = sensor.name
    dset.attrs['Date'] = date
    dset.attrs['Fan Settings'] = fan_settings
    dset.attrs['Flow Rate'] = flow_rate
    dset.attrs['Measurement Location'] = measurement_location
    dset.attrs['Temperature'] = temperature
    
print("Done!")