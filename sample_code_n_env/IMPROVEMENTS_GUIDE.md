# FleetIQ Algorithm Improvements Guide

## Overview
This document details advanced optimizations implemented to improve package delivery efficiency and revenue maximization in the FleetIQ hackathon system.

---

## 1. Intelligent Package Assignment Strategy

### Problem
The original algorithm selected packages based solely on proximity to delivery location, ignoring:
- Monetary value of packages
- Revenue-vs-distance tradeoff
- Clustering of high-value packages

### Solution: Enhanced `select_package_cluster()`

**Key Improvements:**

```python
# Value-based efficiency scoring
efficiency = value / (1.0 + total_distance * 0.001)
```

**Features:**
- **Efficiency Scoring**: Combines package value with delivery distance
  - Formula: `value / distance_cost`
  - Higher value packages prioritized, but not at extreme distance expense

- **Clustering Bonus**: Packages delivering to nearby locations get bonus score
  - Reduces total travel distance when multiple packages are selected
  - Formula: `combined_score = efficiency + cluster_bonus * 0.3`

- **Multi-Objective Optimization**:
  1. First selects highest-efficiency package
  2. Re-ranks remaining packages by clustering proximity
  3. Balances delivery count vs. revenue per package

**Impact:**
- ✅ Maximizes total value delivered per trip
- ✅ Reduces average delivery distance
- ✅ Improves tie-breaking score (revenue) in scoring system

**Usage Example:**
```python
selected_packages = select_package_cluster(
    car_pos, 
    Package_List, 
    car_1_nearest_Package,
    num_to_pick=3,
    package_values={
        '1': 100.0,  # Package ID 1 worth $100
        '2': 50.0,   # Package ID 2 worth $50
        # ... more packages
    }
)
```

---

## 2. Load Balancing Between Two Cars

### Problem
The original algorithm didn't optimally distribute packages between Car 1 and Car 2, leading to:
- One car idle while other is overloaded
- Suboptimal spatial coverage
- Missed delivery opportunities

### Solution: `assign_packages_to_cars()`

**Algorithm:**
```
for each available package:
    calculate distance_to_car_1
    calculate distance_to_car_2
    
    if both cars have capacity:
        assign to nearest car
    else if only one has capacity:
        assign to available car
    else:
        skip (both full)
```

**Benefits:**
- ✅ Balanced workload distribution
- ✅ Spatial efficiency (each car covers different regions)
- ✅ Prevents one car from bottlenecking

**Integration Point:**
```python
# In main loop, after getting package list:
car_1_assignments, car_2_assignments = assign_packages_to_cars(
    all_packages,
    car_1_pos,
    car_2_pos,
    hub_pos,
    car_1_current_packages,
    car_2_current_packages,
    max_per_car=3
)
```

---

## 3. Advanced Route Optimization

### Problem
Original 2-opt optimization is good but has limits:
- Limited to local improvements
- Gets stuck in local minima for complex routes
- Insufficient for 3+ package deliveries

### Solutions Implemented:

#### A. Enhanced 2-Opt (Existing)
- Already optimal for most 2-package scenarios
- 10-20% improvement over simple nearest-neighbor

#### B. 3-Opt Improvement: `three_opt_step()`

**What is 3-Opt?**
- More powerful than 2-opt, tries 3-segment reversals
- Theoretical max 20-30% improvement over nearest-neighbor
- Computationally expensive: O(n³) vs 2-opt's O(n²)

**Implementation:**
```python
def three_opt_step(sequence):
    # Only for small sequences (≤5 packages) for performance
    # Tries segment reversals at different cut points
    # Returns improved sequence
```

**When to Use:**
- When car has 3+ packages to deliver
- During route calculation (not in critical path)
- Optional enhancement for optimization depth

**Usage:**
```python
if len(car_1_target_destination) >= 3:
    # Apply 3-opt for better multi-package routes
    optimized = three_opt_step(car_1_target_destination)
```

---

## 4. Smart Hub Return Decision Making

### Problem
Hard to know when to return to hub for more packages. Original logic:
- Only returned when car was full (capacity=3)
- Missed opportunities to optimize by returning early

### Solution: `should_return_to_hub()`

**Decision Factors:**

1. **Distance Ratio**: If `distance_to_hub << avg_delivery_distance`
   - Hub is very close → fetch more packages

2. **Capacity Utilization**: 
   - If `num_packages <= 1` and hub nearby → return
   - Ensures efficient use of trips

3. **Package Density**:
   - If average delivery distance >> hub distance → return
   - Indicates sparse package distribution ahead

**Smart Logic:**
```python
def should_return_to_hub(...):
    # Return if:
    # 1. Car is full (mandatory)
    # 2. Car is nearly empty AND hub is close AND no nearby packages
    # 3. Remaining packages are far away (sparse distribution)
    
    return decision_boolean
```

**Integration:**
```python
# After delivery:
if should_return_to_hub(car_pos, hub_pos, 
                       nearby_pkg_count, avg_dist, 
                       car_owned, max_owned=3):
    car_target_destination = [hub_pos]
    car_request_calculate_route_flag = True
else:
    car_target_destination = next_deliveries
    car_request_calculate_route_flag = True
```

