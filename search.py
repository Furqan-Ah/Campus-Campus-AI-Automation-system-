import math

COORDINATES = {
    "Main_Gate": (0, 4), "Parking": (2, 4), "Admin_Block": (3, 5),
    "Student_Services": (6, 5), "Exam_Hall": (8, 5), "Seminar_Room": (10, 4),
    "Library": (6, 2), "AI_Lab": (9, 2), "Science_Block": (7, 1),
    "Cafeteria": (4, 1), "Hostel": (2, 0), "Medical_Center": (1, 1),
    "Bus_Stop": (0, 1),
}

ROADS = [
    ("Main_Gate", "Admin_Block", 4), ("Main_Gate", "Parking", 2),
    ("Main_Gate", "Bus_Stop", 1), ("Main_Gate", "Hostel", 5),
    ("Parking", "Bus_Stop", 2), ("Parking", "Science_Block", 3),
    ("Admin_Block", "Student_Services", 1), ("Admin_Block", "Exam_Hall", 2),
    ("Student_Services", "Library", 2), ("Exam_Hall", "Seminar_Room", 1),
    ("Exam_Hall", "Science_Block", 3), ("Seminar_Room", "Science_Block", 2),
    ("Library", "AI_Lab", 3), ("Library", "Cafeteria", 2),
    ("AI_Lab", "Science_Block", 1), ("Cafeteria", "Science_Block", 3),
    ("Cafeteria", "Hostel", 2), ("Hostel", "Medical_Center", 3),
    ("Medical_Center", "Bus_Stop", 2),
]

HEURISTIC_FACTOR = 0.3


def build_graph(weighted):
    graph = {name: [] for name in COORDINATES}
    for place_a, place_b, cost in ROADS:
        road_cost = cost if weighted else 1
        graph[place_a].append((place_b, road_cost))
        graph[place_b].append((place_a, road_cost))
    return graph


WEIGHTED_GRAPH = build_graph(True)
UNWEIGHTED_GRAPH = build_graph(False)


def check_locations(source, destination):
    for place in (source, destination):
        if place not in COORDINATES:
            raise ValueError("Unknown location: '" + str(place) + "'")
    if source == destination:
        raise ValueError("Source and destination are the same location.")


def heuristic(place, destination):
    x1, y1 = COORDINATES[place]
    x2, y2 = COORDINATES[destination]
    return HEURISTIC_FACTOR * math.hypot(x1 - x2, y1 - y2)


def bfs(source, destination):
    check_locations(source, destination)
    queue = [[source]]
    visited = {source}
    while queue:
        path = queue.pop(0)
        current = path[-1]
        if current == destination:
            return path, len(path) - 1
        for neighbour, _ in UNWEIGHTED_GRAPH[current]:
            if neighbour not in visited:
                visited.add(neighbour)
                queue.append(path + [neighbour])
    return None, None


def best_cost_search(source, destination, use_heuristic):
    check_locations(source, destination)
    start_priority = heuristic(source, destination) if use_heuristic else 0
    frontier = [(start_priority, 0, [source])]
    best_cost = {source: 0}
    while frontier:
        best_item = min(frontier)
        frontier.remove(best_item)
        _, cost_so_far, path = best_item
        current = path[-1]
        if current == destination:
            return path, cost_so_far
        if cost_so_far > best_cost.get(current, float("inf")):
            continue
        for neighbour, road_cost in WEIGHTED_GRAPH[current]:
            new_cost = cost_so_far + road_cost
            if new_cost < best_cost.get(neighbour, float("inf")):
                best_cost[neighbour] = new_cost
                extra = heuristic(neighbour, destination) if use_heuristic else 0
                frontier.append((new_cost + extra, new_cost, path + [neighbour]))
    return None, None


def ucs(source, destination):
    return best_cost_search(source, destination, False)


def a_star(source, destination):
    return best_cost_search(source, destination, True)


def find_route(source, destination, weighted=True, has_heuristic=True):
    if not weighted:
        return bfs(source, destination)
    if has_heuristic:
        return a_star(source, destination)
    return ucs(source, destination)


def test_a_star_vs_ucs():
    places = list(COORDINATES)
    mismatches = 0
    total = 0
    for source in places:
        for destination in places:
            if source != destination:
                total += 1
                if a_star(source, destination)[1] != ucs(source, destination)[1]:
                    mismatches += 1
    print("Pairs tested:", total, "| mismatches:", mismatches)


if __name__ == "__main__":
    print("BFS  Main_Gate -> AI_Lab :", bfs("Main_Gate", "AI_Lab"))
    print("UCS  Main_Gate -> AI_Lab :", ucs("Main_Gate", "AI_Lab"))
    print("A*   Main_Gate -> AI_Lab :", a_star("Main_Gate", "AI_Lab"))
    test_a_star_vs_ucs()
