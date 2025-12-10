import pygame
import re
import math
import requests
import threading
from lib.truck_simulation import Car, WINDOW_WIDTH, WINDOW_HEIGHT, MAX_STEERING_ANGLE, mm_to_px, px_to_mm
import time
import serial
import serial.tools.list_ports
import json

CAR_ID = 11
LOCATION_SERVER = f"http://localhost:8080/car/{CAR_ID}"

WHITE = (255, 255, 255)
OFFSET_X = 0 #mm
OFFSET_Y = 0 #mm
DISTANCE_THRESHOLD_MM = 150 

class TruckController:
    def __init__(self, port="COM3", baudrate=115200):
        self.port = port
        self.baudrate = baudrate
        self.serial = None
        self.connect()

    def connect(self):
        """Attempt to connect or reconnect to the serial port."""
        if self.is_connected():
            return True
        try:
            self.serial = serial.Serial(self.port, self.baudrate, timeout=1)
            print(f"Successfully connected to truck on {self.port}")
            return True
        except serial.SerialException:
            self.serial = None
            return False

    def is_connected(self):
        """Check if the serial connection is active."""
        return self.serial is not None and self.serial.is_open

    def send_command(self, command):
        if not self.is_connected():
            # print("Warning: Truck not connected. Command not sent.")
            return
        try:
            full_command = command + '\n'
            self.serial.write(full_command.encode())
            # print(f"Sent: {full_command.strip()}")
        except serial.SerialException as e:
            print(f"Serial error: {e}. Disconnecting.")
            self.close()

    def read_response(self, timeout=1):
        if not self.is_connected():
            return None
        try:
            # Temporarily set timeout for this read
            original_timeout = self.serial.timeout
            self.serial.timeout = timeout
            line = self.serial.readline().decode('utf-8').strip()
            self.serial.timeout = original_timeout
            return line if line else None
        except serial.SerialException as e:
            print(f"Serial error on read: {e}. Disconnecting.")
            self.close()
            return None

    def move_forward(self, distance_mm, speed_mm_s=80):
        """Send command to move forward."""
        self.send_command(f"move_fw,{distance_mm},{speed_mm_s}")

    def move_backward(self, distance_mm, speed_mm_s=80):
        """Send command to move backward."""
        self.send_command(f"move_bw,{distance_mm},{speed_mm_s}")

    def set_steering(self, angle):
        """Set steering angle directly. This uses the legacy command format."""
        # We send speed=0 to only set the angle without moving.
        self.send_command(f"0,1,{int(angle)}")

    def set_pid(self, kp, ki, kd):
        """Send command to set PID parameters."""
        self.send_command(f"pid,{kp},{ki},{kd}")

    def get_config(self):
        """Requests the config from the truck and prints it."""
        print("Requesting config from truck...")
        self.send_command("get_config")
        start_time = time.time()
        # Wait for a response that contains the config data
        while time.time() - start_time < 6: # 3-second timeout
            response = self.read_response(timeout=0.5)
            if response:
                #print(f"Truck says: {response}")
                # The ESP32 will send back "config_data,{...}"
                if response.startswith("config_item"):
                    try:
                        print(response)                        
                    except IndexError:
                        pass # Ignore malformed response
                
                if response.startswith("config_end"):
                    return
            else:
                # No data, just wait
                time.sleep(0.1)
        print("Did not receive config from truck within timeout.")

    def send_config(self, json_config):
        """Send a JSON config string."""
        self.send_command(f"config,{json_config}")

    def drive(self, speed, direction, angle):
        """Control speed, direction, and steering simultaneously."""
        timestamp = int(time.time() * 1000)
        print(f"{int(speed)},{int(direction)},{int(angle)},{timestamp}/r")
        self.send_command(f"{int(speed)},{int(direction)},{int(angle)}")
        

    def stop(self):
        """Stop the truck."""
        self.send_command("stop")

    def three_point_turn(self, turns=3):
        """
        Perform a K-turn maneuver suitable for a narrow road (300mm).
        The truck has a turning radius of 400mm, so a standard 3-point turn is not possible.
        This is a sequence of backward and forward movements to change direction.
        """
        print("Starting K-turn on real truck for narrow road...")
        
        # Distances and speeds for the maneuver, tuned for a 300mm wide road.
        BACKWARD_DISTANCE_MM = 100 
        FORWARD_DISTANCE_MM = 100
        STRAIGHTEN_DISTANCE_MM = 100
        TURN_SPEED_MM_S = 120


        for _ in range(turns):
            # 1. Steer sharply and reverse
            self.set_steering(-45)
            time.sleep(0.5)
            self.move_backward(BACKWARD_DISTANCE_MM, TURN_SPEED_MM_S)
            time.sleep(BACKWARD_DISTANCE_MM / TURN_SPEED_MM_S + 1.5)

            # 2. Steer sharply the other way and move forward
            self.set_steering(45)
            time.sleep(0.5)
            self.move_forward(FORWARD_DISTANCE_MM, TURN_SPEED_MM_S)
            time.sleep(FORWARD_DISTANCE_MM / TURN_SPEED_MM_S + 1.5)

        # 3. Straighten out and move forward
        self.set_steering(0)
        time.sleep(0.5)
        self.move_forward(STRAIGHTEN_DISTANCE_MM, TURN_SPEED_MM_S)
        time.sleep(STRAIGHTEN_DISTANCE_MM / TURN_SPEED_MM_S + 1.5)
        
        self.stop()
        print("K-turn complete.")

    def close(self):
        if self.serial and self.serial.is_open:
            self.serial.close()
            print("Serial connection closed.")

