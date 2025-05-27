import sys
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QFrame, QSpacerItem, QSizePolicy, QSlider
)
from PyQt6.QtCore import Qt
from guiblocks.MeasurementLocation import MeasurementLocationWidget

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Custom GUI Layout")

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # Master layout
        main_layout = QHBoxLayout()
        central_widget.setLayout(main_layout)

        # ==== LEFT COLUMN ====
        left_layout = QVBoxLayout()
        main_layout.addLayout(left_layout)

        # --- Set Measurement Location --- # (top-left box) 
        measurement_location_widget = MeasurementLocationWidget()
        measurement_location_widget.setFixedSize(600, 400)  # Fixed size for the widget
        left_layout.addWidget(measurement_location_widget)
        
        # Bottom-left input section
        inputs_layout = QVBoxLayout()
        inputs_layout.setSpacing(10)

        input1 = QLineEdit()
        input1.setPlaceholderText("Enter value 1")
        input2 = QLineEdit()
        input2.setPlaceholderText("Enter value 2")

        inputs_layout.addWidget(QLabel("Inputs:"))
        inputs_layout.addWidget(input1)
        inputs_layout.addWidget(input2)

        left_layout.addLayout(inputs_layout)
        left_layout.addStretch()

        # ==== RIGHT COLUMN ====
        right_layout = QVBoxLayout()
        main_layout.addLayout(right_layout, stretch=1)

        # Plot 1 placeholder
        plot1 = QFrame()
        plot1.setFrameShape(QFrame.Shape.Box)
        plot1.setFixedHeight(250)
        right_layout.addWidget(plot1)

        # Plot 2 placeholder
        plot2 = QFrame()
        plot2.setFrameShape(QFrame.Shape.Box)
        plot2.setFixedHeight(250)
        right_layout.addWidget(plot2)

        right_layout.addStretch()

        # Bottom-right buttons
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        self.start_button = QPushButton("Start")
        self.stop_button = QPushButton("Stop")
        button_layout.addWidget(self.start_button)
        button_layout.addWidget(self.stop_button)
        right_layout.addLayout(button_layout)

        self.resize(900, 600)


def main():
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
