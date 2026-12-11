def build_explanation(results):
    parts = []
    if "priority" in results:
        parts.append("The ANN predicted the priority only. It does not approve or reject requests.")
    if "allowed" in results:
        if results["allowed"]:
            parts.append("The Logic/KB module approved the request.")
        else:
            parts.append("The Logic/KB module rejected the request, so no room, slot or route was computed.")
    if results.get("assignment"):
        parts.append("The CSP scheduler assigned the room and slot after approval.")
    if "error" in results:
        parts.append("The scheduler could not find a conflict-free room and slot.")
    if results.get("route"):
        parts.append("The route is the cheapest path on the weighted campus map (A* search).")
    return " ".join(parts)


def build_response(results):
    answer = {}

    if "priority" in results:
        answer["Priority"] = results["priority"]

    if "allowed" in results:
        answer["Eligibility"] = "Allowed" if results["allowed"] else "Rejected"
        answer["Reason"] = results.get("reason", "-")

    if results.get("assignment"):
        room, slot = results["assignment"]
        answer["Room and Slot"] = "Room: " + room + ", Slot: " + str(slot)

    if results.get("route"):
        path, cost = results["route"]
        answer["Route"] = " -> ".join(path) + " (cost " + str(cost) + ")"

    if "error" in results:
        answer["Error"] = results["error"]

    answer["Explanation"] = build_explanation(results)
    return answer
