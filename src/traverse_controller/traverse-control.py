from src.traverse import Traverse

if __name__ == "__main__":
    traverse = Traverse(axis=['XY'], stepspersec=1000, pitch=2.5, stepsperrev=400)
    traverse.init_serial(port='COM4', baudrate=9600, timeout=1)
    traverse.home_axis()
    traverse.move_to(x=100, y=100)
    print(traverse.get_position())