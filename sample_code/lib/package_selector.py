from shapely.geometry import Point

def calculate_distance(coord1, coord2):
    """Calculates the Euclidean distance between two coordinates."""
    return Point(coord1).distance(Point(coord2))

def select_best_package(truck_position, packages):
    """
    Selects the best package to deliver based on cost and proximity to the truck.
    """
    waiting_packages = [p for p in packages if p['status'] == 'waiting']

    if not waiting_packages:
        return None

    # Sort packages by cost (descending) and then by distance (ascending)
    waiting_packages.sort(key=lambda p: (-p['cost'], calculate_distance(truck_position, p['pickup'])))

    return waiting_packages[0]

if __name__ == '__main__':
    # Example Usage
    truck_pos = (150.5, 200.3)
    packages_data = {
      "packages": [
        {
          "id": "PKG1",
          "cost": 8.75,
          "pickup": [2354.2, 1256.8],
          "destination": [3456.3, 9876.1],
          "current_coord": [2354.2, 1256.8],
          "truck_id": 0,
          "status": "waiting"
        },
        {
          "id": "PKG2",
          "cost": 6.25,
          "pickup": [1234.5, 5678.9],
          "destination": [8765.4, 4321.0],
          "current_coord": [2345.6, 6789.0],
          "truck_id": 1,
          "status": "being delivered"
        },
        {
          "id": "PKG3",
          "cost": 7.50,
          "pickup": [5432.1, 9876.5],
          "destination": [1234.5, 5678.9],
          "current_coord": [1234.5, 5678.9],
          "truck_id": 2,
          "status": "delivered"
        },
        {
          "id": "PKG4",
          "cost": 8.75,
          "pickup": [160, 210],
          "destination": [1234.5, 5678.9],
          "current_coord": [160, 210],
          "truck_id": 0,
          "status": "waiting"
        }
      ]
    }

    best_package = select_best_package(truck_pos, packages_data)
    if best_package:
        print(f"Best package to deliver: {best_package['id']}")
        print(f"Cost: {best_package['cost']}")
        print(f"Pickup Location: {best_package['pickup']}")
        print(f"Distance from truck: {calculate_distance(truck_pos, best_package['pickup'])}")
    else:
        print("No waiting packages available.")
