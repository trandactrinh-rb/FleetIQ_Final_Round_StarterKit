import requests

BASE_URL_CAR = "http://localhost:8080"
BASE_URL_PACKAGE = "http://localhost:5000"

def get_truck_data(truck_id):
    """Fetches truck data from the server."""
    try:
        response = requests.get(f"{BASE_URL_CAR}/car/{truck_id}")
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"Error fetching truck data: {e}")
        return None

def get_packages():
    """Fetches package data from the server."""
    try:
        response = requests.get(f"{BASE_URL_PACKAGE}/packages")
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"Error fetching packages: {e}")
        return None

def pickup_package(package_id, truck_id, truck_coord):
    """Sends a pickup request to the server."""
    try:
        payload = {
            "package_id": package_id,
            "truck_id": truck_id,
            "truck_coord": [float(c) for c in truck_coord]
        }
        print(f"Sending POST to /pickup with body: {payload}")
        response = requests.post(f"{BASE_URL_PACKAGE}/pickup", json=payload)
        response.raise_for_status()
        return response.status_code == 200
    except requests.exceptions.RequestException as e:
        print(f"Error picking up package: {e}")
        if e.response is not None:
            print(f"Status Code: {e.response.status_code}")
            print(f"Response: {e.response.text}")
        return False

def deliver_package(package_id, truck_id, truck_coord):
    """Sends a deliver request to the server."""
    try:
        payload = {
            "package_id": package_id,
            "truck_id": truck_id,
            "truck_coord": [float(c) for c in truck_coord]
        }
        print(f"Sending POST to /deliver with body: {payload}")
        response = requests.post(f"{BASE_URL_PACKAGE}/deliver", json=payload)
        response.raise_for_status()
        return response.status_code == 200
    except requests.exceptions.RequestException as e:
        print(f"Error delivering package: {e}")
        if e.response is not None:
            print(f"Status Code: {e.response.status_code}")
            print(f"Response: {e.response.text}")
        return False
