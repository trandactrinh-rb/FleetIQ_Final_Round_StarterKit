import sys
import threading
import time
import serial
from PyQt5.QtWidgets import QApplication, QWidget, QLabel, QVBoxLayout, QTextEdit, QLineEdit
from PyQt5.QtCore import Qt, QTimer, pyqtSlot, pyqtSignal, QEvent

# Serial port configuration
SERIAL_PORT = 'COM7'
# Change as needed
BAUDRATE = 115200

# Control parameters
SPEED_MMps_STEP = 20       # How much to increase/decrease per update
ANGLE_STEP = 9       # How much to increase/decrease per update
SPEED_MMps_MAX = 15
ANGLE_MAX = 45
UPDATE_INTERVAL = 100  # ms

class RCCarController(QWidget):
    message_received = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("RC Car Controller")
        self.setGeometry(100, 100, 600, 600)

        self.speed_mmps = 0
        self.dir = 1
        self.angle = 0

        self.target_speed_mmps = 0
        self.target_dir = 1
        self.target_angle = 0

        self.key_state = {'Up': False, 'Down': False, 'Left': False, 'Right': False}

        self.ser = None  # Ensure self.ser exists before any method uses it
        self.running = True  # Flag to control the serial sender thread

        self.label = QLabel(self.status_text(), self)
        self.label.setStyleSheet("font-family: Consolas;")

        self.conn_label = QLabel(self.connection_text(), self)
        self.conn_label.setStyleSheet("font-family: Consolas;")

        self.message_box = QTextEdit(self)
        self.message_box.setStyleSheet("font-family: Consolas;")
        self.message_box.setReadOnly(True)
        self.message_box.setFocusPolicy(Qt.NoFocus)

        self.send_box = QLineEdit(self)
        self.send_box.setStyleSheet("font-family: Consolas;")
        self.send_box.returnPressed.connect(self.send_message)
        self.send_box.installEventFilter(self)

        layout = QVBoxLayout()
        layout.addWidget(self.label)
        layout.addWidget(self.conn_label)
        layout.addWidget(self.message_box)
        layout.addWidget(self.send_box)
        self.setLayout(layout)

        self.timer = QTimer()
        self.timer.timeout.connect(self.update_control)
        self.timer.start(UPDATE_INTERVAL)

        self.conn_timer = QTimer()
        self.conn_timer.timeout.connect(self.check_connection)
        self.conn_timer.start(1000)

        self.connect_serial()

        self.serial_thread = threading.Thread(target=self.serial_sender, daemon=True)
        self.serial_thread.start()

        self.serial_reader_thread = threading.Thread(target=self.serial_reader, daemon=True)
        self.serial_reader_thread.start()

        self.message_received.connect(self.append_message)

        self.external_control = False  # Flag for external control
        self.pending_dir_change = False  # Track if direction change is pending
        self.next_dir = self.target_dir  # Store the next direction

    @pyqtSlot(str)
    def append_message(self, message):
        self.message_box.append(message)

    def send_message(self):
        message = self.send_box.text()
        if message and self.ser and self.ser.is_open:
            try:
                self.ser.write((message + '\n').encode())
                self.send_box.clear()
            except Exception as e:
                self.message_received.emit(f"Failed to send message: {e}")

    def status_text(self):
        return f"Speed (mm/s): {self.speed_mmps} | Dir: {self.dir} | Angle: {self.angle}"

    def connection_text(self):
        if self.ser and self.ser.is_open:
            return f"Serial Connected: {SERIAL_PORT}"
        else:
            return f"Serial Disconnected: {SERIAL_PORT}"

    def eventFilter(self, obj, event):
        if obj is self.send_box and event.type() in [QEvent.KeyPress, QEvent.KeyRelease]:
            if event.key() in [Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right]:
                if event.type() == QEvent.KeyPress:
                    self.keyPressEvent(event)
                else:  # KeyRelease
                    self.keyReleaseEvent(event)
                return True  # Event handled
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        if event.isAutoRepeat():
            return
        if event.key() == Qt.Key_Up:
            self.key_state['Up'] = True
        elif event.key() == Qt.Key_Down:
            self.key_state['Down'] = True
        elif event.key() == Qt.Key_Left:
            self.key_state['Left'] = True
        elif event.key() == Qt.Key_Right:
            self.key_state['Right'] = True

    def keyReleaseEvent(self, event):
        if event.isAutoRepeat():
            return
        if event.key() == Qt.Key_Up:
            self.key_state['Up'] = False
        elif event.key() == Qt.Key_Down:
            self.key_state['Down'] = False
        elif event.key() == Qt.Key_Left:
            self.key_state['Left'] = False
        elif event.key() == Qt.Key_Right:
            self.key_state['Right'] = False

    def update_control(self):
        if self.external_control:
            # Use externally set targets, ignore key_state
            pass  # targets already set by set_targets
        else:
            # Acceleration
            if self.key_state['Up']:
                self.next_dir = 1
                self.target_speed_mmps = SPEED_MMps_MAX
            elif self.key_state['Down']:
                self.next_dir = 0
                self.target_speed_mmps = SPEED_MMps_MAX
            else:
                self.target_speed_mmps = 0

            # Turning
            if self.key_state['Left']:
                self.target_angle = -ANGLE_MAX
            elif self.key_state['Right']:
                self.target_angle = ANGLE_MAX
            else:
                self.target_angle = 0

        # Handle direction change with duty ramp-down
        if self.dir != self.next_dir:
            if self.speed_mmps > 0:
                self.target_speed_mmps = 0
                self.pending_dir_change = True
            elif self.speed_mmps == 0 and self.pending_dir_change:
                self.dir = self.next_dir
                self.target_dir = self.next_dir
                self.pending_dir_change = False
                # If external control, set duty after direction change
                if self.external_control and hasattr(self, '_pending_external_speed_mmps') and self._pending_external_speed_mmps is not None:
                    self.target_speed_mmps = self._pending_external_speed_mmps
                    self._pending_external_speed_mmps = None
        else:
            self.target_dir = self.next_dir

        # Ramp duty
        if self.speed_mmps < self.target_speed_mmps:
            self.speed_mmps = min(self.speed_mmps + SPEED_MMps_STEP, self.target_speed_mmps)
        elif self.speed_mmps > self.target_speed_mmps:
            self.speed_mmps = max(self.speed_mmps - SPEED_MMps_STEP, self.target_speed_mmps)

        # Ramp angle
        if self.angle < self.target_angle:
            self.angle = min(self.angle + ANGLE_STEP, self.target_angle)
        elif self.angle > self.target_angle:
            self.angle = max(self.angle - ANGLE_STEP, self.target_angle)

        # Direction: already handled above

        self.label.setText(self.status_text())

    def connect_serial(self):
        try:
            if self.ser and self.ser.is_open:
                return
            self.ser = serial.Serial(SERIAL_PORT, BAUDRATE, timeout=1)
        except Exception:
            self.ser = None
        self.conn_label.setText(self.connection_text())

    def check_connection(self):
        if not (self.ser and self.ser.is_open):
            self.connect_serial()
        self.conn_label.setText(self.connection_text())

    def serial_sender(self):
        while self.running:
            msg = f"{self.speed_mmps},{self.dir},{self.angle}\n"
            #print(msg.strip(), end='\r')
            if self.ser and self.ser.is_open:
                try:
                    self.ser.write(msg.encode())
                    if self.ser.in_waiting > 0:
                        line = self.ser.readline().decode('utf-8').strip()
                        if line:
                            self.message_received.emit(line)
                except Exception:
                    self.ser = None
            time.sleep(UPDATE_INTERVAL / 1000.0)

    def serial_reader(self):
        while self.running:
            if self.ser and self.ser.is_open:
                try:
                    if self.ser.in_waiting > 0:
                        line = self.ser.readline().decode('utf-8').strip()
                        if line:
                            self.message_received.emit(line)
                except serial.SerialException:
                    self.ser = None
                    self.message_received.emit("Serial port disconnected.")
                    time.sleep(1)
            else:
                time.sleep(1)

    @pyqtSlot(int, int, int)
    def set_targets(self, speed_mmps, dir, angle):
        self.external_control = True
        self.target_angle = angle
        self.next_dir = dir
        # If direction is changing, ramp down duty first
        if self.dir != dir:
            self.target_speed_mmps = 0
            self.pending_dir_change = True
            self._pending_external_speed_mmps = speed_mmps  # Store for after direction change
        else:
            self.target_dir = dir
            self.target_speed_mmps = speed_mmps
            self.pending_dir_change = False
            self._pending_external_speed_mmps = None
        self.label.setText(self.status_text())

    def closeEvent(self, event):
        self.running = False  # Signal the serial thread to stop
        self.serial_thread.join()  # Wait for the thread to finish
        self.serial_reader_thread.join()
        if self.ser and self.ser.is_open:
            self.ser.close()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = RCCarController()
    window.show()
    sys.exit(app.exec_())