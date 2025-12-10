# Indoor Localization API Documentation

This document provides details on the HTTP API for the Indoor Localization System.

## Endpoints

The API server provides the following endpoints to monitor the state of cars in the system.

### 1. Get Single Car State

-   **URL:** `/car/<car_id>`
-   **Method:** `GET`
-   **Description:** Retrieves the current state of a specific car identified by its ID.
-   **URL Parameters:**
    -   `car_id` (integer, required): The unique identifier for the car.
-   **Success Response (200 OK):**
    -   **Content:** A JSON object representing the car's state.
        -   `id` (integer): The unique identifier for the car.
        -   `position_mm` (array of integers): The `[x, y]` coordinates of the car in millimeters.
        -   `orientation` (float): The orientation of the car in degrees.
        -   `timestamp` (float): The Unix timestamp of when the state was captured.
        -   `speed_mm_per_s` (integer): The speed of the car in millimeters per second.
        -   `obstacles_mm` (array of arrays of integers): A list of `[x, y]` coordinates for detected obstacles in millimeters.
    -   **Example:**
        ```json
        {
            "id": 11,
            "position_mm": [120, 250],
            "orientation": 90.0,
            "timestamp": 1678886400.0,
            "speed_mm_per_s": 50,
            "obstacles_mm": [
                [150, 260],
                [152, 261]
            ]
        }
        ```
-   **Error Response (404 Not Found):**
    -   **Content:** `Car not found`

### 2. Get All Car States

-   **URL:** `/cars`
-   **Method:** `GET`
-   **Description:** Retrieves the states of all detected cars.
-   **Success Response (200 OK):**
    -   **Content:** A JSON object containing a dictionary of all car states, the timestamp of the request, and the total count of cars.
    -   **Example:**
        ```json
        {
            "cars": {
                "1": {
                    "id": 11,
                    "position_mm": [120, 250],
                    "orientation": 90.0,
                    "timestamp": 1678886400.0,
                    "speed_mm_per_s": 50,
                    "obstacles_mm": []
                },
                "2": {
                    "id": 12,
                    "position_mm": [150, 260],
                    "orientation": 95.0,
                    "timestamp": 1678886400.0,
                    "speed_mm_per_s": 55,
                    "obstacles_mm": []
                }
            },
            "timestamp": 1678886410.0,
            "count": 2
        }
        ```

## Cross-Origin Resource Sharing (CORS)

The API supports Cross-Origin Resource Sharing (CORS) for `GET` and `OPTIONS` requests from any origin (`*`). This allows web applications from different domains to access the API. The following headers are supported:
-   `Access-Control-Allow-Origin: *`
-   `Access-Control-Allow-Methods: GET, OPTIONS`
-   `Access-Control-Allow-Headers: Content-Type`
