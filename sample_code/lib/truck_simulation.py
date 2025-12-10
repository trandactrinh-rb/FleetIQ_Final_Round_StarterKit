import pygame
import math
import numpy as np
import cv2
from pygame.locals import *

# Initialize Pygame
pygame.init()

# Constants
WINDOW_WIDTH = 1120
WINDOW_HEIGHT = 1040

#WINDOW_WIDTH = 900
#WINDOW_HEIGHT = 900

FPS = 60

# Pixel to millimeter conversion
PX_TO_MM_RATIO = 2.5  # mm per pixel
MM_TO_PX_RATIO = 0.4  # pixels per mm

#PX_TO_MM_RATIO = 2.0  # mm per pixel
#MM_TO_PX_RATIO = 0.5  # pixels per mm

# Car properties
CAR_WIDTH = int(120 * MM_TO_PX_RATIO)
CAR_HEIGHT = int(100 * MM_TO_PX_RATIO)
WHEELBASE = int(100 *MM_TO_PX_RATIO)  # Distance between front and rear axles
MAX_STEERING_ANGLE = math.radians(45)  # Maximum steering angle in radians
MAX_SPEED = 100
ACCELERATION = 2
DECELERATION = 1
FRICTION = 1
ARUCO_Y_OFFSET = 0  # Offset of ArUco marker from car center in pixels
ARUCO_SIZE_PX = int(70 * MM_TO_PX_RATIO)

def px_to_mm(pixels):
    """Convert pixels to millimeters"""
    return pixels * PX_TO_MM_RATIO

def mm_to_px(millimeters):
    """Convert millimeters to pixels"""
    return millimeters * MM_TO_PX_RATIO

# Colors
WHITE = (255, 255, 255)
RED = (255, 0, 0)
BLACK = (0, 0, 0)
BLUE = (0, 0, 255)
GREEN = (0, 255, 0)

