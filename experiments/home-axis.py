from traverse_controller import Traverse
import numpy as np
import time

traverse = Traverse(axis='X', stepspersec=1000, pitch=2.5, stepsperrev=400)
traverse.init_serial(port='COM4', baudrate=9600, timeout=1)
traverse.home_axis(wait=1)
traverse.move_to(10)