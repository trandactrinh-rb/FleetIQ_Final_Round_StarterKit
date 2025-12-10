# Delivery Planner and Truck Simulation

This project is a simulation of an autonomous delivery truck system. It includes a delivery planner that assigns packages to a truck, a route planner that calculates the shortest path, and a truck simulation that can be controlled manually or driven autonomously.

## Features

*   **Delivery Planning (`delivery_planner.py`)**:
    *   Fetches available packages from an API.
    *   Selects the most optimal package based on the truck's current location.
    *   Calculates the shortest route to the package pickup location and then to the destination using a GeoJSON map.
    *   Exports the calculated route to `current_route.json` for the autopilot to use.

*   **Truck Simulation (`truck_simulation.py`)**:
    *   A Pygame-based visual simulation of a truck.
    *   Displays the truck with an ArUco marker (ID=11).
    *   Manual controls for driving the truck.
    *   Can execute predefined movements like moving a specific distance or performing a 3-point turn.

*   **Vehicle Autopilot (`vehicle_autopilot.py`)**:
    *   Reads the route from `current_route.json`.
    *   Autonomously drives the simulated truck along the planned route.
    *   Includes PID control for steering and basic obstacle avoidance.
    *   Can connect to and control a real truck via a serial connection.
    *   Fetches real-time position and obstacle data from a local server.

## File Structure

```
.
├── city_image_280x260.png
├── city_map_280x260.geojson
├── current_route.json
├── delivery_planner.py
├── README.md
├── truck_simulation.py
├── vehicle_autopilot.py
└── planner/
    ├── api_client.py
    ├── package_selector.py
    ├── requirements.txt
    └── route_planner.py
```

## Installation

1.  Install the required Python packages from the `planner/requirements.txt` file:
    ```bash
    pip install -r planner/requirements.txt
    ```

## How to Run

The system is composed of several parts that can be run together.

1.  **Run the Delivery Planner**:
    This script will continuously look for packages and plan routes.
    ```bash
    python delivery_planner.py
    ```

2.  **Run the Vehicle Autopilot and Simulation**:
    This will open a Pygame window showing the truck simulation. It will automatically read the `current_route.json` file created by the delivery planner and start driving the truck.
    ```bash
    python vehicle_autopilot.py
    ```
    In the simulation window, you can:
    *   Press `T` to toggle between controlling the simulation and a real truck.
    *   Press `K` to manually trigger a takeover of a new route from `current_route.json`.

3.  **Run the Manual Truck Simulation**:
    If you want to just drive the truck around manually without the planner or autopilot.
    ```bash
    python truck_simulation.py
    ```

## Controls (`truck_simulation.py`)

| Key | Action |
|-----|--------|
| **W** or **↑** | Accelerate forward |
| **S** or **↓** | Reverse |
| **A** or **←** | Steer left |
| **D** or **→** | Steer right |
| **SPACE** | Brake |
| **F** | Move forward 100mm |
| **B** | Move backward 100mm |
| **T** | Perform a 3-point turn |
| **ESC** | Exit simulation |
