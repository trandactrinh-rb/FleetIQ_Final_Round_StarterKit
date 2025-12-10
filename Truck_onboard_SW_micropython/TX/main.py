# This is TX code

import network
import espnow
import time
import sys
from machine import Pin, Timer
from neopixel import NeoPixel
import uselect

# A WLAN interface must be active to send()/recv()
sta = network.WLAN(network.WLAN.IF_STA)  # Or network.WLAN.IF_AP
sta.active(True)
sta.config(channel=1)  # Set channel to 1
mac_bytes = sta.config('mac')
mac_str = ':'.join('{:02X}'.format(b) for b in mac_bytes)
print('TX MAC:', mac_str)
# sta.disconnect()      # For ESP8266

print("starting tx ...")

peer = b'\x48\x31\xB7\x56\xD5\xEC'
#peer = b'\x20\x6E\xF1\x6C\xE8\xA4'   # Orange Truck

e = espnow.ESPNow()
e.active(True)
try:
    e.add_peer(peer)      # Must add_peer() before send()
except OSError as ex:
    if 'ESP_ERR_ESPNOW_EXIST' in str(ex):
        print('Peer already exists, continuing...')
    else:
        raise
NEOPIXEL_PIN = 10
NUM_PIXELS = 1
np = NeoPixel(Pin(NEOPIXEL_PIN), NUM_PIXELS)
timer = Timer(0)  # Use a virtual timer (-1)
np_off_color = (0, 0, 0)
np_on_color = (0, 50, 0)  # Use green to make it visible
def turn_off_neopixel(t):
    np[0] = np_off_color
    np.write()
def flash_neopixel():
    np[0] = np_on_color
    np.write()
    timer.init(period=1000, mode=Timer.ONE_SHOT, callback=turn_off_neopixel)

print("starting steering test first ... ")
e.send(peer, b"Starting the test")
for i in range(-45, 45, 5):
    msg = f"{0},{1},{i}".encode()  # Example: speed=0, direction=1, angle=i
    e.send(peer, msg)
    print(f"{msg}", end="\r")
    time.sleep_ms(50)

for i in range(45, -45, -5):
    msg = f"{0},{1},{i}".encode()  # Example: speed=0, direction=1, angle=i
    e.send(peer, msg)
    print(f"{msg}", end="\r")
    time.sleep_ms(50)

msg = "0,1,0".encode()
e.send(peer, msg)

e.send(peer, b'end')
print("test is completed")

np[0] = np_off_color
np.write()
print("NeoPixel turned off.")
# Read from serial and send via ESP-NOW
# Read from serial and send via ESP-NOW
print("Listening for command from PC and messages from RX")

last_msg_time = time.ticks_ms()
CONNECTION_TIMEOUT_MS = 300

# Use poller for non-blocking stdin read
poller = uselect.poll()
poller.register(sys.stdin, uselect.POLLIN)

while True:
    # Check for incoming ESP-NOW messages
    host, msg = e.recv(10)  # Non-blocking read with 10ms timeout
    if msg:
        sender_mac_str = ':'.join('%02X' % b for b in host)
        print(f"RX - {sender_mac_str}")
        try:
            print(f"{msg.decode()}")
        except UnicodeError:
            print(f"{msg}")

    events = poller.poll(10)
    if events:
        command = sys.stdin.readline().strip()
        if command:
            # print(f"received from PC: {command}")
            flash_neopixel()  # Flash the NeoPixel when a command is received
            try:
                e.send(peer, command)
            except OSError as err:
                print("RX ERROR", err)
        # Clear the input buffer
        while poller.poll(0):
            sys.stdin.readline()
            
    if time.ticks_diff(time.ticks_ms(), last_msg_time) > CONNECTION_TIMEOUT_MS:
        try:
            #print("...", end="\r")
            e.send(peer, b'end')
        except OSError as err:
            if err.errno == 116:  # ETIMEDOUT
                print("RX ETIMEDOUT")
            else:
                print("RX ERROR", err)
        last_msg_time = time.ticks_ms()




