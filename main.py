import nidaqmx
from nidaqmx.constants import AcquisitionType, TerminalConfiguration
import csv

output_file = "daq_output.csv"

with nidaqmx.Task() as task:
    task.ai_channels.add_ai_voltage_chan('dev1/ai0', terminal_config=TerminalConfiguration.RSE)

    task.timing.cfg_samp_clk_timing(rate=1000.0, sample_mode=AcquisitionType.FINITE, samps_per_chan=1000)

    data = task.read(number_of_samples_per_channel=1000)

with open(output_file, mode='w', newline='') as file:
    writer = csv.writer(file)
    writer.writerow(["Sample Index", "Voltage (V)"])
    for i, value in enumerate(data):
        writer.writerow([i, value])
    
print("Done!")