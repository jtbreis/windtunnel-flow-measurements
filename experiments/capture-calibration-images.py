from traverse_controller import Traverse
import numpy as np
import time

traverse = Traverse(axis='X', stepspersec=1000, pitch=2.5, stepsperrev=400)
traverse.init_serial(port='COM4', baudrate=9600, timeout=1)

positions = np.arange(-15, 15+1, 1)
print(positions)

for pos in positions:
    traverse.move_to(pos)
    print(f'at pos: {pos}\n')
    time.sleep(5)

traverse.move_to(0)
print('Moving back to origin')
time.sleep(10)