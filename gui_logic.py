"""
GUI helper logic for the Smart Campus AI Help Desk.

Everything in this file is plain Python (no Tkinter), so it can be unit-tested
on any machine. ui.py only draws widgets and calls the functions defined here.
"""
import colorsys
import json
import os
import re
import sys
import time
import unittest

import csp
import search

FOLDER = os.path.dirname(os.path.abspath(__file__))
WEIGHTS_FILE = os.path.join(FOLDER, "ann_weights.json")

# ---------------------------------------------------------------------------
# Colours (built with colour wheel theory)
#
#   Base hue      : violet, 252 degrees on the colour wheel. The dark backgrounds,
#                   cards, borders and text are all tints/shades of this one hue
#                   (monochromatic), so the screen feels calm and unified.
#   Accent colour : bright violet (same hue) for buttons and the active module.
#   Split-complementary highlights: the complement of 252 is 72 degrees; its two
#                   neighbours are gold (about 42) and lime (about 102). They pop
#                   against violet without the harshness of a pure complement.
#                   Gold = route / warnings, lime = success.
#   Extras        : coral-red (about 352) for errors, cyan (about 192) for info.
#   Group tiles   : six colours spaced exactly 60 degrees apart around the wheel.
# ---------------------------------------------------------------------------
BASE_HUE = 252


def hue_to_hex(hue, saturation, value):
    """
    Converts a colour-wheel position (hue 0-360 degrees, saturation and value
    0-1) into a '#rrggbb' string.
    """
    red, green, blue = colorsys.hsv_to_rgb((hue % 360) / 360, saturation, value)
    return "#%02x%02x%02x" % (round(red * 255), round(green * 255), round(blue * 255))


def get_hue(hex_color):
    """Returns the colour-wheel position (0-360 degrees) of a '#rrggbb' colour."""
    red, green, blue = (int(hex_color[index:index + 2], 16) / 255 for index in (1, 3, 5))
    return colorsys.rgb_to_hsv(red, green, blue)[0] * 360


def hue_distance(first_hue, second_hue):
    """Returns the shortest angle (0-180 degrees) between two hues on the wheel."""
    difference = abs(first_hue - second_hue) % 360
    return min(difference, 360 - difference)


def readable_text_color(background_hex):
    """
    Chooses white or dark text, whichever is easier to read on the given
    background colour (based on its perceived brightness).
    """
    red, green, blue = (int(background_hex[index:index + 2], 16) for index in (1, 3, 5))
    brightness = (0.299 * red + 0.587 * green + 0.114 * blue) / 255
    return "#1d1638" if brightness > 0.62 else "#ffffff"


COLORS = {
    "bg": "#120e24",
    "panel": "#1d1638",
    "card": "#2c2252",
    "card_hover": "#392e66",
    "border": "#504285",
    "text": "#f3f0ff",
    "muted": "#b1a7d6",
    "accent": "#7c5cff",
    "accent_hover": "#9980ff",
    "ok": "#82e657",
    "warn": "#ffc338",
    "bad": "#ff5c72",
    "bad_bg": "#4a1d3c",
    "bad_text": "#ffb3c0",
    "info": "#49d0f2",
    "route": "#ffc338",
}

PRIORITY_COLORS = {
    "Urgent": "#ff5c72",
    "High": "#ff9a4d",
    "Normal": "#49d0f2",
    "Low": "#82e657",
}

# Colour of each pipeline box for each state
NODE_STATE_COLORS = {
    "pending": "#504285",
    "active": "#7c5cff",
    "done": "#4cb83a",
    "skipped": "#2c2252",
    "failed": "#e0455c",
}

# ---------------------------------------------------------------------------
# Form description
# ---------------------------------------------------------------------------
REQUEST_TYPE_INFO = {
    "Navigation_Only": "Route guidance only (Search).",
    "Eligibility_Check": "Rule check only (Logic / KB).",
    "Booking_or_Scheduling": "Logic / KB check, then CSP slot and room.",
    "Urgent_Service_Request": "ANN priority, Logic / KB, then CSP.",
    "Full_Service_Request": "ANN, Logic / KB, CSP and Search together.",
}

FIELD_LABELS = {
    "user_name": "User name",
    "role": "Role",
    "request_type": "Request type",
    "severity": "Severity",
    "time_sensitivity": "Time sensitivity",
    "crowd_level": "Crowd level",
    "source": "Source",
    "destination": "Destination",
    "course": "Course",
    "group": "Group",
}

