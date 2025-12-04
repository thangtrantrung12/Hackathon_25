#!/usr/bin/env python3
"""
Sample Code for Hackathon 2025 - Elimination Round
"""
import time
from game_coordinator.clientApi import LocalizationAPIClient
import math

# Server Configuration Area #
serverHost = "localhost"  # For testing you can keep as localhost since Server will be running on your local machine
                          # During competition day, you will need to change to the provided server IP address
####################################

# Team Information Definition Area #
userName = "Team_BTC" # Put your team name here
password = "123456789" # Any password you want. This is to prevent other team interfering with your cars.
####################################

# Global define #
Package_List = {}
####################################

def nearest_point(car_pos, points):
    """
    Finds and returns the point from a list that is nearest to the given car position.

    Args:
        car_pos (tuple): The (x, y) coordinates of the car's position.
        points (list of tuple): A list of (x, y) coordinates representing points to compare.

    Returns:
        tuple: The (x, y) coordinates of the nearest point to the car position.
    """
    sorted_points = sorted(points, key=lambda p: math.hypot(car_pos[0] - p[0], car_pos[1] - p[1]))
    return sorted_points[0]


def calculate_optimal_route(graph, start, end):
    """
    Finds the shortest path between two nodes in a weighted graph using Dijkstra's algorithm.
    Args:
        graph (dict): A dictionary representing the graph where keys are nodes and values are lists of tuples (neighbor, weight).
        start (hashable): The starting node.
        end (hashable): The target node.
    Returns:
        list: The shortest path from start to end as a list of nodes, or None if no path exists.
    """
    import heapq
    queue = [(0, start, [start])]
    visited = set()
    while queue:
        cost, node, path = heapq.heappop(queue)
        if node == end:
            return path
        if node in visited:
            continue
        visited.add(node)
        for neighbor, weight in graph[node]:
            if neighbor not in visited:
                heapq.heappush(queue, (cost + weight, neighbor, path + [neighbor]))

    return None


def calculateDistance(currentPos, Destination):
    """
    Calculates the Euclidean distance between the current position and the destination.

    Args:
        currentPos (tuple): A tuple (x, y) representing the current position.
        Destination (tuple): A tuple (x, y) representing the destination position.

    Returns:
        float: The Euclidean distance between currentPos and Destination.
    """
    car_x, car_y = currentPos
    dest_x, dest_y = Destination
    dx = dest_x - car_x
    dy = dest_y - car_y
    distance = math.hypot(dx, dy)
    return distance


def find_nearest_package(car_pos, package_list, current_own_packages):
    """
    Finds the nearest available package to the car's current position.
    DEPRECATED: Use select_package_cluster instead for better optimization.
    """
    nearest_package_id = None
    nearest_distance = float('inf')
    for package_id, package in package_list.items():
        if package["status"] == 0 and package_id not in current_own_packages:
            pos = package["position_end"]
            distance = math.hypot(car_pos[0] - pos[0], car_pos[1] - pos[1])
            if distance < nearest_distance:
                nearest_distance = distance
                nearest_package_id = package_id
    return nearest_package_id, nearest_distance


