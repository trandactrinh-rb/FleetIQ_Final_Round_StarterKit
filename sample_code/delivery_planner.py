import time
import json
from lib.api_client import get_truck_data, get_packages, pickup_package, deliver_package
from lib.route_planner import RoutePlanner
from lib.package_selector import select_best_package, calculate_distance

TRUCK_ID = 11 # The ID of our truck
PICKUP_DISTANCE_THRESHOLD = 250 # in mm
DELIVERY_DISTANCE_THRESHOLD = 250 # in mm
AUTO_TAKEOVER_EXPORT = True
EXPORT_ROUTE_FILE = "current_route.json"

def print_status(truck_data, packages, state, current_package, current_route, action):
    """Prints a formatted status update."""
    print("\n" + "="*50)
    print(f"Timestamp: {time.ctime()}")
    if truck_data:
        print(f"Truck ID: {truck_data.get('id')}, Position: {truck_data.get('position_mm')}, Speed: {truck_data.get('speed_mm_per_s')} mm/s")
    print(f"Current State: {state}")
    
    if packages:
        waiting_packages = [p for p in packages if p.get('status') == 'waiting']
        print(f"Available Packages (waiting): {len(waiting_packages)} / {len(packages)}")

    if current_package:
        print(f"Current Package: {current_package.get('id')}, Status: {current_package.get('status')}")
        print(f"  - Pickup: {current_package.get('pickup')}")
        print(f"  - Destination: {current_package.get('destination')}")

    if current_route:
        # Print only the first 5 waypoints to keep the log clean
        print(f"Current Route (next 5): {current_route[:5]}")

    print(f"Action: {action}")
    print("="*50 + "\n")


def export_route(route, meta):
    try:
        payload = {
            "route": route,
            "meta": meta,
            "ready": True,
            "timestamp": time.time(),
        }
        with open(EXPORT_ROUTE_FILE, "w") as f:
            json.dump(payload, f)
        print(f"[route-export] Wrote {len(route)} waypoints to {EXPORT_ROUTE_FILE}")
    except Exception as e:
        print(f"[route-export] Failed to write route: {e}")


def main():
    """
    Main application loop for the auto-driving truck.
    """
    route_planner = RoutePlanner('city_map_280x260.geojson')
    if route_planner.graph.number_of_nodes() == 0:
        print("Graph is empty. Check the GeoJSON file. Exiting.")
        return

    state = "LOOKING_FOR_PACKAGE"
    current_package = None
    current_route = None
    packages = None

    while True:
        truck_data = get_truck_data(TRUCK_ID)
        if not truck_data:
            print("Could not fetch truck data. Retrying in 5 seconds...")
            time.sleep(5)
            continue

        truck_position = truck_data['position_mm']

        if state == "LOOKING_FOR_PACKAGE":
            action = "Fetching package list and selecting the best one."
            print_status(truck_data, packages, state, current_package, current_route, action)
            
            packages_data = get_packages()
            if not packages_data:
                print("Could not fetch package data. Retrying in 5 seconds...")
                time.sleep(5)
                continue
            
            packages = packages_data
            best_package = select_best_package(truck_position, packages)

            if best_package:
                current_package = best_package
                action = f"Found best package: {current_package['id']}. Calculating route to pickup."
                print_status(truck_data, packages, state, current_package, current_route, action)
                
                pickup_location = current_package['pickup']
                current_route = route_planner.find_shortest_path(truck_position, pickup_location)
                
                if current_route:
                    print(f"Route to pickup found: {current_route}")
                    if AUTO_TAKEOVER_EXPORT:
                        export_route(current_route, {
                            "phase": "pickup",
                            "truck_id": TRUCK_ID,
                            "package_id": current_package['id'],
                        })
                    state = "GOING_TO_PICKUP"
                else:
                    print("Could not find a route to the pickup location. Looking for another package.")
                    current_package = None # Reset and try again
            else:
                action = "No available packages. Waiting for 10 seconds."
                print_status(truck_data, packages, state, current_package, current_route, action)
                time.sleep(10)

        elif state == "GOING_TO_PICKUP":
            distance_to_pickup = calculate_distance(truck_position, current_package['pickup'])
            action = f"Moving to pickup location. Distance remaining: {distance_to_pickup:.2f}mm"
            print_status(truck_data, packages, state, current_package, current_route, action)

            if distance_to_pickup <= PICKUP_DISTANCE_THRESHOLD:
                action = "Arrived at pickup. Attempting to pickup package."
                print_status(truck_data, packages, state, current_package, current_route, action)

                if pickup_package(current_package['id'], TRUCK_ID, truck_position):
                    action = "Package picked up successfully. Calculating route to destination."
                    print_status(truck_data, packages, state, current_package, current_route, action)
                    
                    destination = current_package['destination']
                    current_route = route_planner.find_shortest_path(truck_position, destination)
                    
                    if current_route:
                        print(f"Route to destination found: {current_route}")
                        if AUTO_TAKEOVER_EXPORT:
                            export_route(current_route, {
                                "phase": "delivery",
                                "truck_id": TRUCK_ID,
                                "package_id": current_package['id'],
                            })
                        state = "GOING_TO_DESTINATION"
                    else:
                        print("Could not find a route to the destination. This is unexpected. Resetting.")
                        state = "LOOKING_FOR_PACKAGE"
                        current_package = None
                else:
                    print("Failed to pick up package (might be taken). Looking for a new one.")
                    state = "LOOKING_FOR_PACKAGE"
                    current_package = None
        
        elif state == "GOING_TO_DESTINATION":
            distance_to_destination = calculate_distance(truck_position, current_package['destination'])
            action = f"Moving to destination. Distance remaining: {distance_to_destination:.2f}mm"
            print_status(truck_data, packages, state, current_package, current_route, action)

            if distance_to_destination <= DELIVERY_DISTANCE_THRESHOLD:
                action = "Arrived at destination. Attempting to deliver package."
                print_status(truck_data, packages, state, current_package, current_route, action)

                if deliver_package(current_package['id'], TRUCK_ID, truck_position):
                    print("Package delivered successfully!")
                else:
                    print("Failed to deliver package.")
                
                state = "LOOKING_FOR_PACKAGE"
                current_package = None

        time.sleep(2)

if __name__ == "__main__":
    main()