# Fields that the chosen request type actually uses (others are dimmed in the form).
ACTIVE_FIELDS = {
    "Navigation_Only": ["role", "source", "destination"],
    "Eligibility_Check": ["role", "user_name", "course"],
    "Booking_or_Scheduling": ["role", "user_name", "course", "group"],
    "Urgent_Service_Request": ["role", "user_name", "course", "severity",
                               "time_sensitivity", "crowd_level", "group"],
    "Full_Service_Request": ["role", "user_name", "course", "severity",
                             "time_sensitivity", "crowd_level", "source",
                             "destination", "group"],
}

KNOWN_USERS = ["Ali", "Sara", "Bilal", "Hamza", "DrKhan", "DrSana", "Nadia", "Zara"]
KNOWN_COURSES = ["AI", "Databases", "MachineLearning", "ProgrammingFundamentals"]

DEFAULT_VALUES = {
    "user_name": "",
    "role": "Student",
    "request_type": "Full_Service_Request",
    "severity": "3",
    "time_sensitivity": "3",
    "crowd_level": "3",
    "source": "Main_Gate",
    "destination": "AI_Lab",
    "course": "AI",
    "group": "G1",
}


def make_scenario(name, **changes):
    """
    Builds one demo scenario: a name plus a complete set of form values
    (the defaults with the given changes applied).
    """
    values = dict(DEFAULT_VALUES)
    values.update(changes)
    return {"name": name, "values": values}


SCENARIOS = [
    make_scenario("Full service - Ali needs the AI Lab", user_name="Ali",
                  role="Student", request_type="Full_Service_Request",
                  severity="4", time_sensitivity="4", crowd_level="3",
                  source="Main_Gate", destination="AI_Lab", course="AI", group="G3"),
    make_scenario("Rejected - Sara has not passed Programming Fundamentals",
                  user_name="Sara", role="Student",
                  request_type="Eligibility_Check", course="AI"),
    make_scenario("Navigation - Main Gate to AI Lab", user_name="",
                  role="Student", request_type="Navigation_Only",
                  source="Main_Gate", destination="AI_Lab"),
    make_scenario("Urgent - Bilal, severe and time critical", user_name="Bilal",
                  role="Student", request_type="Urgent_Service_Request",
                  severity="5", time_sensitivity="5", crowd_level="2",
                  course="AI", group="G1"),
    make_scenario("Booking - Dr Khan reserves a slot", user_name="DrKhan",
                  role="Instructor", request_type="Booking_or_Scheduling",
                  course="AI", group="G2"),
    make_scenario("Staff - Nadia books a slot for G5", user_name="Nadia",
                  role="Staff", request_type="Booking_or_Scheduling",
                  course="AI", group="G5"),
    make_scenario("Rejected - Zara is not in the knowledge base",
                  user_name="Zara", role="Student",
                  request_type="Full_Service_Request", severity="2",
                  time_sensitivity="2", crowd_level="1", source="Hostel",
                  destination="Library", course="AI", group="G4"),
    make_scenario("Navigation - Hostel to Seminar Room", user_name="",
                  role="Student", request_type="Navigation_Only",
                  source="Hostel", destination="Seminar_Room"),
]


def get_active_fields(request_type):
    """
    Returns the list of form fields used by this request type.
    Unknown or empty request types activate every field.
    """
    if request_type in ACTIVE_FIELDS:
        return list(ACTIVE_FIELDS[request_type])
    return list(FIELD_LABELS)


def field_from_error(message):
    """
    Works out which form field an error message is about, so the GUI can
    highlight it in red. Returns None when the message names no field.
    """
    text = str(message)
    patterns = [
        r"^Missing field: (\w+)",
        r"^Invalid (\w+):",
        r"^(severity|time_sensitivity|crowd_level) must",
    ]
    for pattern in patterns:
        found = re.match(pattern, text)
        if found:
            return found.group(1)
    if text.startswith("Source and destination are the same"):
        return "destination"
    if text.startswith("Unknown request type"):
        return "request_type"
    return None


# ---------------------------------------------------------------------------
# Pipeline strip
# ---------------------------------------------------------------------------
PIPELINE_NODES = [
    ("input", "Input &\nPreprocessing"),
    ("router", "Request\nRouter"),
    ("ann", "ANN\nPriority"),
    ("logic", "Logic /\nKnowledge Base"),
    ("csp", "CSP\nScheduler"),
    ("search", "Search &\nNavigation"),
    ("response", "Final\nResponse"),
]
OPTIONAL_NODES = ["ann", "logic", "csp", "search"]


