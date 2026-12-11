GROUPS = ["G1", "G2", "G3", "G4", "G5", "G6"]
SLOTS = [1, 2, 3, 4]
ROOMS = ["Exam_Hall", "Seminar_Room", "AI_Lab"]

NOT_EQUAL_PAIRS = [
    ("G1", "G2"), ("G1", "G4"), ("G2", "G4"),
    ("G3", "G5"), ("G3", "G6"), ("G5", "G6"),
    ("G1", "G3"),
    ("G2", "G5"),
]

PRECEDENCE_PAIRS = [("G4", "G3")]


def is_valid(group, slot, assignment):
    for first, second in NOT_EQUAL_PAIRS:
        if group == first and second in assignment and assignment[second] == slot:
            return False
        if group == second and first in assignment and assignment[first] == slot:
            return False

    for earlier, later in PRECEDENCE_PAIRS:
        if group == earlier and later in assignment and not slot < assignment[later]:
            return False
        if group == later and earlier in assignment and not assignment[earlier] < slot:
            return False

    groups_in_this_slot = 0
    for other_group in assignment:
        if assignment[other_group] == slot:
            groups_in_this_slot += 1
    if groups_in_this_slot >= len(ROOMS):
        return False

    return True


def backtrack(assignment, slots):
    if len(assignment) == len(GROUPS):
        return assignment

    next_group = None
    for group in GROUPS:
        if group not in assignment:
            next_group = group
            break

    for slot in slots:
        if is_valid(next_group, slot, assignment):
            assignment[next_group] = slot
            result = backtrack(assignment, slots)
            if result is not None:
                return result
            del assignment[next_group]

    return None


def assign_rooms(slot_assignment):
    final_assignment = {}
    rooms_used_in_slot = {}
    for group in GROUPS:
        slot = slot_assignment[group]
        rooms_used = rooms_used_in_slot.get(slot, 0)
        final_assignment[group] = (ROOMS[rooms_used], slot)
        rooms_used_in_slot[slot] = rooms_used + 1
    return final_assignment


def solve_schedule(slots=SLOTS):
    slot_assignment = backtrack({}, slots)
    if slot_assignment is None:
        return None
    return assign_rooms(slot_assignment)


def assign_slot(request, slots=SLOTS):
    group = str(request.get("group", "")).strip().upper()
    if group not in GROUPS:
        raise ValueError("Unknown group: '" + group + "'. Use G1 to G6.")
    schedule = solve_schedule(slots)
    if schedule is None:
        return None
    return schedule[group]


def test_csp():
    schedule = solve_schedule()
    print("Schedule with slots 1 to 4:")
    if schedule is None:
        print("  No solution")
    else:
        for group in GROUPS:
            print("  ", group, "->", schedule[group])

    print("Schedule with only 2 slots:", solve_schedule([1, 2]))

    print("Request for G3:", assign_slot({"group": "G3"}))

    try:
        assign_slot({"group": "G9"})
    except ValueError as error:
        print("Wrong group handled:", error)


if __name__ == "__main__":
    test_csp()
