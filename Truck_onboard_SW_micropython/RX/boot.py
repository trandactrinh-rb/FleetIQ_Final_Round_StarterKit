# This file is executed on every boot (including wake-boot from deepsleep)
#import esp
#esp.osdebug(None)
#import webrepl
#webrepl.start()
import machine, time
led= machine.Pin(8, machine.Pin.OUT) #ESP32-C3 super mini

# Rear wheel drive PWM (GPIO0) and direction (GPIO1)
drive_pwm1 = machine.PWM(machine.Pin(0))
drive_pwm1.freq(1000)  # 1kHz typical for motor control
drive_pwm2 = machine.PWM(machine.Pin(1))
drive_pwm2.freq(1000)  # 1kHz typical for motor control

# Front wheel steering servo (GPIO3)
steering_servo = machine.Pin(3)
steering_servo = machine.PWM(steering_servo)
steering_servo.freq(50)  # 50Hz for standard RC servo

# Helper functions for control
def set_drive(speed, direction):
    # Max duty
    MAX_DUTY = 500
    # speed: 0-1023, direction: 0=forward, 1=reverse
    duty = int(speed / 100 * MAX_DUTY)
    #duty = min(duty, MAX_DUTY)
    
    if direction == 0:
        drive_pwm1.duty(duty)
        drive_pwm2.duty(0)
    else:
        drive_pwm1.duty(0)
        drive_pwm2.duty(duty)

def set_steering(angle):
    SERVO_CENTER_CORRECTION = -6
    SERVO_MAX_DEG = 180
    # angle: 0-SERVO_MAX_DEG degrees, map to 0.5ms-2.5ms pulse width
    angle = -angle + SERVO_MAX_DEG/2 - SERVO_CENTER_CORRECTION
    min_us = 500
    max_us = 2500
    us = int(min_us + (max_us - min_us) * angle / SERVO_MAX_DEG)
    duty = int(us * 1023 // 20000)  # 20ms period at 50Hz
    steering_servo.duty(duty)
    
set_drive(0, 0)
set_steering(0)


print("Booting to the RX mode ...")


# Normal boot sequence
for i in range(0, 10):
    time.sleep_ms(200)
    led.value(not led.value())
    print("." * i, end="\r")

print("Booting completed!")