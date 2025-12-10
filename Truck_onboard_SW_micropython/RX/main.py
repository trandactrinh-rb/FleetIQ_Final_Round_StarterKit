from machine import Pin, Timer,WDT
import time
import network
import espnow
import select
import math
from neopixel import NeoPixel
import json


# --- Status Reporting ---
# SEND_STATUS_VIA_ESPNOW = True # Set to True to send status back to TX
tx_mac = None
peer_added = False
e = espnow.ESPNow()
keep_alive_text = ("•ᴗ•", "•.•")
keep_alive_stat = 0


def report_status(msg):
    """Sends status message via ESP-NOW or prints to console."""
    if SEND_STATUS_VIA_ESPNOW:
        if peer_added:
            try:
                e.send(tx_mac, str(msg))
            except OSError:
                # Peer may not be reachable, ignore error
                pass
    else:
        print(msg)

# NeoPixel setup
NEOPIXEL_PIN = 5
NUM_PIXELS = 1  # Change this if you have more than one NeoPixel
np = NeoPixel(Pin(NEOPIXEL_PIN), NUM_PIXELS)

# Turn on the NeoPixel after successful setup (white)
np[0] = (0, 0, 55)
np.write()
print("NeoPixel turned on to white.")

# Initialize Wi-Fi
sta_if = network.WLAN(network.STA_IF)
sta_if.active(True)

led= machine.Pin(8, machine.Pin.OUT) #ESP32-C3 super mini

# Create a variable to be toggled by the interrupt
interrupt_count = 0
interrupt_counter = 0
global_counter = 0
last_trigger_time = 0
DEBOUNCE_MS = 25

target_steps = 0
current_direction = 0
movement_active = False
current_steering_angle = 0

# Speed control variables
speed_setpoint = 0.0  # mm/s
current_speed = 0.0   # mm/s
last_speed_time = 0
last_interrupt_count = 0
# These will be loaded from config
# speed_filter_alpha = 0.9  # Low-pass filter coefficient
# MAXSPEED_MM_S = 250.0  # Maximum speed in mm/s

# PID output filter
filtered_pid_output = 0.0
# pid_output_filter_alpha = 0.5 # Smoothing factor for PID output

# Wheel parameters
WHEEL_DIAMETER_MM = 34.0
MAGNETS_PER_REVOLUTION = 6
print(f"MAGNETS_PER_REVOLUTION: {MAGNETS_PER_REVOLUTION}")
WHEEL_CIRCUMFERENCE_MM = math.pi * WHEEL_DIAMETER_MM * 21.0 / 16.0
STEPS_PER_MM = MAGNETS_PER_REVOLUTION / WHEEL_CIRCUMFERENCE_MM

# PID sampling rate (in milliseconds)
PID_SAMPLING_RATE_MS = 100
last_pid_time = 0

class PIDController:
    def __init__(self, kp=2.0, ki=0.5, kd=0.1, output_min=0, output_max=100):
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.output_min = output_min
        self.output_max = output_max
        
        self.previous_error = 0.0
        self.integral = 0.0
        self.last_time = 0
        
    def compute(self, setpoint, current_value):
        current_time = time.ticks_ms()
        dt = time.ticks_diff(current_time, self.last_time) / 1000.0  # Convert to seconds
        
        if dt <= 0:
            return self.output_min
            
        error = setpoint - current_value
        
        # Proportional term
        p_term = self.kp * error
        
        # Integral term
        self.integral += error * dt
        # Prevent integral windup
        if self.integral > 100:
            self.integral = 100
        elif self.integral < -100:
            self.integral = -100
        i_term = self.ki * self.integral
        
        # Derivative term
        d_term = self.kd * (error - self.previous_error) / dt
        
        # Calculate output
        output = p_term + i_term + d_term
        
        # Clamp output
        output = max(self.output_min, min(self.output_max, output))
        
        # Store values for next iteration
        self.previous_error = error
        self.last_time = current_time
        
        return output
    
    def reset(self):
        self.previous_error = 0.0
        self.integral = 0.0
        self.last_time = time.ticks_ms()

