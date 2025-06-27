class Sensor():
    def __init__(self, type, name, serialnumber):
        filename = f"sensors/{type}/{name}.json"
        calibration_file = f"sensors/{type}/calibartions/{serialnumber}.json"
        
        with open(filename, 'r') as f:
            sensor_data = f.read()

        with open(calibration_file, 'r') as f:
            calibration = f.read()

        # sensor data
        self.U_min = sensor_data['output_signal'].U_min
        self.U_max = sensor_data['output_signal'].U_max
        self.range_min = sensor_data['measurement_range'].min
        self.range_max = sensor_data['measurement_range'].max
        self.range_unit = sensor_data['measurement_range'].unit
        self.accuracy = sensor_data['accuracy']