def get_node_states(pipeline, executed, failed_at, input_failed=False):
    """
    Decides the final state of every pipeline box:
    done, skipped (not needed or never reached) or failed.
    """
    states = {}
    if input_failed:
        for node_name, _ in PIPELINE_NODES:
            states[node_name] = "skipped"
        states["input"] = "failed"
        return states

    states["input"] = "done"
    states["router"] = "done"
    for node_name in OPTIONAL_NODES:
        if node_name not in pipeline or node_name not in executed:
            states[node_name] = "skipped"
        elif node_name == failed_at:
            states[node_name] = "failed"
        else:
            states[node_name] = "done"
    states["response"] = "done"
    return states


def get_animation_order(executed, input_failed=False):
    """
    Returns the order in which pipeline boxes light up while a request runs.
    """
    if input_failed:
        return ["input"]
    return ["input", "router"] + list(executed) + ["response"]


def summarize_outcome(detail):
    """
    Gives a one-word outcome for the history table:
    Rejected (Logic / KB said no), No slot (CSP failed) or Completed.
    """
    failed_at = detail.get("failed_at")
    if failed_at == "logic":
        return "Rejected"
    if failed_at == "csp":
        return "No slot"
    return "Completed"


# ---------------------------------------------------------------------------
# Campus map helpers
# ---------------------------------------------------------------------------
def get_map_bounds():
    """
    Returns (min_x, min_y, max_x, max_y) of all campus locations.
    """
    xs = [point[0] for point in search.COORDINATES.values()]
    ys = [point[1] for point in search.COORDINATES.values()]
    return min(xs), min(ys), max(xs), max(ys)


def scale_point(point, width, height, margin):
    """
    Converts a campus coordinate into a pixel position on a canvas of the given
    size. The y axis is flipped because canvas y grows downwards.
    """
    min_x, min_y, max_x, max_y = get_map_bounds()
    usable_width = max(width - 2 * margin, 1)
    usable_height = max(height - 2 * margin, 1)
    pixel_x = margin + (point[0] - min_x) / (max_x - min_x) * usable_width
    pixel_y = height - margin - (point[1] - min_y) / (max_y - min_y) * usable_height
    return pixel_x, pixel_y


def find_location_at(pixel_x, pixel_y, width, height, margin, radius=22):
    """
    Returns the name of the campus location whose circle contains the clicked
    pixel, or None if the click missed every location.
    """
    best_name = None
    best_distance = radius
    for name, point in search.COORDINATES.items():
        node_x, node_y = scale_point(point, width, height, margin)
        distance = ((node_x - pixel_x) ** 2 + (node_y - pixel_y) ** 2) ** 0.5
        if distance <= best_distance:
            best_name = name
            best_distance = distance
    return best_name


def find_edge_bend(place_a, place_b, width, height, margin, clearance=22, bend=34):
    """
    Decides whether the road between two places must be drawn as a curve because
    another place lies on (or very near) the straight line. Returns the pixel
    position (x, y) the curve should pass through, or None for a straight road.
    """
    x1, y1 = scale_point(search.COORDINATES[place_a], width, height, margin)
    x2, y2 = scale_point(search.COORDINATES[place_b], width, height, margin)
    length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
    if length == 0:
        return None
    normal_x, normal_y = -(y2 - y1) / length, (x2 - x1) / length
    if normal_y > 0:                     # always bend upwards on the screen
        normal_x, normal_y = -normal_x, -normal_y
    for other, point in search.COORDINATES.items():
        if other in (place_a, place_b):
            continue
        px, py = scale_point(point, width, height, margin)
        along = ((px - x1) * (x2 - x1) + (py - y1) * (y2 - y1)) / (length ** 2)
        if along <= 0 or along >= 1:
            continue
        closest_x, closest_y = x1 + along * (x2 - x1), y1 + along * (y2 - y1)
        if ((px - closest_x) ** 2 + (py - closest_y) ** 2) ** 0.5 < clearance:
            return (x1 + x2) / 2 + normal_x * bend, (y1 + y2) / 2 + normal_y * bend
    return None


def route_edges(path):
    """
    Turns a route [A, B, C] into its list of road segments [(A, B), (B, C)].
    """
    if not path or len(path) < 2:
        return []
    return [(path[index], path[index + 1]) for index in range(len(path) - 1)]