class Car:
    def __init__(self, x, y, headless=False):
        self.headless = headless
        # Position and orientation
        self.x = x
        self.y = y
        self.angle = 0  # Car's heading angle in radians
        
        # Velocity and steering
        self.velocity = 0
        self.steering_angle = 0
        
        # State for fixed distance movement
        self.is_moving_to_target = False
        self.target_distance = 0
        self.distance_traveled = 0
        
        # State for turn sequence
        self.is_in_turn_sequence = False
        self.turn_sequence = []
        self.current_turn_step = 0
        self.target_heading_deg = None
        
        # Car dimensions
        self.width = CAR_WIDTH
        self.height = CAR_HEIGHT
        self.wheelbase = WHEELBASE
        
        if not self.headless:
            # Generate ArUco marker
            self.aruco_marker = self.generate_aruco_marker(11, ARUCO_SIZE_PX)  # ID=10, size=80x80
            
            # Create car surface
            self.original_surface = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
            self.original_surface.fill(WHITE)
            
            # Add ArUco marker to the car roof (centered) - drawn last to be on top
            marker_x = (self.width - ARUCO_SIZE_PX) // 2 - ARUCO_Y_OFFSET
            marker_y = (self.height - ARUCO_SIZE_PX) // 2
            # Draw a small white background for the marker to ensure visibility
            pygame.draw.rect(self.original_surface, WHITE, (marker_x - 2, marker_y - 2, 84, 84))
            self.original_surface.blit(self.aruco_marker, (marker_x, marker_y))
            
            self.surface = self.original_surface
            self.rect = self.surface.get_rect()
        else:
            self.aruco_marker = None
            self.original_surface = None
            self.surface = None
            self.rect = None
        
    def generate_aruco_marker(self, marker_id, size):
        """Generate an ArUco marker and convert it to a pygame surface"""
        # Create ArUco dictionary (4x4_50 is commonly used)
        aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        
        # Generate the marker
        marker_image = cv2.aruco.generateImageMarker(aruco_dict, marker_id, size)
        
        # Convert from OpenCV format (grayscale) to pygame format (RGB)
        marker_rgb = cv2.cvtColor(marker_image, cv2.COLOR_GRAY2RGB)
        
        # Convert to pygame surface
        marker_surface = pygame.surfarray.make_surface(marker_rgb.swapaxes(0, 1))
        
        # Rotate the marker 90 degrees clockwise
        marker_surface = pygame.transform.rotate(marker_surface, -90)
        
        return marker_surface
        
    def update(self, dt):
        if self.is_in_turn_sequence:
            # Check if we have reached the target heading
            if self.target_heading_deg is not None:
                current_heading_deg = math.degrees(self.angle)
                angle_diff = (self.target_heading_deg - current_heading_deg + 180) % 360 - 180
                if abs(angle_diff) < 5.0: # Tolerance of 5 degrees
                    self.is_in_turn_sequence = False
                    self.turn_sequence = []
                    self.current_turn_step = 0
                    self.target_heading_deg = None
                    self.center_steering()
                    self.velocity = 0 # Stop the car
                    self.is_moving_to_target = False # Stop any active move segment

            if self.is_in_turn_sequence and not self.is_moving_to_target:
                if self.current_turn_step < len(self.turn_sequence):
                    # Execute next step in the sequence
                    step = self.turn_sequence[self.current_turn_step]
                    step()
                    self.current_turn_step += 1
                else:
                    # Sequence finished
                    self.is_in_turn_sequence = False
                    self.turn_sequence = []
                    self.current_turn_step = 0
                    self.target_heading_deg = None
                    self.center_steering()

        if self.is_moving_to_target:
            distance_this_frame = abs(self.velocity) * dt
            self.distance_traveled += distance_this_frame

            if self.distance_traveled >= self.target_distance:
                # Correct for overshoot
                overshoot = self.distance_traveled - self.target_distance
                correction_distance = distance_this_frame - overshoot
                
                # Recalculate position based on corrected distance for this frame
                if abs(self.steering_angle) > 0.001:
                    turning_radius = self.wheelbase / math.tan(self.steering_angle)
                    angular_velocity = self.velocity / turning_radius
                    angle_change = angular_velocity * dt * (correction_distance / distance_this_frame)
                    self.angle += angle_change
                
                self.x += (self.velocity * math.cos(self.angle) * dt) * (correction_distance / distance_this_frame)
                self.y += (self.velocity * math.sin(self.angle) * dt) * (correction_distance / distance_this_frame)

                self.velocity = 0
                self.is_moving_to_target = False
                if not self.is_in_turn_sequence:
                    self.center_steering()
            else:
                # Update car position using bicycle model (Ackerman steering)
                if abs(self.steering_angle) > 0.001:
                    turning_radius = self.wheelbase / math.tan(self.steering_angle)
                    angular_velocity = self.velocity / turning_radius
                    self.angle += angular_velocity * dt
                
                # Update position
                self.x += self.velocity * math.cos(self.angle) * dt
                self.y += self.velocity * math.sin(self.angle) * dt
        else:
            # Update car position using bicycle model (Ackerman steering)
            if abs(self.velocity) > 0.01:
                # Calculate the turning radius
                if abs(self.steering_angle) > 0.001:
                    turning_radius = self.wheelbase / math.tan(self.steering_angle)
                    angular_velocity = self.velocity / turning_radius
                    self.angle += angular_velocity * dt
                
                # Update position
                self.x += self.velocity * math.cos(self.angle) * dt
                self.y += self.velocity * math.sin(self.angle) * dt
            
            # Apply friction
            if self.velocity > 0:
                self.velocity = max(0, self.velocity - FRICTION)
            elif self.velocity < 0:
                self.velocity = min(0, self.velocity + FRICTION)
        
        # Keep car within window bounds
        self.x = max(self.width//2, min(WINDOW_WIDTH - self.width//2, self.x))
        self.y = max(self.height//2, min(WINDOW_HEIGHT - self.height//2, self.y))
        
        # Update car surface rotation
        if not self.headless and self.original_surface is not None:
            self.surface = pygame.transform.rotozoom(self.original_surface, -math.degrees(self.angle), 1.0)
            self.rect = self.surface.get_rect(center=(self.x, self.y))
            # Convert surface to per-pixel alpha to handle rotation transparency properly
            self.surface = self.surface.convert_alpha()
    
    def accelerate(self):
        self.velocity = min(MAX_SPEED, self.velocity + ACCELERATION)
    
    def brake(self):
        if self.velocity > 0:
            self.velocity = max(0, self.velocity - DECELERATION)
        else:
            self.velocity = max(-MAX_SPEED/2, self.velocity - DECELERATION)
    
    def reverse(self):
        self.velocity = max(-MAX_SPEED/2, self.velocity - ACCELERATION)
    
    def move_forward_distance(self, distance_mm, speed_mm_s, steering_angle_deg=0):
        if self.is_moving_to_target:
            return
        self.is_moving_to_target = True
        self.target_distance = mm_to_px(distance_mm)
        self.distance_traveled = 0
        self.velocity = mm_to_px(speed_mm_s)
        self.steering_angle = math.radians(steering_angle_deg)

    def move_backward_distance(self, distance_mm, speed_mm_s, steering_angle_deg=0):
        if self.is_moving_to_target:
            return
        self.is_moving_to_target = True
        self.target_distance = mm_to_px(distance_mm)
        self.distance_traveled = 0
        self.velocity = -mm_to_px(speed_mm_s)
        self.steering_angle = math.radians(steering_angle_deg)

    def three_point_turn(self, target_heading_deg):
        if self.is_moving_to_target or self.is_in_turn_sequence:
            return

        current_heading_deg = math.degrees(self.angle)
        
        # Normalize angles to be within -180 to 180
        angle_diff = (target_heading_deg - current_heading_deg + 180) % 360 - 180

        self.is_in_turn_sequence = True
        self.current_turn_step = 0
        self.target_heading_deg = target_heading_deg
        
        # Determine turn direction and set steering angles
        if angle_diff > 0: # Turn left
            steer1 = 45
            steer2 = -45
        else: # Turn right
            steer1 = -45
            steer2 = 45

        # A simple, fixed-size 3-point turn maneuver aimed in the correct direction.
        # A more complex implementation could calculate distances dynamically.
        self.turn_sequence = [
            lambda: self.move_forward_distance(150, 80, steer1),
            lambda: self.move_backward_distance(150, 80, steer2),
            lambda: self.move_forward_distance(50, 80, steer1 * 0.5) # Final adjustment
        ]

    def steer_left(self):
        self.steering_angle = max(-MAX_STEERING_ANGLE, self.steering_angle - 0.05)
    
    def steer_right(self):
        self.steering_angle = min(MAX_STEERING_ANGLE, self.steering_angle + 0.05)
    
    def center_steering(self):
        # Gradually return steering to center
        if abs(self.steering_angle) > 0.01:
            if self.steering_angle > 0:
                self.steering_angle = max(0, self.steering_angle - 0.03)
            else:
                self.steering_angle = min(0, self.steering_angle + 0.03)
        else:
            self.steering_angle = 0
    
    def draw(self, screen):
        if self.headless:
            return
        screen.blit(self.surface, self.rect)
        
        # Draw 4 wheels on the car
        # Wheel dimensions
        wheel_width = 17
        wheel_height = 7
        
        # Calculate wheel positions relative to car center
        front_axle_offset = self.wheelbase // 2     # Front axle position
        rear_axle_offset = -self.wheelbase // 2     # Rear axle position
        wheel_side_offset = self.height // 2 + 5    # Distance from center to wheel
        
        # Front wheels (steered)
        front_left_x = self.x + front_axle_offset * math.cos(self.angle) - wheel_side_offset * math.sin(self.angle)
        front_left_y = self.y + front_axle_offset * math.sin(self.angle) + wheel_side_offset * math.cos(self.angle)
        
        front_right_x = self.x + front_axle_offset * math.cos(self.angle) + wheel_side_offset * math.sin(self.angle)
        front_right_y = self.y + front_axle_offset * math.sin(self.angle) - wheel_side_offset * math.cos(self.angle)
        
        # Rear wheels (fixed)
        rear_left_x = self.x + rear_axle_offset * math.cos(self.angle) - wheel_side_offset * math.sin(self.angle)
        rear_left_y = self.y + rear_axle_offset * math.sin(self.angle) + wheel_side_offset * math.cos(self.angle)
        
        rear_right_x = self.x + rear_axle_offset * math.cos(self.angle) + wheel_side_offset * math.sin(self.angle)
        rear_right_y = self.y + rear_axle_offset * math.sin(self.angle) - wheel_side_offset * math.cos(self.angle)
        
        # Draw wheels
        # Front wheels (turn with steering angle)
        front_wheel_angle = self.angle + self.steering_angle
        self.draw_wheel(screen, front_left_x, front_left_y, front_wheel_angle, wheel_width, wheel_height)
        self.draw_wheel(screen, front_right_x, front_right_y, front_wheel_angle, wheel_width, wheel_height)
        
        # Rear wheels (fixed angle)
        self.draw_wheel(screen, rear_left_x, rear_left_y, self.angle, wheel_width, wheel_height)
        self.draw_wheel(screen, rear_right_x, rear_right_y, self.angle, wheel_width, wheel_height)
        
        # Calculate front of car position to avoid covering ArUco marker
        front_offset = self.width // 2 - 10  # Position near front of car
        front_x = self.x + front_offset * math.cos(self.angle)
        front_y = self.y + front_offset * math.sin(self.angle)
        
        # Draw steering angle indicator from front of car
        steering_indicator_length = 40
        steering_x = front_x + steering_indicator_length * math.cos(self.angle + self.steering_angle)
        steering_y = front_y + steering_indicator_length * math.sin(self.angle + self.steering_angle)
        pygame.draw.line(screen, GREEN, (front_x, front_y), (steering_x, steering_y), 3)
        
        # Draw velocity vector from front of car
        if abs(self.velocity) > 0.1:
            vel_length = abs(self.velocity)
            vel_x = front_x + vel_length * math.cos(self.angle)
            vel_y = front_y + vel_length * math.sin(self.angle)
            pygame.draw.line(screen, BLUE, (front_x, front_y), (vel_x, vel_y), 2)
    
    def draw_wheel(self, screen, x, y, angle, width, height):
        if self.headless:
            return
        """Draw a single wheel at the specified position and angle"""
        # Create wheel surface
        wheel_surface = pygame.Surface((width, height), pygame.SRCALPHA)
        wheel_surface.fill(BLACK)
        pygame.draw.rect(wheel_surface, WHITE, (1, 1, width-2, height-2))  # White center
        
        # Rotate wheel to match angle
        rotated_wheel = pygame.transform.rotozoom(wheel_surface, -math.degrees(angle), 1.0)
        wheel_rect = rotated_wheel.get_rect(center=(x, y))
        
        # Draw the wheel
        screen.blit(rotated_wheel, wheel_rect)

class CarSimulation:
    def __init__(self):
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        pygame.display.set_caption("Car Driving Simulation with Ackerman Steering")
        self.clock = pygame.time.Clock()
        
        # Load and scale the city image
        try:
            self.background = pygame.image.load("city_image_280x260.png")
            self.background = pygame.transform.scale(self.background, (WINDOW_WIDTH, WINDOW_HEIGHT))
        except pygame.error:
            # Create a simple background if image not found
            self.background = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
            self.background.fill((50, 150, 50))  # Green background
            # Draw some roads
            pygame.draw.rect(self.background, (100, 100, 100), (0, WINDOW_HEIGHT//2 - 50, WINDOW_WIDTH, 100))
            pygame.draw.rect(self.background, (100, 100, 100), (WINDOW_WIDTH//2 - 50, 0, 100, WINDOW_HEIGHT))
            # Draw road markings
            for i in range(0, WINDOW_WIDTH, 60):
                pygame.draw.rect(self.background, WHITE, (i, WINDOW_HEIGHT//2 - 5, 30, 10))
            for i in range(0, WINDOW_HEIGHT, 60):
                pygame.draw.rect(self.background, WHITE, (WINDOW_WIDTH//2 - 5, i, 10, 30))
        
        # Create car at bottom left of screen
        self.car = Car(CAR_WIDTH // 2 , WINDOW_HEIGHT // 2)
        
        # Font for displaying information
        self.font = pygame.font.SysFont("Segoe UI", 16)
        
        self.running = True
    
    def handle_events(self):
        for event in pygame.event.get():
            if event.type == QUIT:
                self.running = False
            elif event.type == KEYDOWN:
                if event.key == K_ESCAPE:
                    self.running = False
                elif event.key == K_f:
                    self.car.move_forward_distance(100, 100)
                elif event.key == K_b:
                    self.car.move_backward_distance(100, 100)
                elif event.key == K_g:
                    self.car.move_forward_distance(100, 100, 20)
                elif event.key == K_v:
                    self.car.move_backward_distance(100, 100, -20)
                elif event.key == K_t:
                    # Target angle is relative to current, so 180 for a turnaround
                    target_angle = math.degrees(self.car.angle) + 180
                    self.car.three_point_turn(target_angle)
                elif event.key == K_h:
                    target_angle = math.degrees(self.car.angle) - 120
                    self.car.three_point_turn(target_angle)
                elif event.key == K_j:
                    target_angle = math.degrees(self.car.angle) + 120
                    self.car.three_point_turn(target_angle)
    
    def handle_input(self):
        if self.car.is_moving_to_target or self.car.is_in_turn_sequence:
            return # Disable manual control during fixed movement

        keys = pygame.key.get_pressed()
        
        # Acceleration and braking
        if keys[K_UP] or keys[K_w]:
            self.car.accelerate()
        elif keys[K_DOWN] or keys[K_s]:
            self.car.reverse()
        else:
            # Apply natural deceleration when no input
            if abs(self.car.velocity) > 0.01:
                if self.car.velocity > 0:
                    self.car.velocity = max(0, self.car.velocity - FRICTION * 2)
                else:
                    self.car.velocity = min(0, self.car.velocity + FRICTION * 2)
        
        # Steering
        if keys[K_LEFT] or keys[K_a]:
            self.car.steer_left()
        elif keys[K_RIGHT] or keys[K_d]:
            self.car.steer_right()
        else:
            self.car.center_steering()
        
        # Additional controls
        if keys[K_SPACE]:
            self.car.brake()
    
    def update(self, dt):
        self.car.update(dt)
    
    def draw(self):
        # Draw background
        self.screen.blit(self.background, (0, 0))
        
            
        # Draw UI information
        # Normalize angle to -180 to 180 degrees with 90 degree offset
        display_angle = math.degrees(self.car.angle) + 90
        while display_angle > 180:
            display_angle -= 360
        while display_angle <= -180:
            display_angle += 360
            
        info_texts = [
            f"Speed: {abs(self.car.velocity):.1f} px/s ({px_to_mm(abs(self.car.velocity)):.1f} mm/s)",
            f"Steering: {math.degrees(self.car.steering_angle):.1f}°",
            #f"Position: ({self.car.x:.0f}, {self.car.y:.0f}) px",
            f"Position (mm): ({px_to_mm(self.car.x):.1f}, {px_to_mm(self.car.y-ARUCO_Y_OFFSET):.1f}) mm",
            f"Car Size: {CAR_WIDTH}x{CAR_HEIGHT} px ({px_to_mm(CAR_WIDTH):.1f}x{px_to_mm(CAR_HEIGHT):.1f} mm)",
            f"Angle: {display_angle:.1f}°",
            f"Conversion: (1px = {PX_TO_MM_RATIO:.3f}mm)",
            f"Offset: +0mm applied to position",
            "",
            "Controls:",
            "W/UP: Accelerate",
            "S/DOWN: Reverse",
            "A/LEFT: Steer Left",
            "D/RIGHT: Steer Right",
            "SPACE: Brake",
            "F: Move forward 100mm",
            "B: Move backward 100mm",
            "G: Move fw 100mm with 20deg steer",
            "V: Move bw 100mm with 20deg steer",
            "T: Perform 3-point turn (180deg)",
            "H: Turn -90deg",
            "J: Turn +90deg",
            "ESC: Exit"
        ]
        
        y_offset = 10
        x_position = 10  # Center-left position
        for text in info_texts:
            if text:  # Skip empty strings
                surface = self.font.render(text, True, RED)
                self.screen.blit(surface, (x_position, y_offset))
            y_offset += 18
        
        # Draw car
        self.car.draw(self.screen)
        
        pygame.display.flip()
    
    def run(self):
        while self.running:
            dt = self.clock.tick(FPS) / 1000.0  # Convert to seconds
            
            self.handle_events()
            self.handle_input()
            self.update(dt)
            self.draw()
        
        pygame.quit()

if __name__ == "__main__":
    simulation = CarSimulation()
    simulation.run()