def select_package_cluster(car_pos, package_list, current_own_packages, num_to_pick=3, package_values=None):
    """
    Advanced package selection: balances delivery distance, monetary value, and destination clustering.
    Maximizes both packages delivered AND revenue earned.
    
    Args:
        car_pos: Current car position (mm)
        package_list: Dictionary of packages
        current_own_packages: Packages already owned
        num_to_pick: Max packages to pick
        package_values: Dictionary of package_id -> monetary_value (for revenue optimization)
        
    Returns:
        List of (package_id, efficiency_score) tuples sorted by efficiency
    """
    candidates = []
    
    # Get all available packages with their metrics
    for package_id, package in package_list.items():
        if package["status"] == 0 and package_id not in current_own_packages:
            pickup_pos = package["position_start"][0]
            delivery_pos = package["position_end"]
            
            # Calculate distance metrics
            pickup_dist = math.hypot(car_pos[0] - pickup_pos[0], car_pos[1] - pickup_pos[1])
            delivery_dist = math.hypot(delivery_pos[0] - pickup_pos[0], delivery_pos[1] - pickup_pos[1])
            total_distance = pickup_dist + delivery_dist
            
            # Get package value (default to 1 if not provided)
            value = package_values.get(package_id, 1.0) if package_values else 1.0
            
            # Efficiency score: value per unit distance (higher is better)
            # Add small penalty for long deliveries to avoid outliers
            if total_distance > 0:
                efficiency = value / (1.0 + total_distance * 0.001)  # Normalized efficiency
            else:
                efficiency = value
            
            candidates.append((package_id, efficiency, delivery_pos, total_distance, value))
    
    if not candidates:
        return []
    
    # Multi-objective optimization with clustering
    selected = []
    candidates.sort(key=lambda x: x[1], reverse=True)  # Sort by efficiency (highest first)
    
    delivery_destinations = []
    
    while len(selected) < num_to_pick and candidates:
        # Pick best efficiency candidate
        pkg_id, efficiency, delivery_pos, distance, value = candidates.pop(0)
        selected.append((pkg_id, efficiency))
        delivery_destinations.append(delivery_pos)
        
        # Reorder remaining candidates by a combination of:
        # 1. Efficiency score
        # 2. Clustering (proximity to already selected destinations)
        reranked = []
        for i, (cand_id, cand_eff, cand_delivery, cand_dist, cand_value) in enumerate(candidates):
            # Calculate average distance to selected destinations (clustering factor)
            if delivery_destinations:
                cluster_dist = min([math.hypot(cand_delivery[0] - d[0], cand_delivery[1] - d[1]) 
                                    for d in delivery_destinations])
                # Bonus for being close to other deliveries (reduces total travel)
                cluster_bonus = cand_value / (1.0 + cluster_dist * 0.0005)
            else:
                cluster_bonus = 0
            
            # Combined score: efficiency + clustering benefit
            combined_score = cand_eff + cluster_bonus * 0.3
            reranked.append((cand_id, combined_score, cand_delivery, cand_dist, cand_value, cand_eff))
        
        candidates = [(c[0], c[1], c[2], c[3], c[4]) for c in reranked]
        candidates.sort(key=lambda x: x[1], reverse=True)
    
    return selected


def calculate_delivery_sequence(destinations, valid_points):
    """
    Calculates optimal delivery sequence using nearest neighbor heuristic + 2-opt local search.
    This significantly reduces total route distance.
    
    Args:
        destinations (list): List of (x, y) delivery coordinates
        valid_points (list): List of valid road nodes
        
    Returns:
        list: Optimized list of destinations
    """
    if len(destinations) <= 1:
        return destinations
    
    # Step 1: Try nearest neighbor from each starting point
    best_sequence = None
    best_distance = float('inf')
    
    for start_idx in range(len(destinations)):
        sequence = nearest_neighbor_tsp(destinations, start_idx)
        distance = calculate_total_distance(sequence)
        if distance < best_distance:
            best_distance = distance
            best_sequence = sequence
    
    # Step 2: 2-opt local search improvement
    best_sequence = two_opt_improvement(best_sequence)
    
    return best_sequence


def nearest_neighbor_tsp(destinations, start_idx):
    """Nearest neighbor TSP heuristic starting from start_idx"""
    remaining = list(range(len(destinations)))
    remaining.remove(start_idx)
    current = start_idx
    sequence = [current]
    
    while remaining:
        nearest = min(remaining, 
                     key=lambda i: math.hypot(destinations[current][0] - destinations[i][0],
                                             destinations[current][1] - destinations[i][1]))
        sequence.append(nearest)
        remaining.remove(nearest)
        current = nearest
    
    return [destinations[i] for i in sequence]


def calculate_total_distance(sequence):
    """Calculate total distance of a delivery sequence"""
    if not sequence:
        return 0
    total = 0
    for i in range(len(sequence) - 1):
        total += math.hypot(sequence[i+1][0] - sequence[i][0], 
                           sequence[i+1][1] - sequence[i][1])
    return total


