# Game Status and Score

This project provides a web-based user interface to test and visualize the state of a "Game Coordinator" API. It's designed to track packages, their delivery status, and the location of trucks in a simulated city environment.

## Features

The UI is divided into several key sections:

### 1. Map Visualization
- **Real-time Tracking**: Displays packages and trucks on a city map.
- **Status Indicators**: Packages are color-coded based on their status:
    - **Orange**: Waiting for pickup.
    - **Blue**: Being delivered.
    - **Green**: Delivered.
- **Route Lines**: Draws lines from a package's current location to its destination. The line color indicates the package status.
- **Destinations**: Marks the final destination for each package.
- **Auto-Refresh**: The map can be set to automatically refresh for a live view of the game state.

### 2. Package Management
- **Package List**: A detailed table shows all packages with their ID, status, cost, assigned truck, and coordinates (pickup, current, and destination).
- **Pickup Action**: Allows a user to assign a truck to pick up a "waiting" package. The form auto-fills with the package's pickup coordinates.
- **Deliver Action**: Allows a user to mark a package as "delivered". The form auto-fills with the package's destination coordinates and assigned truck.

### 3. Truck Locations
- A simple table displays the last known location and update time for each truck.

## API Interaction

The UI communicates with a local backend service running at `http://localhost:5000`. It makes requests to the following endpoints:

- `GET /packages`: Retrieves a list of all packages.
- `GET /trucks`: Retrieves the current location of all trucks.
- `POST /pickup`: Sends a request to assign a truck to a package for pickup.
- `POST /deliver`: Sends a request to deliver a package to its destination.

## How to use

1.  **Run the Backend Server**: Ensure the Game Coordinator API server is running locally and accessible at `http://localhost:5000`.
2.  **Open the UI with Live Server**:
    *   Make sure you have the [Live Server](https://marketplace.visualstudio.com/items?itemName=ritwickdey.LiveServer) extension installed in VS Code.
    *   Right-click on `game_status_n_score.html` in the VS Code Explorer.
    *   Select "Open with Live Server" from the context menu.
    *   This will open the page in your default browser and automatically reload it when you make changes.
3.  **Interact with the UI**: Use the buttons and forms to view and modify the game state.
