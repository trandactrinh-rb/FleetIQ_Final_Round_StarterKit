# RC Car Controller

This project is a Python-based GUI application for controlling a remote-controlled car via a serial connection. It provides a simple interface to send control commands for speed (mm/s), direction, and steering angle.

## Features

-   **GUI Interface**: Built with PyQt5 for a user-friendly experience.
-   **Keyboard Control**: Control the car's movement using the arrow keys.
-   **Real-time Status**: Displays the current speed (mm/s), direction, and angle.
-   **Serial Communication**: Sends control commands to a microcontroller (like an Arduino or ESP32) connected via a serial port.
-   **Message Console**: Shows messages received from the microcontroller and allows sending custom messages.
-   **Automatic Reconnection**: Automatically tries to reconnect to the serial port if the connection is lost.

## Prerequisites

Before running the application, make sure you have the following Python libraries installed:

-   **PyQt5**: For the graphical user interface.
-   **pyserial**: For serial communication with the microcontroller.

You can install them using pip:

```bash
pip install PyQt5 pyserial
```

## How to Use

1.  **Configure the Serial Port**:
    -   Open the `keyboard_control_gui.py` file.
    -   Modify the `SERIAL_PORT` variable to match the COM port your microcontroller is connected to.
    -   Adjust the `BAUDRATE` if necessary (default is 115200).

2.  **Run the Application**:
    -   Execute the script from your terminal:
        ```bash
        python keyboard_control_gui.py
        ```

3.  **Control the Car**:
    -   **Up Arrow**: Increase speed (mm/s) in the forward direction.
    -   **Down Arrow**: Increase speed (mm/s) in the reverse direction.
    -   **Left Arrow**: Steer left.
    -   **Right Arrow**: Steer right.
    -   Releasing the keys will gradually bring the car to a stop and straighten the wheels.

## Communication Protocol

The application sends control commands over the serial port in the following format:

`speed_mmps,direction,angle\n`

-   `speed_mmps`: An integer representing the motor's speed in mm/s (0-150).
-   `direction`: `1` for forward, `0` for reverse.
-   `angle`: An integer for the steering angle (-50 to 50).

The microcontroller should be programmed to parse this string and actuate the motors accordingly.
