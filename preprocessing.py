import math
import search
import logic_kb

VALID_ROLES = ["Student", "Instructor", "Staff"]

VALID_REQUEST_TYPES = [
    "Navigation_Only",
    "Eligibility_Check",
    "Booking_or_Scheduling",
    "Urgent_Service_Request",
    "Full_Service_Request",
]

VALID_GROUPS = ["G1", "G2", "G3", "G4", "G5", "G6"]

ROLE_VALUES = {"Student": 0.0, "Instructor": 0.5, "Staff": 1.0}

REQUEST_TYPE_VALUES = {
    "Navigation_Only": 0.0,
    "Eligibility_Check": 0.25,
    "Booking_or_Scheduling": 0.5,
    "Urgent_Service_Request": 0.75,
    "Full_Service_Request": 1.0,
}

NEEDS_ROUTE = ["Navigation_Only", "Full_Service_Request"]
NEEDS_USER_CHECK = ["Eligibility_Check", "Booking_or_Scheduling", "Urgent_Service_Request", "Full_Service_Request"]
NEEDS_GROUP = ["Booking_or_Scheduling", "Full_Service_Request"]


def get_text(raw_request, field_name):
    value = raw_request.get(field_name, "")
    if value is None:
        return ""
    return str(value).strip()


def match_option(value, options, field_name):
    simple_value = value.lower().replace(" ", "_")
    for option in options:
        if option.lower() == simple_value:
            return option
    raise ValueError("Invalid " + field_name + ": '" + value + "'. Choose from: " + ", ".join(options))


def read_level(raw_request, field_name):
    text = get_text(raw_request, field_name)
    if text == "":
        return 3
    try:
        level = int(text)
    except ValueError:
        raise ValueError(field_name + " must be a whole number from 1 to 5.")
    if level < 1 or level > 5:
        raise ValueError(field_name + " must be between 1 and 5.")
    return level


def find_max_distance():
    biggest = 0.0
    for place_a in search.COORDINATES:
        for place_b in search.COORDINATES:
            x1, y1 = search.COORDINATES[place_a]
            x2, y2 = search.COORDINATES[place_b]
            biggest = max(biggest, math.hypot(x1 - x2, y1 - y2))
    return biggest


MAX_DISTANCE = find_max_distance()


def find_distance_value(source, destination):
    if source == "" or destination == "":
        return 0.0
    x1, y1 = search.COORDINATES[source]
    x2, y2 = search.COORDINATES[destination]
    return round(math.hypot(x1 - x2, y1 - y2) / MAX_DISTANCE, 2)


def clean_request(raw_request):
    if not isinstance(raw_request, dict):
        raise ValueError("The request must be a dictionary.")

    role_text = get_text(raw_request, "role")
    if role_text == "":
        raise ValueError("Missing field: role")
    role = match_option(role_text, VALID_ROLES, "role")

    type_text = get_text(raw_request, "request_type")
    if type_text == "":
        raise ValueError("Missing field: request_type")
    request_type = match_option(type_text, VALID_REQUEST_TYPES, "request_type")

    severity = read_level(raw_request, "severity")
    time_sensitivity = read_level(raw_request, "time_sensitivity")
    crowd_level = read_level(raw_request, "crowd_level")

    source = ""
    destination = ""
    if request_type in NEEDS_ROUTE:
        source_text = get_text(raw_request, "source")
        destination_text = get_text(raw_request, "destination")
        if source_text == "":
            raise ValueError("Missing field: source")
        if destination_text == "" and request_type == "Navigation_Only":
            raise ValueError("Missing field: destination")
        source = match_option(source_text, list(search.COORDINATES), "source")
        if destination_text != "":
            destination = match_option(destination_text, list(search.COORDINATES), "destination")
        if request_type == "Navigation_Only" and source == destination:
            raise ValueError("Source and destination are the same location.")

    user_name = ""
    course = ""
    if request_type in NEEDS_USER_CHECK:
        user_name = get_text(raw_request, "user_name")
        course = get_text(raw_request, "course")
        if user_name == "":
            raise ValueError("Missing field: user_name")
        if course == "":
            raise ValueError("Missing field: course")
        user_name = logic_kb.find_known_name(user_name)
        course = logic_kb.find_known_name(course)

    group = ""
    group_text = get_text(raw_request, "group")
    if request_type in NEEDS_GROUP and group_text == "":
        raise ValueError("Missing field: group")
    if group_text != "":
        group = match_option(group_text, VALID_GROUPS, "group")

    clean = {
        "user_name": user_name,
        "role": role,
        "request_type": request_type,
        "severity": severity,
        "time_sensitivity": time_sensitivity,
        "crowd_level": crowd_level,
        "source": source,
        "destination": destination,
        "course": course,
        "group": group,
    }

    if user_name != "":
        eligibility_value = 1.0 if logic_kb.is_eligible(user_name, role, course) else 0.0
    else:
        eligibility_value = 0.0

    feature_vector = [
        ROLE_VALUES[role],
        REQUEST_TYPE_VALUES[request_type],
        (severity - 1) / 4,
        (time_sensitivity - 1) / 4,
        (crowd_level - 1) / 4,
        find_distance_value(source, destination),
        eligibility_value,
    ]
    return clean, feature_vector
