import serial
import time

class Traverse:
    def __init__(self, axis, stepspersec, pitch, stepsperrev):
        self.axis = self.parse_axis(axis)
        self.stepspersec = stepspersec
        self.pitch = pitch
        self.stepsperrev = stepsperrev
        self.x = 0
        self.y = 0
        self.z = 0
        self.offsetX = 0
        self.offsetY = 0
        self.offsetZ = 0
        self.set_limit()

    def parse_axis(self, axis = ['X']):
        axis_map = {'X': 1, 'Y': 2, 'XY': 3, 'Z': 4, 'XZ': 5, 'YZ': 6, 'XYZ': 7}
        return [axis_map.get(a, 0) for a in axis][0]
    
    def calculate_steps(self, distance):
        """
        Calculate the number of steps required to move a given distance.
        The pitch is assumed to be in mm and stepspersec is the number of steps per second.
        """
        return int(distance / self.pitch * self.stepsperrev)
    
    def send_commands(self, commands):
        with self.serial as ser:
            for cmd in commands:
                print(f"Sending: {cmd.strip()}")
                ser.write(cmd.encode('ascii'))
                time.sleep(0.2)
                response = ser.read_all().decode('ascii', errors='ignore')
                if response:
                    print(f"Response: {response.strip()}")

    def home_axis(self, axis=None):
        """
        Home the specified axis. If no axis is specified, home the default axis.
        The axis can be specified as a single character ('X', 'Y', 'Z')
        """
        if axis is None:
            axis = self.axis
        else:
            axis = self.parse_axis(axis)

        home_command = [
            f"@0{axis}\r",
            f"@0d{self.stepspersec}\r",
            "@0i\r",
            f"7{axis}\r",
            "9\r",
            "@0S\r",
        ]
        self.send_commands(home_command)
        time.sleep(20)

    def set_limit(self, maxX=860, maxY=860, maxZ=860):
        self.maxX = maxX
        self.maxY = maxY
        self.maxZ = maxZ

    def set_offset(self, offsetX=0, offsetY=0, offsetZ=0):
        self.offsetX = offsetX
        self.offsetY = offsetY
        self.offsetZ = offsetZ
        self.x = offsetX
        self.y = offsetY
        self.z = offsetZ

    def get_position(self):
        return {
            'X': self.x,
            'Y': self.y,
            'Z': self.z
        }

    def init_serial(self, port='COM4', baudrate=9600, timeout=1):
        self.serial = serial.Serial(port, baudrate, timeout=timeout)

    def move_to(self, x=None, y=None, z=None):
        distance = []
        steps = []
        if x is not None and (self.x + x) <= self.maxX:
            distance.append(x - self.x)
            self.x = x
        if y is not None and (self.y + y) <= self.maxY:
            distance.append(y - self.y)
            self.y = y
        if z is not None and (self.z + z) <= self.maxZ:
            distance.append(z - self.z)
            self.z = z

        for d in distance:
            steps.append(self.calculate_steps(d))

        pos = ""

        if self.axis in [1, 2, 3]:
            # Single axis movement
            pos = f"0 {steps[0]},{self.stepspersec}"

        if self.axis in [3, 5, 6]:
            # Double axis movement
            pos = f"0 {steps[0]},{self.stepspersec},{steps[1]},{self.stepspersec}"

        if self.axis in [7]:
            # Triple axis movement
            pos = f"0 {steps[0]},{self.stepspersec},{steps[1]},{self.stepspersec},{steps[2]},{self.stepspersec}"

        move_command = [
            f"@0{self.axis}\r",
            "@0i\r",
            f"{pos}\r",
            "9\r",
            "@0S\r"
        ]
        self.send_commands(move_command)

        maxsteps = max(steps)
        time.sleep(maxsteps/self.stepspersec + 1)