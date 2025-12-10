# Truck Onboard Software (MicroPython)

This project contains the MicroPython software for the onboard truck system.

## Project Structure

- `boot.py`: This script runs when the device boots up. It can be used to set up the environment.
- `main.py`: This is the main script that runs after `boot.py`. It contains the main logic of the application.
- `rx_config.json`: Configuration file for the receiver (RX) module.

## Getting Started

1.  Ensure you have a MicroPython-compatible board.
2.  Flash the MicroPython firmware onto your board.
3.  Copy the files (`boot.py`, `main.py`, `rx_config.json`) to the root directory of the board's filesystem.
4.  Reset the board to run the application.

## Development with Thonny and ESP32

### Thonny Configuration

1.  Download and install [Thonny IDE](https://thonny.org/).
2.  Connect your ESP32 board to your computer.
3.  In Thonny, go to `Tools` > `Options...`.
4.  Select the `Interpreter` tab.
5.  Choose `MicroPython (ESP32)` from the interpreter dropdown list.
6.  Select the port your ESP32 is connected to. If you're not sure, you can find it in your computer's Device Manager.
7.  Click `OK`. Thonny will now be configured to communicate with your ESP32.

### Opening and Running the Project

1.  Open Thonny.
2.  Use the `File` > `Open...` dialog to navigate to the project folder and open the files (`main.py`, `boot.py`).
3.  To upload the files to your ESP32, select each file and go to `File` > `Save copy...` and choose `MicroPython device`. Save the file with the same name on the device.
4.  Once all files are on the device, you can run the main script by pressing `Ctrl+D` in the Thonny shell to perform a soft reboot of the device. The `main.py` script will execute automatically after `boot.py`.
5.  You can also run the script directly from the editor by pressing the `F5` key or clicking the `Run current script` button.