# Initialize PID controller
# Default values
pid_kp, pid_ki, pid_kd = 0.4, 0.2, 0.2
tx_mac_str = 'EC:DA:3B:BD:24:BC' # Default TX MAC
MAXSPEED_MM_S = 250.0
MAX_PWM_OUT = 70
speed_filter_alpha = 0.9
pid_output_filter_alpha = 0.5
SERVO_CENTER_CORRECTION = -6
CONNECTION_TIMEOUT_MS = 300
SEND_STATUS_VIA_ESPNOW = False
CONFIG_FILE = 'rx_config.json'

try:
    with open(CONFIG_FILE, 'r') as f:
        config = json.load(f)
        pid_kp = config.get('kp', pid_kp)
        pid_ki = config.get('ki', pid_ki)
        pid_kd = config.get('kd', pid_kd)
        tx_mac_str = config.get('tx_mac', tx_mac_str)
        MAXSPEED_MM_S = config.get('max_speed_mm_s', MAXSPEED_MM_S)
        speed_filter_alpha = config.get('speed_filter_alpha', speed_filter_alpha)
        pid_output_filter_alpha = config.get('pid_output_filter_alpha', pid_output_filter_alpha)
        SERVO_CENTER_CORRECTION = config.get('servo_center_correction', SERVO_CENTER_CORRECTION)
        CONNECTION_TIMEOUT_MS = config.get('connection_timeout_ms', CONNECTION_TIMEOUT_MS)
        SEND_STATUS_VIA_ESPNOW = config.get('send_status_via_espnow', SEND_STATUS_VIA_ESPNOW)
        report_status(f"Loaded config from {CONFIG_FILE}")
except (OSError, ValueError):
    report_status("No config file found, using default values.")
    # File doesn't exist or is invalid, will be created on first PID update.

speed_pid = PIDController(kp=pid_kp, ki=pid_ki, kd=pid_kd, output_min=20, output_max=MAX_PWM_OUT)
report_status(f"Initial PID: Kp={speed_pid.kp}, Ki={speed_pid.ki}, Kd={speed_pid.kd}")

# --- Timer-based Control Loop ---
control_timer = Timer(0)
run_control_loop = False  # Flag to signal the main loop

def control_loop_callback(timer):
    """
    This function is called by a hardware timer. It just sets a flag
    to signal the main loop to run the control logic.
    """
    global run_control_loop
    run_control_loop = True

def update_speed_measurement():
    """Update current speed measurement based on encoder feedback"""
    global current_speed, last_speed_time, last_interrupt_count
    
    current_time = time.ticks_ms()
    time_diff = time.ticks_diff(current_time, last_speed_time)
    
    if time_diff >= PID_SAMPLING_RATE_MS:  # Update every 50ms
        interrupt_diff = global_counter - last_interrupt_count
        
        if time_diff > 0:
            # Calculate instantaneous speed
            distance_mm = interrupt_diff / STEPS_PER_MM
            speed_mm_per_s = (distance_mm * 1000.0) / time_diff
            
            # Apply low-pass filter to smooth speed measurement
            current_speed = speed_filter_alpha * current_speed + (1 - speed_filter_alpha) * speed_mm_per_s
            
        last_speed_time = current_time
        last_interrupt_count = global_counter

# Initialize and start the hardware timer
control_timer.init(period=PID_SAMPLING_RATE_MS, mode=Timer.PERIODIC, callback=control_loop_callback)

def handle_interrupt(pin):
    global global_counter, interrupt_counter, target_steps, movement_active, last_trigger_time
    
    if not movement_active:
        return
    
    current_time = time.ticks_ms()

    if time.ticks_diff(current_time, last_trigger_time) > DEBOUNCE_MS:
        interrupt_counter += 1
        global_counter += 1
        last_trigger_time = current_time
    
    if interrupt_counter >= target_steps:
        movement_active = False
        set_drive(0, current_direction)  # Stop the car
        speed_setpoint = 0.0
        speed_pid.reset()