def is_edge_on_route(place_a, place_b, path):
    """
    True when the road between the two places is part of the route
    (in either direction).
    """
    for first, second in route_edges(path):
        if (first, second) == (place_a, place_b) or (first, second) == (place_b, place_a):
            return True
    return False


# ---------------------------------------------------------------------------
# Schedule helpers
# ---------------------------------------------------------------------------
def build_schedule_grid(schedule):
    """
    Converts {group: (room, slot)} into {(room, slot): group} so the GUI can
    draw a room x slot timetable. Returns an empty dictionary if schedule is None.
    """
    grid = {}
    if not schedule:
        return grid
    for group, (room, slot) in schedule.items():
        grid[(room, slot)] = group
    return grid


def solve_with_slot_count(slot_count):
    """
    Solves the CSP using slots 1..slot_count. Returns the schedule or None when
    no conflict-free schedule exists with that many slots.
    """
    if slot_count < 1:
        raise ValueError("Slot count must be at least 1.")
    return csp.solve_schedule(list(range(1, slot_count + 1)))


# Six colours exactly 60 degrees apart on the colour wheel, one per group.
GROUP_COLORS = {
    group: hue_to_hex(BASE_HUE + 60 * index, 0.68, 0.95)
    for index, group in enumerate(["G1", "G2", "G3", "G4", "G5", "G6"])
}


def constraints_for_group(group):
    """
    Returns readable constraint lines that involve one group (for the
    click-a-group panel of the Schedule tab).
    """
    if group not in csp.GROUPS:
        raise ValueError("Unknown group: '" + str(group) + "'")
    lines = []
    for first, second in csp.NOT_EQUAL_PAIRS:
        if group == first:
            lines.append("Cannot share a slot with " + second)
        elif group == second:
            lines.append("Cannot share a slot with " + first)
    for earlier, later in csp.PRECEDENCE_PAIRS:
        if group == earlier:
            lines.append("Must be in an earlier slot than " + later)
        elif group == later:
            lines.append("Must be in a later slot than " + earlier)
    return lines


def describe_constraints():
    """
    Returns the CSP constraints as readable text lines for the Schedule tab.
    """
    lines = []
    for first, second in csp.NOT_EQUAL_PAIRS:
        lines.append(first + " and " + second + " cannot share a slot")
    for earlier, later in csp.PRECEDENCE_PAIRS:
        lines.append(earlier + " must be in an earlier slot than " + later)
    lines.append("At most " + str(len(csp.ROOMS)) + " groups per slot (one per room)")
    return lines


# ---------------------------------------------------------------------------
# Model info and test runner
# ---------------------------------------------------------------------------
def load_model_info():
    """
    Reads the saved ANN accuracy figures. Returns a dict with perceptron_test
    and mlp_test, or None if the weights file is missing or unreadable.
    """
    try:
        with open(WEIGHTS_FILE) as file:
            return json.load(file).get("accuracy")
    except (OSError, ValueError):
        return None


class CollectingResult(unittest.TestResult):
    """
    A unittest result object that stores one (name, status, detail) row per test,
    so the GUI can show the results in a table.
    """

    def __init__(self):
        super().__init__()
        self.rows = []

    def _name(self, test):
        """Returns a readable test name such as 'TestSearch.test_bfs'."""
        parts = test.id().split(".")
        return ".".join(parts[-2:])

    def addSuccess(self, test):
        super().addSuccess(test)
        self.rows.append((self._name(test), "passed", ""))

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.rows.append((self._name(test), "failed", str(err[1])))

    def addError(self, test, err):
        super().addError(test, err)
        self.rows.append((self._name(test), "error", repr(err[1])))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.rows.append((self._name(test), "skipped", reason))


def run_test_suite(module_name="test_smart_campus"):
    """
    Loads and runs the project's unit tests and returns a summary dictionary:
    rows (name, status, detail), passed, failed, total and seconds.
    If the test module cannot be imported, a single 'error' row is returned.
    """
    if FOLDER not in sys.path:
        sys.path.insert(0, FOLDER)
    started = time.time()
    result = CollectingResult()
    try:
        suite = unittest.defaultTestLoader.loadTestsFromName(module_name)
        suite.run(result)
    except Exception as error:
        result.rows.append((module_name, "error", repr(error)))
    rows = result.rows
    passed = sum(1 for row in rows if row[1] == "passed")
    return {
        "rows": rows,
        "passed": passed,
        "failed": sum(1 for row in rows if row[1] in ("failed", "error")),
        "total": len(rows),
        "seconds": round(time.time() - started, 2),
    }
