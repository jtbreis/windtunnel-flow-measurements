from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QFrame, QSpacerItem, QSizePolicy, QSlider
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap

class MeasurementLocationWidget(QWidget):
    def __init__(self):
        super().__init__()

        # Title
        title = QLabel("Measurement Location")
        title.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        title.setStyleSheet("font-weight: bold; font-size: 16px;")

        # Cross-section frame
        cross_section_frame = QFrame()
        cross_section_frame.setFrameShape(QFrame.Shape.Box)
        cross_section_frame.setStyleSheet("background-color: lightblue; border: 1px solid black;")
        cross_section_frame.setFixedSize(300, 300)  # Fixed size for the cross-section

        # Input fields for X and Y coordinates
        input_layout = QHBoxLayout()
        input_layout.addWidget(QLabel("X:"))
        self.x_input = QLineEdit()
        self.x_input.setPlaceholderText("0.0")
        input_layout.addWidget(self.x_input)
        input_layout.addWidget(QLabel("mm"))
        input_layout.addWidget(QLabel("Y:"))
        self.y_input = QLineEdit()
        self.y_input.setPlaceholderText("0.0")
        input_layout.addWidget(self.y_input)
        input_layout.addWidget(QLabel("mm"))

        # Longitudanal Position
        # Image for cross-section (example image path)
        image_label = QLabel()
        pixmap = QPixmap("assets/windtunnel.png")
        pixmap = pixmap.scaled(500, 700, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        image_label.setPixmap(pixmap)
        image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        image_label.setScaledContents(True)

        layout = QVBoxLayout()
        layout.addWidget(title)
        layout.addWidget(image_label)
        layout.addWidget(cross_section_frame)
        layout.addLayout(input_layout)
        layout.addStretch()

        self.setLayout(layout)