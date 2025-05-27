from PyQt6.QtWidgets import (
    QWidget, QPushButton, QSlider, QVBoxLayout,
    QHBoxLayout, QLabel, QFrame
)
from PyQt6.QtCore import Qt


class MeasurementLocationSelector(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.viewport = QFrame()
        self.viewport.setFixedSize(300, 300)
        self.viewport.setStyleSheet("background-color: blue;")
        self.button_row = []

        self.selected_index = None

        self.slider = QSlider(Qt.Orientation.Vertical)
        self.slider.setRange(0, 100)

        self.button_layout = QHBoxLayout()
        for i in range(21):
            button = QPushButton(str(i + 1))
            button.setFixedSize(30, 30)
            self.button_row.append(button)
            self.button_layout.addWidget(button)

        container = QWidget(self.viewport)
