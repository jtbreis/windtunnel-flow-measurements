from traverse_controller import Traverse
import numpy as np
import time
import pyautogui

traverse = Traverse(axis='X', stepspersec=400, pitch=2.5, stepsperrev=400)
traverse.init_serial(port='COM7', baudrate=9600, timeout=1)
positions = np.arange(-15 ,15+1, 1)
print(positions)

print("Select PCC Window and capture first reference image.")
time.sleep(10)
# pyautogui.hotkey('ctrl','n')
# print('First Image')
# time.sleep(1)

for pos in positions:
    traverse.move_to(pos)
    print(f'at pos: {pos}\n')
    time.sleep(1)
    pyautogui.hotkey('ctrl','n')
    time.sleep(1)

traverse.move_to(0)
print('Moving back to origin')
time.sleep(10)