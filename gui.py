import sys
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QSlider, QPushButton, QLabel, QFrame
)
from PyQt6.QtCore import Qt, QSize


class DotButton(QPushButton):
    def __init__(self, index, callback):
        super().__init__()
        self.setFixedSize(QSize(10, 10))
        self.setStyleSheet("border-radius: 15px; background-color: lightgray;")
        self.setCheckable(True)
        self.index = index
        self.clicked.connect(lambda: callback(self))

    def select(self):
        self.setStyleSheet("border-radius: 15px; background-color: red;")

    def deselect(self):
        self.setStyleSheet("border-radius: 15px; background-color: lightgray;")

class TunnelCrossSection(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(400, 400)  # Fixed size for the cross-section
        self.setStyleSheet("background-color: lightblue; border: 1px solid black;")
        self.setLayout(QHBoxLayout())
        self.layout().setContentsMargins(0, 0, 0, 0)
        self.layout().setSpacing(0)
        self.label = QLabel('Cross Section View')
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout = QVBoxLayout()
        layout.addWidget(self.label)
        self.setLayout(layout)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Flow Speed Measurement")

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout()
        central_widget.setLayout(main_layout)

        windtunnel_cross_section = TunnelCrossSection()
        main_layout.addWidget(windtunnel_cross_section)

        top_layout = QHBoxLayout()
        top_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        # main_layout.addLayout(top_layout)

        # Fixed-size viewport frame with clipping (acts like a mask)
        self.viewport = QFrame()
        self.viewport.setFixedSize(400, 400)  # <-- updated size here
        self.viewport.setFrameShape(QFrame.Shape.Box)
        self.viewport.setLineWidth(2)
        self.viewport.setStyleSheet("background-color: black;")
        self.viewport.setLayout(QHBoxLayout())
        self.viewport.layout().setContentsMargins(0, 0, 0, 0)
        self.viewport.layout().setSpacing(0)
        #top_layout.addWidget(self.viewport)

        # Container for buttons inside viewport (will be moved up/down)
        self.buttons_container = QWidget()
        self.buttons_layout = QHBoxLayout()
        self.buttons_layout.setSpacing(10)
        self.buttons_layout.setContentsMargins(0, 0, 0, 0)
        self.buttons_container.setLayout(self.buttons_layout)
        #self.viewport.layout().addWidget(self.buttons_container)

        # Slider and label on the right
        slider_layout = QVBoxLayout()
        main_layout.addLayout(slider_layout)

        self.slider_label = QLabel("Vertical Offset: 0")
        self.slider_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        slider_layout.addWidget(self.slider_label)

        self.slider = QSlider(Qt.Orientation.Vertical)
        self.slider.setMinimum(0)
        self.slider.setMaximum(400)  # Max vertical offset (adjust if needed)
        self.slider.setValue(0)
        self.slider.setTickPosition(QSlider.TickPosition.TicksBothSides)
        self.slider.setTickInterval(5)
        slider_layout.addWidget(self.slider)

        # Create buttons horizontally
        self.buttons = []
        for i in range(21):
            btn = DotButton(i, self.handle_dot_clicked)
            self.buttons.append(btn)
            self.buttons_layout.addWidget(btn)

        self.selected_button = None

        self.slider.valueChanged.connect(self.slider_moved)
        self.vertical_offset = -200

    def handle_dot_clicked(self, clicked_btn):
        if self.selected_button:
            self.selected_button.deselect()

        clicked_btn.select()
        self.selected_button = clicked_btn
        print(f"Selected button: {clicked_btn.index} at vertical offset {self.vertical_offset}")

    def slider_moved(self, value):
        self.vertical_offset = value
        self.slider_label.setText(f"Vertical Offset: {value}")

        # Move buttons_container vertically inside viewport, negative to move up
        self.buttons_container.move(
            self.buttons_container.x(),
            -value
        )


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.resize(1500, 900)  # Slightly larger than viewport + slider
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
