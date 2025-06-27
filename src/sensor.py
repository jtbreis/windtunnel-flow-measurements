import json

class Sensor():
    def __init__(self, type, name, serialnumber):
        filename = f"sensors/{type}/{name}.json"
        calibration_file = f"sensors/{type}/calibrations/{serialnumber}.json"
        
        with open(filename, 'r') as f:
            sensor_data = json.load(f)

        with open(calibration_file, 'r') as f:
            calibration = json.load(f)

        # sensor metadata
        self.model = sensor_data['model']
        self.manufacturer = sensor_data['manufacturer']
        self.type = sensor_data['type']
        self.calibration_date = calibration['calibration_date']
        self.serialnumber = serialnumber

        # sensor data
        self.U_min = sensor_data['output_signal']['U_min']
        self.U_max = sensor_data['output_signal']['U_max']
        self.range_min = sensor_data['measurement_range']['min']
        self.range_max = sensor_data['measurement_range']['max']
        self.range_unit = sensor_data['measurement_range']['unit']
        self.accuracy = sensor_data['accuracy']

    def process_raw_data(self, raw_data):
        data = (raw_data - self.U_min) / self.U_max * (self.range_max - self.range_min) + self.range_min
        return data