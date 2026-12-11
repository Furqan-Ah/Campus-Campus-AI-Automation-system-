PIPELINES = {
    "Navigation_Only": ["search"],
    "Eligibility_Check": ["logic"],
    "Booking_or_Scheduling": ["logic", "csp"],
    "Urgent_Service_Request": ["ann", "logic", "csp"],
    "Full_Service_Request": ["ann", "logic", "csp", "search"],
}


def get_pipeline(clean_request):
    request_type = clean_request.get("request_type")
    if request_type not in PIPELINES:
        raise ValueError("Unknown request type: " + str(request_type))
    pipeline = list(PIPELINES[request_type])
    if request_type == "Urgent_Service_Request" and not clean_request.get("group"):
        pipeline.remove("csp")
    return pipeline