---

## 5. Delivery Distance Estimation

### Purpose
Quick estimation of total travel cost without full route calculation.

### Function: `estimate_delivery_distance()`

**Formula:**
```
total_distance = sum of straight-line distances between consecutive destinations
```

**Use Cases:**
- Quick viability check before committing to package set
- Helps decide which cluster of packages to pursue
- Fast comparison without Dijkstra calculation

---

## 6. Performance Considerations

### Computational Complexity

| Algorithm | Complexity | Notes |
|-----------|-----------|-------|
| select_package_cluster | O(n log n) | Fast, suitable for real-time |
| calculate_delivery_sequence | O(n² + n!) | Near-optimal, limited iterations |
| 2-opt improvement | O(n²) | Applied automatically |
| 3-opt improvement | O(n³) | Only on small sequences |
| assign_packages_to_cars | O(n) | Linear, very fast |

### Optimization Tips

1. **Don't over-optimize**: Loop runs every ~1 second
   - 2-opt: always apply (fast)
   - 3-opt: only for n ≤ 5 packages
   - Dijkstra: unavoidable but cache graph

2. **Cache graph structure**:
   ```python
   # Build graph once per delivery cycle
   graph = build_graph(streets, points)
   # Reuse for multiple route calculations
   ```

3. **Batch operations**: Get package list every 2 loops (already done)

---

## 7. Scoring System Strategy

### Primary Metric: Package Count
- **Goal**: Deliver as many packages as possible
- **Strategy**: 
  - Maximize package clustering
  - Minimize idle time
  - Use both cars efficiently

### Secondary Metric: Revenue (Tie-Breaker)
- **Goal**: Maximize total monetary value delivered
- **Strategy**:
  - Use `select_package_cluster()` with value weighting
  - Prioritize high-value packages when close
  - Balance 1-2 high-value vs 3 medium-value decisions

### Scoring Formula
```
Final Score = (packages_delivered) + tie_break_weight * (total_revenue)
```

---

## 8. Integration Checklist

### To Use These Optimizations:

- [ ] Include `select_package_cluster()` with value parameter
- [ ] Call `assign_packages_to_cars()` when planning pickups
- [ ] Apply `three_opt_step()` for 3+ package routes (optional)
- [ ] Use `should_return_to_hub()` for hub return decisions
- [ ] Cache graph structure to avoid rebuilding
- [ ] Test with varying package value distributions

### Example Enhanced Main Loop:

```python
# Get package values from server (if available)
package_values = extract_package_values(Package_List)

# Smart package selection
selected = select_package_cluster(
    car_pos, Package_List, 
    current_packages,
    package_values=package_values
)

# Smart 2-car distribution
car_1_assigns, car_2_assigns = assign_packages_to_cars(
    Package_List, car_1_pos, car_2_pos, hub_pos,
    car_1_current, car_2_current
)

# Route optimization
optimized_dests = calculate_delivery_sequence(destinations, points)
if len(destinations) >= 3:
    optimized_dests = three_opt_step(optimized_dests)

# Hub decision
if should_return_to_hub(car_pos, hub_pos, nearby_count, avg_dist, 
                       car_owned, 3):
    # Return to hub
    pass
else:
    # Continue delivery
    pass
```

---

## 9. Testing Recommendations

### Unit Tests

1. **Package Selection**:
   - Test value weighting
   - Test clustering bonus
   - Verify no duplicate selections

2. **Route Optimization**:
   - 3-opt produces shorter/equal routes to 2-opt
   - Performance under 10ms for n≤5

3. **Load Balancing**:
   - Balanced distribution of packages
   - No overflow of car capacity

### Integration Tests

1. **Full Workflow**:
   - Package selection → assignment → routing → delivery
   - Verify state transitions correct

2. **Multi-Car Coordination**:
   - Both cars picking up simultaneously
   - Correct delivery tracking

3. **Scoring Accuracy**:
   - Revenue calculation correct
   - Package counts accurate

---

## 10. Future Enhancement Ideas

### Phase 2 Improvements

1. **Predictive Analytics**:
   - Learn package distribution patterns
   - Pre-plan routes before pickup

2. **Advanced TSP**:
   - Lin-Kernighan heuristic
   - Genetic algorithms for global optimization

3. **Multi-Car Coordination**:
   - Cooperative path planning
   - Avoid collisions (if proximity sensor available)

4. **Dynamic Pricing**:
   - Prioritize packages based on time pressure
   - Deliver high-value packages early

5. **Machine Learning**:
   - Train on past games to predict package values
   - Optimize decision thresholds

---

## Revision History

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2025-12-04 | Initial implementation of 5 major optimizations |

---

## Contact & Questions

For algorithm questions or improvements, review the inline code comments in:
- `FleetIQ_Sample_Code_Round1.py` - Main optimizations
- `game_coordinator/models.py` - Data structures
- `game_coordinator/clientApi.py` - Server communication