class AutonomousCarSimulation:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        pygame.display.set_caption("Autonomous Car Navigation")
        self.clock = pygame.time.Clock()
        self.car = Car(WINDOW_WIDTH // 4, WINDOW_HEIGHT // 2)
        self.font = pygame.font.SysFont("Segoe UI", 16)
        self.running = True
        self.track_points = []  # Stored as (x_mm, y_mm)
        self.track_defined = False
        self.following_track = False
        self.destination_reached = False
        self.current_track_index = 0
        self.use_absolute_obstacles = True  # True for obstacles_mm, False for obstacles_abs
        
        # PID controller for steering
        self.pid_kp = 0.45   # Proportional gain
        self.pid_ki = 0.05  # Integral gain
        self.pid_kd = 0.1   # Derivative gain

        self.reset_pid()
        
        # Physical constraints
        self.max_steering_rate = math.radians(180)  # Max steering rate in rad/s
        self.max_acceleration = mm_to_px(50)  # Max acceleration in px/s²
        self.max_deceleration = mm_to_px(50)  # Max deceleration in px/s²
        self.current_steering_angle = 0.0
        self.current_velocity = 0.0
        
        # Local position
        self.car_position = (px_to_mm(self.car.x), px_to_mm(self.car.y)) # Stored as (x_mm, y_mm)
        self.car_angle = self.car.angle
        # Server position (for display)
        self.server_car_position = (0, 0)
        self.server_car_angle = 0
        self.obstacles_abs_mm = []  # from 'obstacles_mm'
        self.obstacles_rel_polar = []  # from 'obstacles_abs'
        self.fetch_thread = threading.Thread(target=self.fetch_location_loop, daemon=True)
        self.fetch_thread.start()
        self.use_server_for_autodriving = False
        self.awaiting_turn_completion = False  # New flag to track turn completion
        self.awaiting_truck_turn_completion = False # For real truck

        # Real truck control
        self.use_real_truck = False
        self.truck_controller = TruckController()
        self.reconnect_thread = threading.Thread(target=self.reconnect_loop, daemon=True)
        self.reconnect_thread.start()

        # Watch for new routes
        self.route_watcher_thread = threading.Thread(target=self.watch_for_new_route, daemon=True)
        self.route_watcher_thread.start()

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

    def reconnect_loop(self):
        """Periodically try to reconnect to the truck controller."""
        while self.running:
            if self.use_real_truck and not self.truck_controller.is_connected():
                print("Attempting to reconnect to truck...")
                self.truck_controller.connect()
            time.sleep(3)  # Wait 3 seconds between reconnection attempts

    def fetch_location_loop(self):
        while self.running:
            start_time = time.time()
            try:
                resp = requests.get(LOCATION_SERVER, timeout=0.15)
                if resp.ok:
                    data = resp.json()
                    # New structure from server:
                    # { 'position_mm': [x, y], 'orientation': deg, 'obstacles_mm': [{'x': mm, 'y': mm}, ...], ... }
                    
                    # Fetch server position for display purposes
                    pos_mm = data.get('position_mm')                    
                    if pos_mm and len(pos_mm) == 2:
                        # Add offset of 50mm to both x and y
                        self.server_car_position = (pos_mm[0] + OFFSET_X, pos_mm[1] + OFFSET_Y)
                    
                    orientation_deg = data.get('orientation')
                    if orientation_deg is not None:
                        # Convert server angle (degrees, -180 to 180, clockwise) to radians, offset by 90deg
                        # Pygame uses 0deg pointing right, increasing counterclockwise
                        # So, to convert: invert sign (clockwise to counterclockwise), add 90deg offset
                        self.server_car_angle = math.radians(orientation_deg) #math.radians(-orientation_deg - 90)

                    # Fetch both types of obstacle data
                    obstacles_data = data.get('obstacles_mm', [])
                    self.obstacles_abs_mm = [(obs[0] + OFFSET_X, obs[1] + OFFSET_Y) for obs in obstacles_data]
                    self.obstacles_rel_polar = data.get('obstacles_abs', [])
            except Exception:
                pass
            end_time = time.time()
            # print(f"fetch_location_loop executed in {end_time - start_time:.4f} seconds")
            pygame.time.wait(100)

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.MOUSEBUTTONDOWN and not self.track_defined:
                pos_px = event.pos
                pos_mm = (px_to_mm(pos_px[0]), px_to_mm(pos_px[1]))
                self.track_points.append(pos_mm)
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_RETURN and len(self.track_points) > 0:
                    self.track_defined = True
                    self.following_track = True
                    self.destination_reached = False
                    self.current_track_index = 0
                    self.reset_pid()
                elif event.key == pygame.K_c:
                    self.track_points = []
                    self.track_defined = False
                    self.following_track = False
                    self.destination_reached = False
                    self.current_track_index = 0
                    self.car.velocity = 0
                    self.reset_pid()
                elif event.key == pygame.K_o:
                    self.use_absolute_obstacles = not self.use_absolute_obstacles
                elif event.key == pygame.K_p:
                    self.use_server_for_autodriving = not self.use_server_for_autodriving
                elif event.key == pygame.K_t:
                    self.use_real_truck = not self.use_real_truck
                    if self.use_real_truck and self.truck_controller is None:
                        print("Cannot use real truck, controller not initialized.")
                        self.use_real_truck = False
                    else:
                        print(f"Real truck mode: {'ON' if self.use_real_truck else 'OFF'}")
                elif event.key == pygame.K_i:
                    self.input_waypoints_manually()
                elif event.key == pygame.K_k:
                    self.take_over_new_route()

    def watch_for_new_route(self):
        """Monitors the route file for changes and prompts for takeover."""
        last_timestamp = 0
        while self.running:
            try:
                with open("current_route.json", "r") as f:
                    data = json.load(f)
                if data.get("ready") and data.get("timestamp") > last_timestamp:
                    print("\n[New Route] New route found in current_route.json.")
                    last_timestamp = data.get("timestamp")
                    self.take_over_new_route(data)
            except (FileNotFoundError, json.JSONDecodeError):
                pass  # Ignore if file doesn't exist or is empty
            time.sleep(2)

    def take_over_new_route(self, route_data=None):
        """Prompts the user to take over the new route and starts the truck."""
        if route_data is None:
            try:
                with open("current_route.json", "r") as f:
                    route_data = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                print("Could not load new route from file.")
                return

        route = route_data.get("route")
        if not route:
            print("No route found in the file.")
            return

        print(f"A new route with {len(route)} waypoints is available.")
        #take_over = input("Do you want to take over this route and start the truck? (y/n): ").strip().lower()
        take_over = 'y'
        if take_over == 'y':
            print("Taking over new route...")
            self.track_points = route
            self.track_defined = True
            self.following_track = True
            self.destination_reached = False
            self.current_track_index = 0
            self.reset_pid()
            # Ensure the truck is in the correct mode
            # if not self.use_real_truck:
            #     self.use_real_truck = True
            #     print("Switched to real truck mode.")
            print("New route started.")
        else:
            print("Route takeover declined.")

    def reset_pid(self):
        """Reset PID controller state"""
        self.pid_integral = 0.0
        self.pid_previous_error = 0.0

    def update_car_from_server(self):
        self.car.x, self.car.y = mm_to_px(self.server_car_position[0]), mm_to_px(self.server_car_position[1])
        self.car.angle = self.server_car_angle

    def is_point_behind_car(self, point_mm, car_x_mm, car_y_mm, car_angle):
        """Check if a point is behind the car using dot product"""
        # Vector from car to point
        dx = point_mm[0] - car_x_mm
        dy = point_mm[1] - car_y_mm
        
        # Car's forward direction
        forward_x = math.cos(car_angle)
        forward_y = math.sin(car_angle)
        
        # Dot product: positive means in front, negative means behind
        dot_product = dx * forward_x + dy * forward_y
        return dot_product < 0

    def drive_to_destination(self):
        if not self.track_defined or not self.following_track or self.destination_reached:
            return

        if self.current_track_index >= len(self.track_points):
            self.car.velocity = 0
            self.destination_reached = True
            self.following_track = False
            return

        # If waiting for turn completion, check if turn is done
        if self.awaiting_turn_completion:
            if not self.car.is_in_turn_sequence:
                # Turn completed, reset flag and continue
                self.awaiting_turn_completion = False
                self.reset_pid()
            return
        
        if self.awaiting_truck_turn_completion:
            return # Wait for truck turn to complete

        target_mm = self.track_points[self.current_track_index]
        if self.use_server_for_autodriving or self.use_real_truck:
            car_x_mm, car_y_mm = self.server_car_position
            car_angle = self.server_car_angle
        else:
            car_x_mm, car_y_mm = self.car_position
            car_angle = self.car.angle

        # Check if starting point (first track point) is behind on first iteration
        if self.current_track_index == 0 and not self.awaiting_turn_completion:
            if self.is_point_behind_car(target_mm, car_x_mm, car_y_mm, car_angle):
                if self.use_real_truck and self.truck_controller:
                    
                    def turn_thread():
                        self.awaiting_truck_turn_completion = True
                        self.truck_controller.three_point_turn()
                        self.awaiting_truck_turn_completion = False
                    
                    threading.Thread(target=turn_thread).start()
                    return

                # Starting point is behind, perform 3-point turn
                target_heading = math.degrees(car_angle) + 180
                self.car.three_point_turn(target_heading)
                self.awaiting_turn_completion = True
                return

        dest_x_mm, dest_y_mm = target_mm
        dx_mm = dest_x_mm - car_x_mm
        dy_mm = dest_y_mm - car_y_mm
        distance_mm = math.hypot(dx_mm, dy_mm)
        
        # distance threshold in mm (10px * 2.5mm/px = 25mm)
        if distance_mm < DISTANCE_THRESHOLD_MM:
            self.current_track_index += 1
            if self.current_track_index >= len(self.track_points):
                self.car.velocity = 0
                self.destination_reached = True
                self.following_track = False
                if self.use_real_truck and self.truck_controller:
                    self.truck_controller.stop()
            else:
                self.reset_pid()
            return
            
        target_angle = math.atan2(dy_mm, dx_mm)
        angle_diff = (target_angle - car_angle + math.pi) % (2 * math.pi) - math.pi
        
        # PID steering control
        error = angle_diff
        self.pid_integral += error
        self.pid_integral = max(min(self.pid_integral, 2.0), -2.0)  # Anti-windup
        derivative = error - self.pid_previous_error
        self.pid_previous_error = error
        
        pid_output = (self.pid_kp * error + 
                      self.pid_ki * self.pid_integral + 
                      self.pid_kd * derivative)
        
        # Get obstacle avoidance steering adjustment
        avoidance_steering = self.avoid_obstacles()
        
        # Combine track-following and obstacle-avoidance steering
        desired_steering = pid_output + avoidance_steering
        
        # Clamp steering to reasonable max angle
        max_steering = MAX_STEERING_ANGLE
        desired_steering = max(-max_steering, min(max_steering, desired_steering))
        
        # If using the real truck, send commands
        if self.use_real_truck and self.truck_controller:
            # Convert steering angle (radians) to the truck's expected format (degrees)
            # The truck's `set_steering` expects an angle where 0 is center.
            # Our simulation uses radians, so we convert to degrees.
            # The truck's steering might have a different range, so this might need calibration.
            # Let's assume for now that the truck's `set_steering` takes degrees from -90 to 90.
            steering_degrees = math.degrees(desired_steering)

            # Map velocity to a 0-100 range for the truck's motor
            # This is a simple mapping and might need to be adjusted based on truck performance
            speed_percent = (self.current_velocity / mm_to_px(120)) * 100
            #speed_percent = (self.current_velocity / mm_to_px(120)) * 100
            speed_percent = max(0, min(100, speed_percent))
            

            # The truck controller's `drive` method is better for continuous control
            self.truck_controller.drive(speed_percent, 1, steering_degrees) # direction 1 = forward
        else:
            # Apply steering rate limit (physical constraint) for simulation
            dt = 1.0 / 60.0  # Assuming 60 FPS
            max_steering_delta = self.max_steering_rate * dt
            steering_angle = max(self.current_steering_angle - max_steering_delta,
                                min(self.current_steering_angle + max_steering_delta, desired_steering))
            self.current_steering_angle = steering_angle
            self.car.steering_angle = steering_angle
            
            # Target velocity based on distance
            desired_velocity = max(mm_to_px(80), min(mm_to_px(120), mm_to_px(distance_mm) / 2))
            
            # Apply acceleration/deceleration limits (physical constraint)
            if desired_velocity > self.current_velocity:
                max_velocity_delta = self.max_acceleration * dt
                target_velocity = min(self.current_velocity + max_velocity_delta, desired_velocity)
            else:
                max_velocity_delta = self.max_deceleration * dt
                target_velocity = max(self.current_velocity - max_velocity_delta, desired_velocity)
            
            self.current_velocity = target_velocity
            self.car.velocity = target_velocity

    def avoid_obstacles(self):
        """
        Checks for obstacles and returns a steering adjustment to avoid them.
        Returns a steering adjustment angle (in radians).
        """
        avoidance_steering = 0.0
        # Use relative polar coordinates for obstacle avoidance
        # self.obstacles_rel_polar is a list of (distance_mm, angle_deg)
        
        # Define the danger zone
        danger_distance_mm = 150
        danger_angle_deg = 60

        # Find the closest obstacle in the danger zone
        closest_obstacle_dist = float('inf')
        closest_obstacle_angle_deg = 0

        # Determine which set of obstacles to use
        obstacles_to_check = self.obstacles_rel_polar if not self.use_absolute_obstacles else []
        if self.use_absolute_obstacles:
            car_x_mm, car_y_mm = self.car_position
            car_angle_rad = self.car_angle
            for obs_x, obs_y in self.obstacles_abs_mm:
                dx = obs_x - car_x_mm
                dy = obs_y - car_y_mm
                dist = math.hypot(dx, dy)
                
                # Angle of obstacle relative to world
                obs_angle_rad = math.atan2(dy, dx)
                
                # Angle of obstacle relative to car's heading
                relative_angle_rad = (obs_angle_rad - car_angle_rad + math.pi) % (2 * math.pi) - math.pi
                relative_angle_deg = math.degrees(relative_angle_rad)
                
                obstacles_to_check.append((dist, relative_angle_deg))

        for distance_mm, angle_deg in obstacles_to_check:
            if distance_mm < danger_distance_mm and abs(angle_deg) < danger_angle_deg:
                if distance_mm < closest_obstacle_dist:
                    closest_obstacle_dist = distance_mm
                    closest_obstacle_angle_deg = angle_deg

        if closest_obstacle_dist != float('inf'):
            # Obstacle detected in danger zone.
            # Steer away from it.
            # If obstacle is on the right (positive angle), steer left (negative steering).
            # If obstacle is on the left (negative angle), steer right (positive steering).
            
            # The closer the obstacle, the stronger the avoidance.
            avoidance_strength = (danger_distance_mm - closest_obstacle_dist) / danger_distance_mm
            
            # The more central the obstacle, the stronger the avoidance.
            # avoidance_strength *= (danger_angle_deg - abs(closest_obstacle_angle_deg)) / danger_angle_deg

            # Steer away from the obstacle
            if closest_obstacle_angle_deg > 0: # Obstacle is on the right
                avoidance_steering = -MAX_STEERING_ANGLE * avoidance_strength
            else: # Obstacle is on the left or straight ahead
                avoidance_steering = MAX_STEERING_ANGLE * avoidance_strength
        
        return avoidance_steering

    def draw(self):
        self.screen.blit(self.background, (0, 0))
        # Draw track points and line
        for pt_mm in self.track_points:
            pt_px = (int(mm_to_px(pt_mm[0])), int(mm_to_px(pt_mm[1])))
            pygame.draw.circle(self.screen, (0, 0, 255), pt_px, 8)
        if len(self.track_points) > 1:
            track_px = [(int(mm_to_px(p[0])), int(mm_to_px(p[1]))) for p in self.track_points]
            pygame.draw.lines(self.screen, (255, 255, 0), False, track_px, 4)
        # Draw detected objects
        if self.use_absolute_obstacles:
            # Use absolute mm coordinates
            for obj in self.obstacles_abs_mm:
                if isinstance(obj, (list, tuple)) and len(obj) == 2:
                    ox_px, oy_px = int(mm_to_px(obj[0])), int(mm_to_px(obj[1]))
                    pygame.draw.circle(self.screen, (255, 0, 0), (ox_px, oy_px), 2)
        else:
            # Use relative polar coordinates
            for obj in self.obstacles_rel_polar:
                if isinstance(obj, (list, tuple)) and len(obj) == 2:
                    distance_mm, angle_deg = obj
                    
                    # Convert relative polar coordinates to absolute cartesian coordinates
                    car_x_mm, car_y_mm = self.car_position
                    car_angle_rad = self.car_angle
                    relative_angle_rad = math.radians(angle_deg)
                    absolute_angle_rad = car_angle_rad + relative_angle_rad
                    
                    obstacle_x_mm = car_x_mm + distance_mm * math.cos(absolute_angle_rad)
                    obstacle_y_mm = car_y_mm + distance_mm * math.sin(absolute_angle_rad)
                    
                    ox_px, oy_px = int(mm_to_px(obstacle_x_mm)), int(mm_to_px(obstacle_y_mm))
                    pygame.draw.circle(self.screen, (255, 0, 0), (ox_px, oy_px), 4)
        # Draw car
        # self.car.draw(self.screen)

        # Info
        track_info = [(round(p[0], 1), round(p[1], 1)) for p in self.track_points]
        obstacle_mode = "Absolute (mm)" if self.use_absolute_obstacles else "Relative (dist, deg)"
        autodrive_mode = "Server" if self.use_server_for_autodriving else "Local"
        truck_mode = "Real Truck" if self.use_real_truck else "Simulation"
        
        com_status = "Connected" if self.truck_controller.is_connected() else "Disconnected"
        com_color = (0, 255, 0) if self.truck_controller.is_connected() else (255, 0, 0)

        info = [
            f"COM Port: {self.truck_controller.port} - {com_status}",
            f"Local Pos: ({self.car_position[0]:.1f}, {self.car_position[1]:.1f}) mm",
            f"Server Pos: ({self.server_car_position[0]:.1f}, {self.server_car_position[1]:.1f}) mm",
            f"Local Angle: {math.degrees(self.car.angle):.1f}°",
            f"Server Angle: {math.degrees(self.server_car_angle):.1f}°",
            f"Obstacle Mode: {obstacle_mode} (Press O to toggle)",
            f"Autodrive Mode: {autodrive_mode} (Press P to toggle)",
            f"Control Mode: {truck_mode} (Press T to toggle)",
            f"Track (mm): {track_info}",
            "Click to add points, ENTER to start, C to clear",
            "Press K to take over new route from file"
        ]
        if self.destination_reached:
            info.append("Destination reached!")
        y = 175
        for i, line in enumerate(info):
            if i == 0: # COM Port status line
                surf = self.font.render(line, True, com_color)
            else:
                surf = self.font.render(line, True, (255, 0, 0))
            self.screen.blit(surf, (20, y))
            y += 20

        # Draw car
        self.car.draw(self.screen)

        pygame.display.flip()

    def input_waypoints_manually(self):
        """Allows the user to input waypoints via the console."""
        if self.track_defined:
            print("Track is already defined. Clear the current track (press 'c') before adding new points.")
            return

        try:
            points_str = input("Enter waypoints in the format (x1, y1), (x2, y2): ")
            # Use regex to find all (x, y) pairs
            waypoint_pairs = re.findall(r'\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)', points_str)
            
            if not waypoint_pairs:
                print("Invalid input. No valid waypoint pairs found. Please use the format (x, y).")
                return

            for x_str, y_str in waypoint_pairs:
                x_mm = float(x_str)
                y_mm = float(y_str)
                self.track_points.append((x_mm, y_mm))
            
            print(f"Added {len(waypoint_pairs)} waypoints.")

            # Start moving
            self.track_defined = True
            self.following_track = True
            self.destination_reached = False
            self.current_track_index = 0
            self.reset_pid()

        except ValueError:
            print("Invalid input. Please ensure coordinates are numbers.")
        except Exception as e:
            print(f"An error occurred: {e}")

    def run(self):
        while self.running:
            dt = self.clock.tick(60) / 1000.0
            self.handle_events()
            
            if self.following_track:
                self.drive_to_destination()
            
            if self.use_real_truck:
                self.update_car_from_server()
            else:
                self.car.update(dt)
            
            # Update car_position from the car object for display purposes
            self.car_position = (px_to_mm(self.car.x), px_to_mm(self.car.y))
            self.car_angle = self.car.angle

            self.draw()
        
        if self.truck_controller:
            self.truck_controller.close()
        pygame.quit()

def test_truck_controller():
    """Provides a simple command-line interface to test the TruckController."""
    try:
        controller = TruckController()
    except IOError as e:
        print(f"Failed to initialize TruckController: {e}")
        return

    if not controller.is_connected():
        print("Could not connect to truck. Please check the connection and COM port.")
        # Ask to retry
        retry = input("Retry connection? (y/n): ").lower()
        if retry == 'y':
            controller.connect()
            if not controller.is_connected():
                print("Retry failed. Exiting.")
                return
        else:
            return

    print("\n--- Truck Controller Test ---")
    print("Commands:")
    print("  f <dist> <speed> - Move forward (e.g., f 100 80)")
    print("  b <dist> <speed> - Move backward (e.g., b 100 80)")
    print("  l <angle>        - Steer left (e.g., l 30)")
    print("  r <angle>        - Steer right (e.g., r 30)")
    print("  s                - Stop")
    print("  t                - Perform K-turn")
    print("  pid <kp> <ki> <kd> - Set PID parameters (e.g., pid 0.45 0.05 0.1)")
    print("  config <json>    - Send JSON config string (e.g., config {\"kp\":0.5})")
    print("  get_config       - Request current config from the truck")
    print("  q                - Quit")
    print("---------------------------")

    current_steering = 0

    while True:
        cmd_input = input("Enter command: ").strip().lower().split()
        if not cmd_input:
            continue

        cmd = cmd_input[0]

        if cmd == 'q':
            controller.stop()
            controller.close()
            break
        elif cmd == 'f':
            try:
                dist = int(cmd_input[1]) if len(cmd_input) > 1 else 200
                speed = int(cmd_input[2]) if len(cmd_input) > 2 else 100
                print(f"Moving forward by {dist}mm at {speed}mm/s")
                controller.move_forward(dist, speed)
            except (IndexError, ValueError):
                print("Invalid format. Use: f <distance_mm> <speed_mm_s>")
        elif cmd == 'b':
            try:
                dist = int(cmd_input[1]) if len(cmd_input) > 1 else 200
                speed = int(cmd_input[2]) if len(cmd_input) > 2 else 100
                print(f"Moving backward by {dist}mm at {speed}mm/s")
                controller.move_backward(dist, speed)
            except (IndexError, ValueError):
                print("Invalid format. Use: b <distance_mm> <speed_mm_s>")
        elif cmd == 'l':
            try:
                angle = int(cmd_input[1]) if len(cmd_input) > 1 else 30
                current_steering = -angle
                print(f"Setting steering to {current_steering} degrees")
                controller.set_steering(current_steering)
            except (IndexError, ValueError):
                print("Invalid format. Use: l <angle>")
        elif cmd == 'r':
            try:
                angle = int(cmd_input[1]) if len(cmd_input) > 1 else 30
                current_steering = angle
                print(f"Setting steering to {current_steering} degrees")
                controller.set_steering(current_steering)
            except (IndexError, ValueError):
                print("Invalid format. Use: r <angle>")
        elif cmd == 's':
            print("Stopping truck.")
            controller.stop()
        elif cmd == 't':
            print("Performing K-turn.")
            try:
                if len(cmd_input) > 1:
                    turns = int(cmd_input[1])
                    controller.three_point_turn(turns)
                else:
                    controller.three_point_turn()
            except (IndexError, ValueError):
                print("Invalid format. Use: t <turns>")
        elif cmd == 'pid':
            try:
                kp = float(cmd_input[1])
                ki = float(cmd_input[2])
                kd = float(cmd_input[3])
                print(f"Setting PID to Kp={kp}, Ki={ki}, Kd={kd}")
                controller.set_pid(kp, ki, kd)
            except (IndexError, ValueError):
                print("Invalid format. Use: pid <kp> <ki> <kd>")
        elif cmd == 'config':
            try:
                json_config = " ".join(cmd_input[1:])
                print(f"Sending config: {json_config}")
                controller.send_config(json_config)
            except IndexError:
                print("Invalid format. Use: config <json_string>")
        elif cmd == 'get_config':
            controller.get_config()
        else:
            print("Unknown command.")

if __name__ == "__main__":
    mode = input("Run simulation (s) or test truck controller (t)? ").lower()
    if mode == 't':
        test_truck_controller()
    else:
        AutonomousCarSimulation().run()