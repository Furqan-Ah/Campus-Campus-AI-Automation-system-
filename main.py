import preprocessing
import router
import ann
import logic_kb
import csp
import search
import final_response


def process_request_detailed(raw_request):
    """
    Runs the full pipeline (preprocessing -> router -> selected modules -> final
    response) and returns a dictionary with everything the GUI needs to draw:
      answer      : the final response dictionary (same as process_request)
      request     : the cleaned request
      pipeline    : modules the router selected for this request type
      executed    : modules that actually ran (the pipeline stops early on rejection)
      failed_at   : module that stopped the pipeline, or None
      results     : raw module outputs (priority, assignment, route, ...)
    Invalid input raises ValueError from preprocessing.
    """
    clean_request, feature_vector = preprocessing.clean_request(raw_request)
    pipeline = router.get_pipeline(clean_request)
    results = {}
    executed = []
    failed_at = None

    for module_name in pipeline:
        executed.append(module_name)

        if module_name == "ann":
            results["priority"] = ann.predict_priority(feature_vector)

        elif module_name == "logic":
            allowed, reason = logic_kb.check_request(clean_request)
            results["allowed"] = allowed
            results["reason"] = reason
            if not allowed:
                failed_at = "logic"
                break

        elif module_name == "csp":
            assignment = csp.assign_slot(clean_request)
            results["assignment"] = assignment
            if assignment is None:
                results["error"] = "No valid room and slot could be assigned."
                failed_at = "csp"
                break

        elif module_name == "search":
            source = clean_request["source"]
            destination = clean_request["destination"]
            if results.get("assignment"):
                destination = results["assignment"][0]
                if source == destination:
                    results["route"] = ([source], 0)
                    continue
            results["route"] = search.find_route(source, destination)

    return {
        "answer": final_response.build_response(results),
        "request": clean_request,
        "pipeline": pipeline,
        "executed": executed,
        "failed_at": failed_at,
        "results": results,
    }


def process_request(raw_request):
    """
    Runs the pipeline and returns only the final response dictionary
    (Priority, Eligibility, Room and Slot, Route, Explanation).
    """
    return process_request_detailed(raw_request)["answer"]


if __name__ == "__main__":
    # The GUI is imported here so the modules above (and the unit tests) can be
    # used on machines where Tkinter is not installed.
    import ui
    ui.start_ui(process_request_detailed)