def two_opt_improvement(sequence):
    """
    2-opt local search: try reversing route segments to improve total distance.
    Can reduce distance by 10-20% compared to nearest neighbor alone.
    """
    improved = True
    best_sequence = sequence[:]
    best_distance = calculate_total_distance(best_sequence)
    
    max_iterations = 50
    iteration = 0
    
    while improved and iteration < max_iterations:
        improved = False
        iteration += 1
        
        for i in range(1, len(best_sequence) - 2):
            for j in range(i + 1, len(best_sequence)):
                if j - i == 1:
                    continue
                
                # Try reversing segment [i:j]
                new_sequence = best_sequence[:i] + best_sequence[i:j][::-1] + best_sequence[j:]
                new_distance = calculate_total_distance(new_sequence)
                
                if new_distance < best_distance:
                    best_sequence = new_sequence
                    best_distance = new_distance
                    improved = True
                    break
            
            if improved:
                break
    
    return best_sequence


def three_opt_step(sequence):
    """
    Single 3-opt move: more powerful than 2-opt but slower.
    Applied selectively for small sequences (3-5 packages) to improve solution.
    """
    if len(sequence) <= 3:
        return sequence
    
    best_sequence = sequence[:]
    best_distance = calculate_total_distance(best_sequence)
    
    # Only apply 3-opt to small sequences for performance
    if len(sequence) > 5:
        return best_sequence
    
    # Limited 3-opt: try a few random segment combinations
    import random
    n = len(sequence)
    attempts = 0
    max_attempts = 20
    
    while attempts < max_attempts:
        attempts += 1
        
        # Pick 3 random cut points
        i = random.randint(0, n - 5)
        j = random.randint(i + 2, n - 3)
        k = random.randint(j + 2, n - 1)
        
        # Try different 3-opt moves
        # This is a simplified version - full 3-opt has 7 possible rearrangements
        moves = [
            best_sequence[:i] + best_sequence[i:j][::-1] + best_sequence[j:k] + best_sequence[k:],
            best_sequence[:i] + best_sequence[j:k][::-1] + best_sequence[i:j] + best_sequence[k:],
        ]
        
        for new_sequence in moves:
            new_distance = calculate_total_distance(new_sequence)
            if new_distance < best_distance:
                best_sequence = new_sequence
                best_distance = new_distance
                break
    
    return best_sequence


def should_return_to_hub(car_pos, hub_pos, remaining_packages_near_car, 
                         avg_delivery_distance, car_capacity_used, car_capacity_max):
    """
    Smart decision-making for hub returns.
    Returns True if car should go back to hub, False if it should keep delivering.
    
    Factors considered:
    - Distance to hub vs remaining delivery distance
    - Number of deliveries left vs car capacity
    - Density of nearby packages
    
    Args:
        car_pos: Current car position
        hub_pos: Hub location (pickup point)
        remaining_packages_near_car: Number of packages close to current location
        avg_delivery_distance: Average distance to undelivered destinations
        car_capacity_used: Number of packages currently owned
        car_capacity_max: Maximum packages car can carry (3)
    """
    distance_to_hub = math.hypot(car_pos[0] - hub_pos[0], car_pos[1] - hub_pos[1])
    
    # If car is full, must return
    if car_capacity_used >= car_capacity_max:
        return True
    
    # If we have few packages and hub is close, return for more efficient pickup
    if car_capacity_used <= 1 and distance_to_hub < avg_delivery_distance * 0.5:
        # Check if there are more valuable packages at hub
        if remaining_packages_near_car == 0:
            return True
    
    # If avg delivery distance >> distance to hub, return to optimize
    if avg_delivery_distance > distance_to_hub * 3:
        return True
    
    return False


def estimate_delivery_distance(destinations, valid_points, streets):
    """
    Quickly estimate total delivery distance for a set of destinations.
    Uses simplified calculation (straight lines) for speed.
    """
    if not destinations or not valid_points:
        return float('inf')
    
    total = 0
    for i in range(len(destinations) - 1):
        total += math.hypot(destinations[i+1][0] - destinations[i][0],
                           destinations[i+1][1] - destinations[i][1])
    return total