# Set up the GPIO pin for the button as an input with a pull-up resistor
button = Pin(4, Pin.IN, Pin.PULL_UP)

# Configure the interrupt on the button pin
button.irq(trigger=Pin.IRQ_FALLING, handler=handle_interrupt)

# Rear wheel drive PWM (GPIO0) and direction (GPIO1)
drive_pwm1 = machine.PWM(machine.Pin(0))
drive_pwm1.freq(1000)  # 1kHz typical for motor control
drive_pwm2 = machine.PWM(machine.Pin(1))
drive_pwm2.freq(1000)  # 1kHz typical for motor control

# Front wheel steering servo (GPIO3)
steering_servo = machine.Pin(3, machine.Pin.OUT)
steering_servo = machine.PWM(steering_servo)
steering_servo.freq(50)  # 50Hz for standard RC servo

mac_bytes = sta_if.config('mac')
mac_str = ':'.join('{:02X}'.format(b) for b in mac_bytes)
report_status(f'RX MAC: {mac_str}')

# Variables to store the current duty cycle
drive_pwm1_duty = 0
drive_pwm2_duty = 0

# Helper functions for control
def set_drive(speed, direction):
    # Max duty
    MAX_DUTY = 1023
    # speed: 0-100%, direction: 1=forward, 0=reverse
    duty = int(min(MAX_PWM_OUT,speed) / 100 * MAX_DUTY)
    global drive_pwm1_duty, drive_pwm2_duty
    
    if direction == 0:
        drive_pwm1.duty(duty)
        drive_pwm2.duty(0)
        drive_pwm1_duty = duty
        drive_pwm2_duty = 0
    else:
        drive_pwm1.duty(0)
        drive_pwm2.duty(duty)
        drive_pwm1_duty = 0
        drive_pwm2_duty = duty

