# Copilot Instructions for FleetIQ Hackathon 2025

## Project Overview

FleetIQ is a hackathon project simulating autonomous warehouse logistics. The system controls multiple delivery vehicles (up to 2 cars) to efficiently pick up packages from a central hub and deliver them to specified destinations. The architecture involves a Socket.IO client-server communication model where the client implements routing and package management algorithms.

## Architecture & Data Flow

### Key Components
- **`FleetIQ_Sample_Code_Round1.py`** - Main client application controlling car behavior
- **`game_coordinator/clientApi.py`** - Socket.IO client wrapper for server communication
- **`game_coordinator/models.py`** - Data classes for `CarState` and `Package` objects
- **Server** - Runs on `localhost:8080` (or competition IP) and manages the simulation environment

### Request-Response Pattern
The client uses async request-response via Socket.IO events:
1. Client emits event (e.g., `car_data`, `get_assign_car`, `package_updated`)
2. Server processes and sends response event with same name
3. `LocalizationAPIClient` stores response in `response_data` dict and signals `response_event`
4. Blocking calls wait for `response_event.wait(timeout)` and extract from dict

### Critical Data Structures
- **`CarState`**: Contains position (in both pixels and mm), route list, `numOwnedPackages`, control command, and timestamp
- **`Package`**: Has `position_start` (list of 4 pickup spots around hub), `position_end` (delivery destination), `status` (0=available, 1=owned, 2=delivered)
- **Streets/Points Graph**: Road network as list of street segments; must convert to weighted graph for Dijkstra's algorithm

## Essential Workflows

### Connection & Initialization (Must Do First)
```python
# Every session follows this sequence:
client = LocalizationAPIClient(serverHost, 8080)
client.connect(userName, password)
# Wait for server status == 1
while not client.get_server_status():
    time.sleep(0.1)
car_1_id, car_2_id = client.get_assign_car()
success, streets, points = client.get_road_information()
```

### Main Control Loop Pattern (Timing Critical)
- Loop every ~1 second (see sleep intervals in sample code)
- Call `get_car_state()` with 5-second timeout to fetch current car position/state
- Call `get_package_list()` every 2 loops (not every iteration - expensive operation)
- Call `get_teams_information()` every 3 loops for scoring
- **Critical**: Add `time.sleep(0.1)` between consecutive API calls to avoid overwhelming Socket.IO

### Package Pickup Algorithm
1. Check if car is within tolerance distance (36mm) of hub pickup position: `Package_List['1']["position_start"][0]`
2. If yes and `numOwnedPackages < 3`: find nearest available package (status==0) and call `request_pickup_package()`
3. Store package IDs in local list (e.g., `car_1_nearest_Package`) to exclude from future searches
4. Track target destinations in parallel list (e.g., `car_1_target_destination`)
5. Verify success by re-querying car state and confirming `numOwnedPackages` incremented

### Package Delivery Algorithm
1. When car has packages (`numOwnedPackages > 0`), build weighted graph from streets and points
2. Use `calculate_optimal_route(graph, start_node, end_node)` to compute shortest path via Dijkstra
3. **Important**: Convert car's mm position to nearest road node, handle edge cases where destination doesn't align with nodes
4. Call `update_car_route(car_id, route_list, userName, password)` - route must be list of coordinate tuples
5. Monitor delivery completion: when `numOwnedPackages` decreases, delivery succeeded; pop first destination and recalculate route

### Coordination Pattern for 2 Cars
- Maintain separate state for each car: `car_1_Request_Pickup_Package_Flg`, `car_1_target_destination`, `car_1_nearest_Package`
- Mirror logic for `car_2_*` variables
- Process both cars in same loop iteration (recommended within ~1-second window)

## Project-Specific Patterns

### Distance Calculations
- Use `calculateDistance(pos1, pos2)` for Euclidean distance between coordinate tuples
- Position in mm (e.g., `car_state.position_mm`) for hub tolerance comparisons; use 36mm as threshold
- Convert to tuple: `car_pos = (car_1_state.position_mm[0], car_1_state.position_mm[1])`

### Route Graph Construction
Build graph every delivery cycle (not once globally) to handle dynamic roads:
```python
graph = {p: [] for p in valid_points}
for street in streets:
    start_pt, end_pt = tuple(street["start"]), tuple(street["end"])
    if start_pt in valid_points and end_pt in valid_points:
        length = math.hypot(end_pt[0] - start_pt[0], end_pt[1] - start_pt[1])
        graph[start_pt].append((end_pt, length))
        graph[end_pt].append((start_pt, length))  # Bidirectional
```

### Package Status Tracking
- Maintain local counters (`car_1_num_owned_package`) that mirror server's `numOwnedPackages`
- Always verify pickup/delivery success by re-querying car state (don't trust only local tracking)
- Handle edge case: server state differs from local; resync and retry

### State Machine Pattern
Sample uses explicit flags per car:
- `car_X_Request_Pickup_Package_Flg` - in pickup mode
- `car_X_Request_Calculate_Route_Flg` - should compute next route
- `car_X_target_destination` - list of delivery coordinates for current package batch

## Configuration & Environment

### Required Setup
- Python 3.7+
- Install: `pip install -r game_coordinator/requirements.txt`
- Key dependencies: `python-socketio`, `numpy`, `requests`, `opencv-python`, `Flask` (server dependencies)

### Configuration Variables
Always at top of `FleetIQ_Sample_Code_Round1.py`:
- `serverHost`: `"localhost"` for local testing, change to competition IP on competition day
- `userName`: Team identifier (e.g., "Team_BTC")
- `password`: Team authentication password

### Common Issues
- **Timeout errors**: Ensure server is running (`python localization_server.py` or equivalent)
- **Socket.IO connection fails**: Verify firewall, check server IP/port, add `time.sleep(0.1)` between API calls
- **Routes not updating**: Verify route format is list of coordinate tuples `[(x, y), ...]`, not node IDs
- **Package not picked up**: Check hub distance tolerance (36mm), verify package status==0, confirm car is idle

## Integration Points

### External Communication
- **Server API**: All requests via `LocalizationAPIClient` Socket.IO wrapper
- **Real-time events**: Can define `client.on_car_updated`, `client.on_route_changed` callbacks (see `API_Readme.md`)
- **Scoring**: Fetched via `get_teams_information()` - based on packages delivered and travel distance

### Coordinate Systems
- **Pixels**: Used in some internal states (position)
- **Millimeters (mm)**: Used for car control and decision logic (`position_mm`, tolerance checks)
- **Map graph nodes**: Used for route calculation; convert mm coordinates to nearest node

## Files to Reference When Extending

| File | Purpose | When to Edit |
|------|---------|---|
| `FleetIQ_Sample_Code_Round1.py` | Main client logic | Implement package selection and delivery algorithms |
| `game_coordinator/clientApi.py` | Socket.IO wrapper | Add new event handlers, modify timeout logic |
| `game_coordinator/models.py` | Data classes | Add fields to `CarState` or `Package` if server expands |
| `game_coordinator/API_Readme.md` | API documentation | Reference for available Socket.IO methods |

## Performance Considerations

- **Loop frequency**: Target 1 Hz (1 second per iteration) - more frequent loops risk overwhelming server
- **Package list queries**: Every 2-3 loops only (expensive operation)
- **Route recalculation**: Only when needed (flag-based triggering), not every loop
- **Graph construction**: Build fresh each delivery cycle to handle road changes
- **Dijkstra complexity**: O((V+E)log V) where V = points, E = streets - acceptable for ~100 nodes