def assign_packages_to_cars(all_packages, car_1_pos, car_2_pos, hub_pos, 
                            car_1_current_packages, car_2_current_packages,
                            max_per_car=3):
    """
    Intelligent load balancing: distributes available packages between two cars
    to minimize total travel distance and maximize package deliveries.
    
    Returns:
        (car_1_assignments, car_2_assignments) - lists of package IDs
    """
    available_packages = []
    
    for pkg_id, package in all_packages.items():
        if package["status"] == 0:  # Available
            if pkg_id not in car_1_current_packages and pkg_id not in car_2_current_packages:
                available_packages.append((pkg_id, package))
    
    if not available_packages:
        return [], []
    
    car_1_assignments = []
    car_2_assignments = []
    
    # Assign packages based on proximity to each car
    for pkg_id, package in available_packages:
        delivery_pos = package["position_end"]
        
        # Calculate distance from each car to delivery point
        dist_car1 = math.hypot(car_1_pos[0] - delivery_pos[0], car_1_pos[1] - delivery_pos[1])
        dist_car2 = math.hypot(car_2_pos[0] - delivery_pos[0], car_2_pos[1] - delivery_pos[1])
        
        # Assign to nearest car if it has capacity
        car_1_has_space = len(car_1_current_packages) + len(car_1_assignments) < max_per_car
        car_2_has_space = len(car_2_current_packages) + len(car_2_assignments) < max_per_car
        
        if car_1_has_space and car_2_has_space:
            if dist_car1 < dist_car2:
                car_1_assignments.append(pkg_id)
            else:
                car_2_assignments.append(pkg_id)
        elif car_1_has_space:
            car_1_assignments.append(pkg_id)
        elif car_2_has_space:
            car_2_assignments.append(pkg_id)
    
    return car_1_assignments, car_2_assignments