def set_steering(angle):
    global current_steering_angle
    current_steering_angle = angle
    # SERVO_CENTER_CORRECTION = -6 # Now loaded from config
    SERVO_MAX_DEG = 180
    # angle: 0-SERVO_MAX_DEG degrees, map to 0.5ms-2.5ms pulse width
    angle = -angle + SERVO_MAX_DEG/2 - SERVO_CENTER_CORRECTION
    min_us = 500
    max_us = 2500
    us = int(min_us + (max_us - min_us) * angle / SERVO_MAX_DEG)
    duty = int(us * 1023 // 20000)  # 20ms period at 50Hz
    steering_servo.duty(duty)

def move_distance_mm(distance_mm, speed_mm_s=50, direction=1):
    """
    Move the car a specific distance in millimeters with speed control
    distance_mm: positive distance in mm
    speed_mm_s: speed in mm/s (max 100)
    direction: 1=forward, 0=reverse
    """
    global interrupt_counter, target_steps, current_direction, movement_active, speed_setpoint
    
    if distance_mm <= 0:
        return False
        
    # Clamp speed to maximum
    speed_mm_s = min(speed_mm_s, MAXSPEED_MM_S)
        
    # Reset counter and set target
    interrupt_counter = 0
    target_steps = round(distance_mm * STEPS_PER_MM + 0.5)
    current_direction = direction
    movement_active = True
    speed_setpoint = speed_mm_s
    
    # Reset PID controller
    speed_pid.reset()
    
    report_status(f"Moving {distance_mm}mm ({'forward' if direction==1 else 'reverse'}) at {speed_mm_s}mm/s, target steps: {target_steps}")
    return True

def move_forward_mm(distance_mm, speed_mm_s=50):
    """Move forward by specified distance in mm at specified speed"""
    return move_distance_mm(distance_mm, speed_mm_s, 1)

def move_backward_mm(distance_mm, speed_mm_s=50):
    """Move backward by specified distance in mm at specified speed"""
    return move_distance_mm(distance_mm, speed_mm_s, 0)

def stop_movement():
    """Stop current movement"""
    global movement_active, speed_setpoint
    movement_active = False
    speed_setpoint = 0.0
    set_drive(0, 0)
    set_steering(0)
    speed_pid.reset()

def is_moving():
    """Check if car is currently moving"""
    return movement_active

def get_distance_traveled():
    """Get distance traveled in current movement (mm)"""
    return interrupt_counter / STEPS_PER_MM

def parse_params(query):
    params = {}
    if query:
        for part in query.split('&'):
            if '=' in part:
                k, v = part.split('=', 1)
                params[k] = v
    return params

def parse_espnow_msg(msg):
    # Expecting msg as b'speed,direction,angle' or b'move_fw,distance,speed' or b'move_bw,distance,speed'
    try:
        msg_str = msg.decode()
        
        # Handle config command separately as it contains JSON
        if msg_str.startswith('config,'):
            try:
                _, config_json = msg_str.split(',', 1)
                config_data = json.loads(config_json)
                return 'config', config_data
            except (ValueError, json.JSONDecodeError) as e:
                report_status(f"Error parsing config JSON: {e}")
                return None, None

        parts = msg_str.split(',')
        
        # Check for movement commands with speed in mm/s
        if parts[0] == 'move_fw' and len(parts) >= 2:
            distance = float(parts[1])
            speed_mm_s = 50 if len(parts) < 3 else float(parts[2])
            return 'move_fw', distance, speed_mm_s
        elif parts[0] == 'move_bw' and len(parts) >= 2:
            distance = float(parts[1])
            speed_mm_s = 50 if len(parts) < 3 else float(parts[2])
            return 'move_bw', distance, speed_mm_s
        elif parts[0] == 'stop':
            return 'stop', None, None
        elif parts[0] == 'get_config':
            return 'get_config', None, None
        elif parts[0] == 'pid' and len(parts) == 4:
            kp = float(parts[1])
            ki = float(parts[2])
            kd = float(parts[3])
            return 'pid', kp, ki, kd
        elif len(parts) == 3:
            # Original format: speed,direction,angle (legacy mode)
            speed = int(parts[0])
            direction = int(parts[1])
            angle = int(parts[2])
            return speed, direction, angle
    except Exception as ex:
        report_status(f'ESP-NOW parse error: {ex}')
    return None, None, None

set_steering(0)
set_drive(0, 1)
# ESP-NOW control mode
report_status("Starting ESP-NOW control mode with PID speed control")
report_status("Listening for command from TX ...")

e.active(True)

poller = select.poll()
poller.register(e, select.POLLIN)
initialtime= time.ticks_ms()
cmd = ""

# --- Status Reporting Setup ---
tx_mac = bytes.fromhex(tx_mac_str.replace(':', ''))
try:
    e.add_peer(tx_mac)
    peer_added = True
    report_status(f"Peer {tx_mac_str} added for status reporting.")
except OSError as err:
    report_status(f"Error adding peer: {err}")

# CONNECTION_TIMEOUT_MS = 300 # Now loaded from config
LED_BLINK_TIME = 2000
last_msg_time = time.ticks_ms()


while True:
    # --- Feed the watchdog timer inside the main loop ---
    # The main loop now handles non-critical tasks.
    # wdt.feed()

    # --- Check for connection loss ---
    connection_lost = time.ticks_diff(time.ticks_ms(), last_msg_time) > CONNECTION_TIMEOUT_MS
    if connection_lost:
        if movement_active or current_steering_angle != 0:
            stop_movement()
            set_steering(0)
            report_status("\nConnection lost, stopping car.")
        LED_BLINK_TIME = 2000 # Slower blink for connection loss

    # Check if the control loop flag is set by the timer interrupt
    if run_control_loop:
        run_control_loop = False  # Reset the flag
        
        # 1. Update speed measurement
        update_speed_measurement()

        # 2. Run PID speed control if movement is active
        if movement_active and speed_setpoint > 0:
            pid_output = speed_pid.compute(speed_setpoint, current_speed)
            
            # Apply low-pass filter to PID output
            filtered_pid_output = pid_output_filter_alpha * filtered_pid_output + (1 - pid_output_filter_alpha) * pid_output

            #print("PID : ",filtered_pid_output)
            set_drive(filtered_pid_output, current_direction)
    
    events = poller.poll(10)  # Poll with a 10ms timeout
    if events:
        last_msg_time = time.ticks_ms()
        if connection_lost:
            report_status("\nConnection re-established.")
        LED_BLINK_TIME = 200
        # Expecting messages
        host, msg = e.recv()

        if msg:
            # report_status(time.ticks_ms(), " - " , ':'.join('{:02X}'.format(b) for b in host), msg, end="\r")
            if msg == b'end':
                #print("keep alive",  end="\r")
                print(keep_alive_text[keep_alive_stat], end="\r")
                keep_alive_stat+=1
                if keep_alive_stat > 1:
                    keep_alive_stat = 0
                continue
            
            result = parse_espnow_msg(msg)
            cmd = result
            if result[0] == 'get_config':
                report_status("Config requested by TX.")
                try:
                    with open(CONFIG_FILE, 'r') as f:
                        config_data = json.load(f)
                    
                    report_status("Sending config to TX key by key...")
                    for key, value in config_data.items():
                        response_msg = f"config_item: {key} = {value}"
                        e.send(tx_mac, response_msg)
                        time.sleep_ms(20) # Small delay to prevent flooding TX
                    
                    e.send(tx_mac, "config_end")
                    report_status("Finished sending config.")

                except Exception as e:
                    error_msg = f"Error reading/sending config: {e}"
                    report_status(error_msg)
                    # Also notify TX of the error
                    e.send(tx_mac, error_msg)
            elif result[0] == 'config':
                config_data = result[1]
                report_status(f"Received new config: {config_data}")
                print(config_data)

                # Update all configurable variables
                #global pid_kp, pid_ki, pid_kd, tx_mac_str, MAXSPEED_MM_S, speed_filter_alpha, pid_output_filter_alpha, SERVO_CENTER_CORRECTION, CONNECTION_TIMEOUT_MS, tx_mac, peer_added
                
                pid_kp = config_data.get('kp', pid_kp)
                pid_ki = config_data.get('ki', pid_ki)
                pid_kd = config_data.get('kd', pid_kd)
                tx_mac_str = config_data.get('tx_mac', tx_mac_str)
                MAXSPEED_MM_S = config_data.get('max_speed_mm_s', MAXSPEED_MM_S)
                MAX_PWM_OUT = config_data.get('max_pwm_out', MAX_PWM_OUT)
                speed_filter_alpha = config_data.get('speed_filter_alpha', speed_filter_alpha)
                pid_output_filter_alpha = config_data.get('pid_output_filter_alpha', pid_output_filter_alpha)
                SERVO_CENTER_CORRECTION = config_data.get('servo_center_correction', SERVO_CENTER_CORRECTION)
                CONNECTION_TIMEOUT_MS = config_data.get('connection_timeout_ms', CONNECTION_TIMEOUT_MS)
                SEND_STATUS_VIA_ESPNOW = config_data.get('send_status_via_espnow', SEND_STATUS_VIA_ESPNOW)

                # Re-initialize PID
                speed_pid.kp, speed_pid.ki, speed_pid.kd = pid_kp, pid_ki, pid_kd
                speed_pid.reset()
                report_status(f"PID re-initialized: Kp={pid_kp}, Ki={pid_ki}, Kd={pid_kd}")

                # Re-initialize ESP-NOW peer
                '''try:
                    tx_mac = bytes.fromhex(tx_mac_str.replace(':', ''))
                    e.add_peer(tx_mac)
                    peer_added = True
                    report_status(f"Peer updated to {tx_mac_str}")
                except Exception as e:
                    report_status(f"Error updating peer: {e}")'''

                # Save new config to file
                try:
                    with open(CONFIG_FILE, 'w') as f:
                        json.dump(config_data, f)
                    report_status(f"Saved new config to {CONFIG_FILE}")
                except OSError as e:
                    report_status(f"Error saving config: {e}")

            elif result[0] == 'pid':
                _, kp, ki, kd = result
                speed_pid.kp = kp
                speed_pid.ki = ki
                speed_pid.kd = kd
                speed_pid.reset()
                report_status(f"PID updated: Kp={kp}, Ki={ki}, Kd={kd}")
                # Save new PID parameters to file
                try:
                    # Preserve existing config if possible
                    try:
                        with open(CONFIG_FILE, 'r') as f:
                            config_data = json.load(f)
                    except (OSError, ValueError):
                        config_data = {}
                    
                    config_data['kp'] = kp
                    config_data['ki'] = ki
                    config_data['kd'] = kd

                    with open(CONFIG_FILE, 'w') as f:
                        json.dump(config_data, f)
                    report_status(f"Saved config to {CONFIG_FILE}")
                except OSError as e:
                    report_status(f"Error saving config: {e}")
            elif result[0] == 'move_fw':
                _, distance, speed_mm_s = result
                move_forward_mm(distance, speed_mm_s)
                report_status(f"\nMoving forward {distance}mm at {speed_mm_s}mm/s")
            elif result[0] == 'move_bw':
                _, distance, speed_mm_s = result
                move_backward_mm(distance, speed_mm_s)
                report_status(f"\nMoving backward {distance}mm at {speed_mm_s}mm/s")
            elif result[0] == 'stop':
                stop_movement()
                report_status("\nStopping movement")
            elif isinstance(result[0], int):  # Original speed,direction,angle format (legacy)
                speed, direction, angle = result
                current_direction = direction
                if speed > 0:
                    movement_active = True
                    target_steps = 9999
                    speed_setpoint = speed  # No speed control in legacy mode
                    if speed != speed_setpoint:
                        speed_pid.reset()
                else:
                    movement_active = False
                    target_steps = 0
                    speed_setpoint = 0
                    stop_movement()
                #set_drive(speed, direction)
                set_steering(angle)
            else:
                report_status("WARN: Invalid data, ignored.")
    
    # Blink LED and print status (lower priority tasks)
    if time.ticks_diff(time.ticks_ms(), initialtime) > LED_BLINK_TIME:
        initialtime = time.ticks_ms()
        led.value(not led.value())
        
    # Update NeoPixel status
    if connection_lost:
        # Breathing red effect for connection loss
        brightness = int((math.sin(time.ticks_ms() / 500) + 1) / 2 * 255)
        np[0] = (brightness, 0, 0)
    elif current_steering_angle != 0:
        if led.value():
            np[0] = (255, 200, 0)  # Yellow for turning
        else:
            np[0] = (0, 0, 0)      # Off for blinking
    elif movement_active:
        if current_direction == 1:
            np[0] = (0, 255, 0)  # Green for moving forward
        else:
            if led.value():
                np[0] = (255, 255, 255)  # White for moving backward
            else:
                np[0] = (0, 0, 0)      # Off for blinking
    else:
        np[0] = (255, 0, 0)  # Red for stopped
    np.write()
        
    # Print status only within the timed block to avoid flooding the console
    if not led.value() and time.ticks_diff(time.ticks_ms(), initialtime) < 10: # A bit of a hack to print on the timed interval
        if SEND_STATUS_VIA_ESPNOW:
            total_distance_mm = global_counter / STEPS_PER_MM
            if current_direction == 1:
                direction = "FW"
            else:
                direction = "BW"
            status_msg = f"\nDir\t: {direction}\nSpeed\t: {current_speed:.1f}mm/s\nSet\t: {speed_setpoint:.1f}mm/s\nTravel\t: {total_distance_mm:.1f}mm\nAngle\t: {current_steering_angle}deg"
            report_status(status_msg)
        else:
            # For console, use a more detailed format with carriage return
            status_msg = f"LED: {led.value()}, TX command: {cmd}, Speed: {current_speed:.1f}mm/s, Setpoint: {speed_setpoint:.1f}mm/s, PWM1 Duty: {drive_pwm1_duty}, PWM2 Duty: {drive_pwm2_duty}, Global Count: {global_counter}"
            print(status_msg, end='\r')
