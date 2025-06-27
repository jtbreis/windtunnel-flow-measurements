import nidaqmx
from nidaqmx.constants import AcquisitionType, TerminalConfiguration

from datetime import datetime

class Experiment():
    def __init__(self, name, daqmx_device, temperature=20, ambient_pressure=101325):
        self.name = name
        self.date = datetime.now().isoformat()
        self.temperature = temperature
        self.ambient_pressure = ambient_pressure
        self.daqmx_device = daqmx_device

    def set_sampling_parameters(self, sampling_rate=1000, sampling_time=10):
        self.sampling_rate = sampling_rate
        self.sampling_time = sampling_time

    def add_comment(self, comment):
        if not hasattr(self, 'comments'):
            self.comments = []
        self.comments.append(comment)

    def acquire_data(self, channels):
        # Placeholder for data acquisition logic
        # This method should interface with the DAQ device to acquire data from the specified channels
        with nidaqmx.Task() as task:
            for channel in channels:
                task.ai_channels.add_ai_voltage_chan(f"{self.daqmx_device}/{channel['channel']}", name_to_assign_to_channel=channel.get('name', ''),
                                                      terminal_config=TerminalConfiguration.RSE)

            samples = self.sampling_rate * self.sampling_time
            task.timing.cfg_samp_clk_timing(rate=self.sampling_rate, sample_mode=AcquisitionType.FINITE,
                                             samps_per_chan=samples)

            data = task.read(number_of_samples_per_channel=samples)

        return data