def main():
    """Main function to simulate a client connecting to the API server"""
    print("=== Localization API Client Simulation ===")

    # Create a client instance
    client = LocalizationAPIClient(server_host=serverHost, server_port=8080)

    # Try to connect to the server
    print("Attempting to connect to the localization server...")
    if not client.connect(userName, password):
        print("Failed to connect to the server. Make sure the server is running.")
        print("You can start the server by running the localization system.")
        return

    print("✓ Successfully connected to the server!")

    # Loop until Server finish initialization
    status = client.get_server_status()
    while not status:
        time.sleep(0.1) # Get Server status every 100ms
        status = client.get_server_status()

    # Get assign car
    Car_1_ID, Car_2_ID = client.get_assign_car()

    # Continuous monitoring loop
    print(f"\n=== Starting Continuous Monitoring for Car {Car_1_ID} and Car {Car_2_ID}===")
    print("Press Ctrl+C to stop monitoring...")

    # LOCAL VARIABLES
    loop_count = 0 # Number of execution loop

    getPackageData = False # Status of getting package data

    # Initial variable for Car 1 and Car 2 since we can control up to 2 cars at the same time
    car_1_nearest_Package = [99] # Intial nearest package ID
    car_2_nearest_Package = [99] # Intial nearest package ID

    car_1_Request_Pickup_Package_Flg = True # Flag to indicate request pick up package
    car_2_Request_Pickup_Package_Flg = True # Flag to indicate request pick up package

    car_1_Request_Calculate_Route_Flg = False # Flag to indicate request calculate route
    car_2_Request_Calculate_Route_Flg = False # Flag to indicate request calculate

    car_1_target_destination = [] # Initial target destination
    car_2_target_destination = [] # Initial target destination

    car_1_num_owned_package = 0 # Number of car 1 owned package
    car_2_num_owned_package = 0 # Number of car 2 owned package
    
    # Delivery tracking - prevent duplicate detection
    car_1_last_owned_count = 0
    car_2_last_owned_count = 0
    ####################################

    print("Try to get map data")
    # Server already handle GeoJSON data internally, so just get streets and points
    # or you can try to improve speed by using directly GeoJSON data provided locally to you
    time.sleep(0.1)
    success, streets, points = client.get_road_information()

    if success:
        print("✓ Get MAP information successful!")
    else:
        print("X Get MAP information failed")

    try:
        while True:
            loop_count += 1
            print(f"\n--- Loop {loop_count} at {time.strftime('%H:%M:%S')} ---")

            # Try to get Car State
            try:
                # Check if still connected before making request
                if not client.is_connected:
                    print("⚠ Client disconnected, attempting to reconnect...")
                    if not client.connect():
                        print("✗ Failed to reconnect")
                        continue
                # Request to get Car State information, timeout = 5 seconds
                time.sleep(0.1)
                car_1_state = client.get_car_state(Car_1_ID, timeout=5)
                time.sleep(0.1)
                car_2_state = client.get_car_state(Car_2_ID, timeout=5)

                # Print out Car information for debugging
                try:
                    print(f"---- CAR {Car_1_ID} INFORMATION ----")
                    print(f"Position in mm                      : {car_1_state.position_mm}")
                    print(f"Command                             : {car_1_state.control_command}")
                    print(f"Number of owned packages            : {car_1_state.numOwnedPackages}")
                except:
                    time.sleep(1)
                    continue
                try:
                    print(f"---- CAR {Car_2_ID} INFORMATION ----")
                    print(f"Position in mm                      : {car_2_state.position_mm}")
                    print(f"Command                             : {car_2_state.control_command}")
                    print(f"Number of owned packages            : {car_2_state.numOwnedPackages}")
                except:
                    time.sleep(1)
                    continue

                # Only if already get package data, start to process package handling
                if getPackageData:
                    # ============ CAR 1 LOGIC ============
                    if car_1_Request_Pickup_Package_Flg:
                        # Check whether Car is close enough to Hub
                        dest_x, dest_y = Package_List['1']["position_start"][0]
                        if car_1_state is not None:
                            distance = calculateDistance(car_1_state.position, (dest_x, dest_y))
                            if distance <= 36:  # Tolerance distance 36mm
                                # Smart cluster-based package selection
                                num_to_pick = 3 - car_1_num_owned_package
                                if num_to_pick > 0:
                                    selected_packages = select_package_cluster(car_1_state.position, Package_List, 
                                                                               car_1_nearest_Package, num_to_pick)
                                    for package_id, cost in selected_packages:
                                        time.sleep(0.1)
                                        if client.request_pickup_package(Car_1_ID, package_id, userName, password):
                                            pickup_location = Package_List[package_id]["position_start"][0]
                                            delivery_location = Package_List[package_id]["position_end"]
                                            car_1_nearest_Package.append(package_id)
                                            car_1_target_destination.append(delivery_location)
                                            car_1_num_owned_package += 1
                                            print(f"  📦 Package {package_id}: pickup at {pickup_location}, deliver to {delivery_location}")
                                        else:
                                            break

                                if car_1_num_owned_package >= 1:
                                    car_1_Request_Pickup_Package_Flg = False
                                    car_1_Request_Calculate_Route_Flg = True
                                    car_1_last_owned_count = car_1_num_owned_package  # Track pickup state
                            else:
                                # Car too far from hub, go there first
                                car_1_target_destination = [[dest_x, dest_y]]
                                car_1_Request_Calculate_Route_Flg = True

                    

                    # Check if delivery complete - track state changes
                    if car_1_state.numOwnedPackages < car_1_last_owned_count:
                        print(f"✓ Car {Car_1_ID} delivered a package ({car_1_last_owned_count} → {car_1_state.numOwnedPackages})")
                        car_1_num_owned_package = car_1_state.numOwnedPackages
                        car_1_last_owned_count = car_1_state.numOwnedPackages
                        
                        if car_1_target_destination:
                            delivered_loc = car_1_target_destination[0]
                            print(f"  📍 Delivered to: {delivered_loc}")
                            car_1_target_destination.pop(0)
                            print(f"  Remaining destinations: {len(car_1_target_destination)}")
                        
                        if len(car_1_target_destination) > 0:
                            print(f"  → Next destination: {car_1_target_destination[0]}")
                            car_1_Request_Calculate_Route_Flg = True
                        else:
                            print(f"  → All packages delivered, returning to pickup")
                            car_1_Request_Pickup_Package_Flg = True
                            car_1_Request_Calculate_Route_Flg = False
                            car_1_nearest_Package = [99]
                    else:
                        # Just update the last owned count to track state
                        car_1_last_owned_count = car_1_state.numOwnedPackages                    # Calculate and send route for Car 1
                    if car_1_Request_Calculate_Route_Flg and car_1_target_destination:
                        valid_points = [tuple(p) for p in points]
                        graph = {p: [] for p in valid_points}

                        for street in streets:
                            start_pt = tuple(street["start"])
                            end_pt = tuple(street["end"])
                            if start_pt in valid_points and end_pt in valid_points:
                                length = math.hypot(end_pt[0] - start_pt[0], end_pt[1] - start_pt[1])
                                graph[start_pt].append((end_pt, length))
                                graph[end_pt].append((start_pt, length))

                        # Optimize delivery sequence
                        if car_1_num_owned_package > 1:
                            car_1_target_destination = calculate_delivery_sequence(car_1_target_destination, valid_points)

                        car_pos = (car_1_state.position_mm[0], car_1_state.position_mm[1])
                        end_node = nearest_point(car_1_target_destination[0], valid_points)
                        start_node = nearest_point(car_pos, valid_points)
                        
                        print(f"📍 Car {Car_1_ID} routing:")
                        print(f"   Current pos: {car_pos}")
                        print(f"   Destination: {car_1_target_destination[0]}")
                        print(f"   Start node: {start_node}, End node: {end_node}")
                        
                        route_car_1 = calculate_optimal_route(graph, start_node, end_node)

                        if route_car_1 is not None:
                            pathLen = len(route_car_1)
                            if pathLen > 1:
                                lastNode = route_car_1[pathLen - 1]
                                if calculateDistance(route_car_1[pathLen - 2], car_1_target_destination[0]) > calculateDistance(route_car_1[pathLen - 2], lastNode):
                                    route_car_1.append(car_1_target_destination[0])
                                else:
                                    route_car_1[pathLen - 1] = car_1_target_destination[0]

                            if calculateDistance(start_node, route_car_1[1] if len(route_car_1) > 1 else route_car_1[0]) > calculateDistance(car_1_state.position, route_car_1[1] if len(route_car_1) > 1 else route_car_1[0]):
                                route_car_1[0] = (car_1_state.position[0], car_1_state.position[1])
                            
                            print(f"Route Car {Car_1_ID}: {len(route_car_1)} waypoints to deliver to {len(car_1_target_destination)} locations")
                            time.sleep(0.1)
                            success = client.update_car_route(Car_1_ID, route_car_1, userName, password, timeout=5.0)
                            if success:
                                print("✓ Route Car 1 updated!")
                                car_1_Request_Calculate_Route_Flg = False
                            else:
                                print("✗ Route Car 1 failed!")
                        else:
                            # No path exists to destination - skip it and try next
                            print(f"✗ No route found to destination {car_1_target_destination[0]} - skipping package")
                            if car_1_target_destination:
                                car_1_target_destination.pop(0)
                            
                            if len(car_1_target_destination) > 0:
                                print(f"  → Trying next destination")
                                car_1_Request_Calculate_Route_Flg = True  # Try next one
                            else:
                                print(f"  → All remaining packages unreachable, returning to pickup")
                                car_1_Request_Pickup_Package_Flg = True
                                car_1_Request_Calculate_Route_Flg = False
                                car_1_nearest_Package = [99]
                                car_1_last_owned_count = car_1_state.numOwnedPackages

                    # ============ CAR 2 LOGIC ============
                    if car_2_Request_Pickup_Package_Flg:
                        dest_x, dest_y = Package_List['1']["position_start"][0]
                        if car_2_state is not None:
                            distance = calculateDistance(car_2_state.position, (dest_x, dest_y))
                            if distance <= 36:
                                # Smart cluster-based package selection
                                num_to_pick = 3 - car_2_num_owned_package
                                if num_to_pick > 0:
                                    selected_packages = select_package_cluster(car_2_state.position, Package_List, 
                                                                               car_2_nearest_Package, num_to_pick)
                                    for package_id, cost in selected_packages:
                                        time.sleep(0.1)
                                        if client.request_pickup_package(Car_2_ID, package_id, userName, password):
                                            pickup_location = Package_List[package_id]["position_start"][0]
                                            delivery_location = Package_List[package_id]["position_end"]
                                            car_2_nearest_Package.append(package_id)
                                            car_2_target_destination.append(delivery_location)
                                            car_2_num_owned_package += 1
                                            print(f"  📦 Package {package_id}: pickup at {pickup_location}, deliver to {delivery_location}")
                                        else:
                                            break

                                if car_2_num_owned_package >= 1:
                                    car_2_Request_Pickup_Package_Flg = False
                                    car_2_Request_Calculate_Route_Flg = True
                                    car_2_last_owned_count = car_2_num_owned_package  # Track pickup state
                            else:
                                car_2_target_destination = [[dest_x, dest_y]]
                                car_2_Request_Calculate_Route_Flg = True

                    

                    # Check if delivery complete - track state changes
                    if car_2_state.numOwnedPackages < car_2_last_owned_count:
                        print(f"✓ Car {Car_2_ID} delivered a package ({car_2_last_owned_count} → {car_2_state.numOwnedPackages})")
                        car_2_num_owned_package = car_2_state.numOwnedPackages
                        car_2_last_owned_count = car_2_state.numOwnedPackages
                        
                        if car_2_target_destination:
                            delivered_loc = car_2_target_destination[0]
                            print(f"  📍 Delivered to: {delivered_loc}")
                            car_2_target_destination.pop(0)
                            print(f"  Remaining destinations: {len(car_2_target_destination)}")
                        
                        if len(car_2_target_destination) > 0:
                            print(f"  → Next destination: {car_2_target_destination[0]}")
                            car_2_Request_Calculate_Route_Flg = True
                        else:
                            print(f"  → All packages delivered, returning to pickup")
                            car_2_Request_Pickup_Package_Flg = True
                            car_2_Request_Calculate_Route_Flg = False
                            car_2_nearest_Package = [99]
                    else:
                        # Just update the last owned count to track state
                        car_2_last_owned_count = car_2_state.numOwnedPackages                    # Calculate and send route for Car 2
                    if car_2_Request_Calculate_Route_Flg and car_2_target_destination:
                        valid_points = [tuple(p) for p in points]
                        graph = {p: [] for p in valid_points}

                        for street in streets:
                            start_pt = tuple(street["start"])
                            end_pt = tuple(street["end"])
                            if start_pt in valid_points and end_pt in valid_points:
                                length = math.hypot(end_pt[0] - start_pt[0], end_pt[1] - start_pt[1])
                                graph[start_pt].append((end_pt, length))
                                graph[end_pt].append((start_pt, length))

                        # Optimize delivery sequence
                        if car_2_num_owned_package > 1:
                            car_2_target_destination = calculate_delivery_sequence(car_2_target_destination, valid_points)

                        car_pos = (car_2_state.position_mm[0], car_2_state.position_mm[1])
                        end_node = nearest_point(car_2_target_destination[0], valid_points)
                        start_node = nearest_point(car_pos, valid_points)
                        
                        print(f"📍 Car {Car_2_ID} routing:")
                        print(f"   Current pos: {car_pos}")
                        print(f"   Destination: {car_2_target_destination[0]}")
                        print(f"   Start node: {start_node}, End node: {end_node}")
                        
                        route_car_2 = calculate_optimal_route(graph, start_node, end_node)

                        if route_car_2 is not None:
                            pathLen = len(route_car_2)
                            if pathLen > 1:
                                lastNode = route_car_2[pathLen - 1]
                                if calculateDistance(route_car_2[pathLen - 2], car_2_target_destination[0]) > calculateDistance(route_car_2[pathLen - 2], lastNode):
                                    route_car_2.append(car_2_target_destination[0])
                                else:
                                    route_car_2[pathLen - 1] = car_2_target_destination[0]

                            if calculateDistance(start_node, route_car_2[1] if len(route_car_2) > 1 else route_car_2[0]) > calculateDistance(car_2_state.position, route_car_2[1] if len(route_car_2) > 1 else route_car_2[0]):
                                route_car_2[0] = (car_2_state.position[0], car_2_state.position[1])
                        else:
                            route_car_2 = [car_2_target_destination[0]]

                        if route_car_2 is not None:
                            pathLen = len(route_car_2)
                            if pathLen > 1:
                                lastNode = route_car_2[pathLen - 1]
                                if calculateDistance(route_car_2[pathLen - 2], car_2_target_destination[0]) > calculateDistance(route_car_2[pathLen - 2], lastNode):
                                    route_car_2.append(car_2_target_destination[0])
                                else:
                                    route_car_2[pathLen - 1] = car_2_target_destination[0]

                            if calculateDistance(start_node, route_car_2[1] if len(route_car_2) > 1 else route_car_2[0]) > calculateDistance(car_2_state.position, route_car_2[1] if len(route_car_2) > 1 else route_car_2[0]):
                                route_car_2[0] = (car_2_state.position[0], car_2_state.position[1])
                            
                            print(f"Route Car {Car_2_ID}: {len(route_car_2)} waypoints to deliver to {len(car_2_target_destination)} locations")
                            time.sleep(0.1)
                            success = client.update_car_route(Car_2_ID, route_car_2, userName, password, timeout=5.0)
                            if success:
                                print("✓ Route Car 2 updated!")
                                car_2_Request_Calculate_Route_Flg = False
                            else:
                                print("✗ Route Car 2 failed!")
                        else:
                            # No path exists to destination - skip it and try next
                            print(f"✗ No route found to destination {car_2_target_destination[0]} - skipping package")
                            if car_2_target_destination:
                                car_2_target_destination.pop(0)
                            
                            if len(car_2_target_destination) > 0:
                                print(f"  → Trying next destination")
                                car_2_Request_Calculate_Route_Flg = True  # Try next one
                            else:
                                print(f"  → All remaining packages unreachable, returning to pickup")
                                car_2_Request_Pickup_Package_Flg = True
                                car_2_Request_Calculate_Route_Flg = False
                                car_2_nearest_Package = [99]
                                car_2_last_owned_count = car_2_state.numOwnedPackages

            except Exception as e:
                print(f"✗ Error while getting car state: {e}")

            if loop_count % 2 == 0: # Get package list every 2 loops
                time.sleep(0.1)
                success, Package_List = client.get_package_list()
                # Calculate Distance from current Truck position to all packages

                # Print out package information to debug purpose
                # Be careful when printing too much information may slow down the loop
                # We have total 40 packages available
                '''print("PACKAGE INFORMATION")
                for package_id, package in Package_List.items():
                    print(f"Package ID : {package_id}")
                    print(f"Position Start : {package['position_start']}")
                    print(f"Position End : {package['position_end']}")
                    print(f"Ownwed by : {package['ownedBy']}")
                    print(f"Status : {package['status']}")'''
                # Only after get package information sucessfully, we will start to choose which package to pick up
                if success:
                    print("✓ Get Package List information successful!")
                    getPackageData = True
                else:
                    print("X Get Package List information failed!")
                    getPackageData = False

            if loop_count % 3 == 0: # Get team information every 3 loops
                time.sleep(0.1)
                success, team_info = client.get_teams_information()
                print("\n=== Team Information ===")
                if success:
                    for teamName in team_info:
                        info = team_info[teamName]
                        print(f"Team Name: {teamName}")
                        print(f"Score: {info['point']}")
                        print(f"Travel Distance: {info['travel_distance']}")

            print(f"\nSleeping for 1 seconds...")
            time.sleep(1)

    except KeyboardInterrupt:
        print(f"\n\n=== Monitoring stopped by user after {loop_count} loops ===")
    except Exception as e:
        print(f"\n✗ Unexpected error in monitoring loop: {e}")

    # Set up real-time callbacks for demonstration

    # Disconnect
    client.disconnect()
    print("\n=== Simulation Complete ===")

if __name__ == "__main__":
    # Check command line arguments
    main()