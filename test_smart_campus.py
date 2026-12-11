"""
Unit tests for the Smart Campus AI Decision Support and Automation System.

Run from the project folder with either:
    python -m unittest -v test_smart_campus
    python test_smart_campus.py
The same suite can also be run from the "Tests" tab of the GUI.

Test classes (one per module):
    TestPreprocessing, TestRouter, TestANN, TestLogicKB, TestCSP, TestSearch,
    TestFinalResponse, TestIntegration, TestGuiLogic
"""
import copy
import unittest

import ann
import csp
import final_response
import gui_logic
import logic_kb
import main
import preprocessing
import router
import search


def make_request(**changes):
    """
    Returns a valid raw request (Ali asking for a full service) with the given
    fields replaced. Used by many tests as a starting point.
    """
    request = {
        "user_name": "Ali", "role": "Student",
        "request_type": "Full_Service_Request",
        "severity": "4", "time_sensitivity": "4", "crowd_level": "3",
        "source": "Main_Gate", "destination": "AI_Lab",
        "course": "AI", "group": "G3",
    }
    request.update(changes)
    return request


# ---------------------------------------------------------------------------
# Input & Preprocessing
# ---------------------------------------------------------------------------
class TestPreprocessing(unittest.TestCase):
    """Checks validation, normalisation and the ANN feature vector."""

    def test_valid_request_is_cleaned(self):
        clean, _ = preprocessing.clean_request(make_request())
        self.assertEqual(clean["role"], "Student")
        self.assertEqual(clean["request_type"], "Full_Service_Request")
        self.assertEqual(clean["severity"], 4)
        self.assertEqual(clean["group"], "G3")

    def test_role_is_case_insensitive(self):
        clean, _ = preprocessing.clean_request(make_request(role="  instructor "))
        self.assertEqual(clean["role"], "Instructor")

    def test_request_type_accepts_spaces(self):
        clean, _ = preprocessing.clean_request(make_request(request_type="navigation only"))
        self.assertEqual(clean["request_type"], "Navigation_Only")

    def test_user_name_is_normalised_to_known_name(self):
        clean, _ = preprocessing.clean_request(make_request(user_name="  aLi "))
        self.assertEqual(clean["user_name"], "Ali")

    def test_missing_role_rejected(self):
        with self.assertRaises(ValueError):
            preprocessing.clean_request(make_request(role=""))

    def test_invalid_role_rejected(self):
        with self.assertRaises(ValueError):
            preprocessing.clean_request(make_request(role="Janitor"))

    def test_missing_request_type_rejected(self):
        with self.assertRaises(ValueError):
            preprocessing.clean_request(make_request(request_type=""))

    def test_invalid_request_type_rejected(self):
        with self.assertRaises(ValueError):
            preprocessing.clean_request(make_request(request_type="Make_Coffee"))

    def test_severity_out_of_range_rejected(self):
        for bad_value in ("0", "6", "-1", "99"):
            with self.subTest(value=bad_value):
                with self.assertRaises(ValueError):
                    preprocessing.clean_request(make_request(severity=bad_value))

    def test_severity_not_a_number_rejected(self):
        with self.assertRaises(ValueError):
            preprocessing.clean_request(make_request(severity="high"))

    def test_empty_level_defaults_to_three(self):
        clean, _ = preprocessing.clean_request(make_request(crowd_level=""))
        self.assertEqual(clean["crowd_level"], 3)

    def test_navigation_needs_destination(self):
        with self.assertRaises(ValueError):
            preprocessing.clean_request(make_request(request_type="Navigation_Only", destination=""))

    def test_navigation_same_source_and_destination_rejected(self):
        with self.assertRaises(ValueError):
            preprocessing.clean_request(make_request(
                request_type="Navigation_Only", source="Library", destination="Library"))

    def test_unknown_location_rejected(self):
        with self.assertRaises(ValueError):
            preprocessing.clean_request(make_request(source="Moon_Base"))

    def test_eligibility_needs_user_name(self):
        with self.assertRaises(ValueError):
            preprocessing.clean_request(make_request(request_type="Eligibility_Check", user_name=""))

    def test_eligibility_needs_course(self):
        with self.assertRaises(ValueError):
            preprocessing.clean_request(make_request(request_type="Eligibility_Check", course=""))

    def test_booking_needs_group(self):
        with self.assertRaises(ValueError):
            preprocessing.clean_request(make_request(request_type="Booking_or_Scheduling", group=""))

    def test_invalid_group_rejected(self):
        with self.assertRaises(ValueError):
            preprocessing.clean_request(make_request(group="G9"))

    def test_non_dictionary_rejected(self):
        with self.assertRaises(ValueError):
            preprocessing.clean_request("not a dictionary")

    def test_none_values_are_treated_as_empty(self):
        with self.assertRaises(ValueError):
            preprocessing.clean_request(make_request(role=None))

    def test_navigation_ignores_user_fields(self):
        clean, _ = preprocessing.clean_request(make_request(
            request_type="Navigation_Only", user_name="", course=""))
        self.assertEqual(clean["user_name"], "")

    def test_feature_vector_has_seven_values_between_zero_and_one(self):
        _, features = preprocessing.clean_request(make_request())
        self.assertEqual(len(features), ann.FEATURE_COUNT)
        for value in features:
            self.assertGreaterEqual(value, 0.0)
            self.assertLessEqual(value, 1.0)

    def test_feature_vector_scaling(self):
        _, features = preprocessing.clean_request(make_request(
            severity="5", time_sensitivity="1", crowd_level="3"))
        self.assertEqual(features[2], 1.0)
        self.assertEqual(features[3], 0.0)
        self.assertEqual(features[4], 0.5)

    def test_eligibility_feature_follows_logic(self):
        _, eligible = preprocessing.clean_request(make_request(user_name="Ali"))
        _, not_eligible = preprocessing.clean_request(make_request(user_name="Sara"))
        self.assertEqual(eligible[6], 1.0)
        self.assertEqual(not_eligible[6], 0.0)


# ---------------------------------------------------------------------------
# Request Router
# ---------------------------------------------------------------------------
class TestRouter(unittest.TestCase):
    """Checks that every request type is sent through the right modules."""

    def test_each_request_type_pipeline(self):
        expected = {
            "Navigation_Only": ["search"],
            "Eligibility_Check": ["logic"],
            "Booking_or_Scheduling": ["logic", "csp"],
            "Urgent_Service_Request": ["ann", "logic", "csp"],
            "Full_Service_Request": ["ann", "logic", "csp", "search"],
        }
        for request_type, pipeline in expected.items():
            with self.subTest(request_type=request_type):
                self.assertEqual(router.get_pipeline({"request_type": request_type, "group": "G1"}), pipeline)

    def test_unknown_request_type_rejected(self):
        with self.assertRaises(ValueError):
            router.get_pipeline({"request_type": "Nonsense"})

    def test_urgent_without_group_skips_csp(self):
        pipeline = router.get_pipeline({"request_type": "Urgent_Service_Request", "group": ""})
        self.assertEqual(pipeline, ["ann", "logic"])

    def test_router_does_not_change_shared_table(self):
        router.get_pipeline({"request_type": "Urgent_Service_Request", "group": ""})
        self.assertIn("csp", router.PIPELINES["Urgent_Service_Request"])

    def test_logic_always_before_csp(self):
        for pipeline in router.PIPELINES.values():
            if "csp" in pipeline:
                self.assertLess(pipeline.index("logic"), pipeline.index("csp"))


# ---------------------------------------------------------------------------
# ANN Priority
# ---------------------------------------------------------------------------
class TestANN(unittest.TestCase):
    """Checks the perceptron, the MLP and the saved model."""

    def test_dataset_loads_all_rows(self):
        rows = ann.load_dataset()
        self.assertEqual(len(rows), 600)
        self.assertEqual(len(rows[0][0]), ann.FEATURE_COUNT)

    def test_dataset_labels_are_valid(self):
        for _, label in ann.load_dataset():
            self.assertIn(label, ann.LABELS)

    def test_split_sizes(self):
        train_rows, test_rows = ann.split_dataset(ann.load_dataset())
        self.assertEqual(len(train_rows), 480)
        self.assertEqual(len(test_rows), 120)

    def test_prediction_is_a_valid_label(self):
        label = ann.predict_priority([0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 1.0])
        self.assertIn(label, ann.LABELS)

    def test_highest_severity_is_urgent(self):
        self.assertEqual(ann.predict_priority([0.0, 1.0, 1.0, 1.0, 0.5, 0.3, 1.0]), "Urgent")

    def test_lowest_severity_is_low(self):
        self.assertEqual(ann.predict_priority([0.0, 0.0, 0.0, 0.0, 0.0, 0.3, 1.0]), "Low")

    def test_wrong_feature_count_rejected(self):
        with self.assertRaises(ValueError):
            ann.predict_priority([0.1, 0.2])

    def test_non_numeric_feature_rejected(self):
        with self.assertRaises(ValueError):
            ann.predict_priority([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, "x"])

    def test_softmax_sums_to_one(self):
        probabilities = ann.softmax([1.0, 2.0, 3.0, 4.0])
        self.assertAlmostEqual(sum(probabilities), 1.0)
        self.assertEqual(probabilities.index(max(probabilities)), 3)

    def test_softmax_is_stable_for_large_values(self):
        probabilities = ann.softmax([1000.0, 1001.0, 999.0, 0.0])
        self.assertAlmostEqual(sum(probabilities), 1.0)

    def test_sigmoid_range(self):
        self.assertEqual(ann.sigmoid(-100), 0.0)
        self.assertEqual(ann.sigmoid(100), 1.0)
        self.assertAlmostEqual(ann.sigmoid(0), 0.5)

    def test_perceptron_output_is_binary(self):
        weights = [0.1] * ann.FEATURE_COUNT + [-0.2]
        for features in ([0.0] * 7, [1.0] * 7):
            self.assertIn(ann.perceptron_output(weights, features), (0, 1))

    def test_mlp_forward_shapes(self):
        model = ann.get_mlp_model()
        hidden_one, hidden_two, probabilities = ann.mlp_forward(model, [0.5] * 7)
        self.assertEqual(len(hidden_one), ann.HIDDEN_ONE_SIZE)
        self.assertEqual(len(hidden_two), ann.HIDDEN_TWO_SIZE)
        self.assertEqual(len(probabilities), ann.OUTPUT_SIZE)

    def test_saved_models_beat_chance(self):
        accuracy = gui_logic.load_model_info()
        self.assertIsNotNone(accuracy)
        self.assertGreater(accuracy["mlp_test"], 0.5)
        self.assertGreater(accuracy["perceptron_test"], 0.8)

    def test_mlp_accuracy_on_dataset(self):
        _, test_rows = ann.split_dataset(ann.load_dataset())
        self.assertGreater(ann.mlp_accuracy(ann.get_mlp_model(), test_rows), 0.5)

    def test_higher_urgency_never_lowers_priority_rank(self):
        order = {"Low": 0, "Normal": 1, "High": 2, "Urgent": 3}
        calm = ann.predict_priority([0.5, 0.5, 0.0, 0.0, 0.5, 0.5, 1.0])
        severe = ann.predict_priority([0.5, 0.5, 1.0, 1.0, 0.5, 0.5, 1.0])
        self.assertGreaterEqual(order[severe], order[calm])


# ---------------------------------------------------------------------------
# Logic / Knowledge Base
# ---------------------------------------------------------------------------
class TestLogicKB(unittest.TestCase):
    """Checks forward chaining, access decisions and explanations."""

    def test_given_fact_is_known(self):
        self.assertTrue(logic_kb.entails(("Student", "Ali")))

    def test_derived_facts(self):
        self.assertTrue(logic_kb.entails(("Eligible", "Ali", "AI")))
        self.assertTrue(logic_kb.entails(("Instructor", "DrKhan", "AI")))
        self.assertTrue(logic_kb.entails(("UsesLab", "DrKhan", "Lab1")))
        self.assertTrue(logic_kb.entails(("UsesLab", "Ali", "Lab1")))
        self.assertTrue(logic_kb.entails(("Eligible", "Bilal", "MachineLearning")))

    def test_underivable_facts(self):
        self.assertFalse(logic_kb.entails(("Eligible", "Sara", "AI")))
        self.assertFalse(logic_kb.entails(("Eligible", "Hamza", "Databases")))
        self.assertFalse(logic_kb.entails(("Eligible", "Ali", "MachineLearning")))

    def test_student_allowed_when_prerequisite_met(self):
        allowed, reason = logic_kb.check_access("Ali", "Student", "AI")
        self.assertTrue(allowed)
        self.assertIn("R1", reason)

    def test_student_rejected_without_prerequisite(self):
        allowed, reason = logic_kb.check_access("Sara", "Student", "AI")
        self.assertFalse(allowed)
        self.assertIn("ProgrammingFundamentals", reason)

    def test_instructor_allowed_for_own_course(self):
        self.assertTrue(logic_kb.check_access("DrKhan", "Instructor", "AI")[0])

    def test_instructor_rejected_for_other_course(self):
        self.assertFalse(logic_kb.check_access("DrKhan", "Instructor", "Databases")[0])

    def test_staff_authorised_for_all_courses(self):
        allowed, reason = logic_kb.check_access("Nadia", "Staff", "AI")
        self.assertTrue(allowed)
        self.assertIn("R8", reason)

    def test_unknown_user_rejected(self):
        allowed, reason = logic_kb.check_access("Zara", "Student", "AI")
        self.assertFalse(allowed)
        self.assertIn("not in the knowledge base", reason)

    def test_role_mismatch_rejected(self):
        allowed, _ = logic_kb.check_access("Nadia", "Student", "AI")
        self.assertFalse(allowed)

    def test_empty_user_rejected(self):
        self.assertFalse(logic_kb.check_access("", "Student", "AI")[0])

    def test_unknown_role_rejected(self):
        self.assertFalse(logic_kb.check_access("Ali", "Alien", "AI")[0])

    def test_names_are_case_insensitive(self):
        self.assertTrue(logic_kb.check_access("ALI", "Student", "ai")[0])

    def test_success_explanation_names_rule(self):
        text = logic_kb.explain_success(("Eligible", "Ali", "AI"))
        self.assertIn("R1", text)
        self.assertIn("Completed(Ali, ProgrammingFundamentals)", text)

    def test_unification_binds_variables(self):
        bindings = logic_kb.match_pattern(("Student", "?x"), ("Student", "Ali"), {})
        self.assertEqual(bindings, {"?x": "Ali"})

    def test_unification_fails_on_constant_mismatch(self):
        self.assertIsNone(logic_kb.match_pattern(("Student", "?x"), ("Staff", "Ali"), {}))

    def test_unification_respects_existing_binding(self):
        self.assertIsNone(logic_kb.match_pattern(("Student", "?x"), ("Student", "Ali"), {"?x": "Sara"}))

    def test_check_request_uses_request_fields(self):
        allowed, _ = logic_kb.check_request({"user_name": "Ali", "role": "Student", "course": "AI"})
        self.assertTrue(allowed)


# ---------------------------------------------------------------------------
# CSP Scheduler
# ---------------------------------------------------------------------------
class TestCSP(unittest.TestCase):
    """Checks that the schedule satisfies every constraint."""

    def setUp(self):
        self.schedule = csp.solve_schedule()

    def test_every_group_is_scheduled(self):
        self.assertEqual(sorted(self.schedule), sorted(csp.GROUPS))

    def test_not_equal_constraints_hold(self):
        for first, second in csp.NOT_EQUAL_PAIRS:
            with self.subTest(pair=(first, second)):
                self.assertNotEqual(self.schedule[first][1], self.schedule[second][1])

    def test_precedence_constraint_holds(self):
        for earlier, later in csp.PRECEDENCE_PAIRS:
            self.assertLess(self.schedule[earlier][1], self.schedule[later][1])

    def test_no_room_double_booked(self):
        used = [self.schedule[group] for group in csp.GROUPS]
        self.assertEqual(len(used), len(set(used)))

    def test_rooms_and_slots_are_in_domain(self):
        for room, slot in self.schedule.values():
            self.assertIn(room, csp.ROOMS)
            self.assertIn(slot, csp.SLOTS)

    def test_two_slots_have_no_solution(self):
        self.assertIsNone(csp.solve_schedule([1, 2]))

    def test_three_slots_are_enough(self):
        self.assertIsNotNone(csp.solve_schedule([1, 2, 3]))

    def test_assign_slot_returns_room_and_slot(self):
        room, slot = csp.assign_slot({"group": "G3"})
        self.assertIn(room, csp.ROOMS)
        self.assertIn(slot, csp.SLOTS)

    def test_assign_slot_is_deterministic(self):
        self.assertEqual(csp.assign_slot({"group": "G2"}), csp.assign_slot({"group": "G2"}))

    def test_group_name_is_case_insensitive(self):
        self.assertEqual(csp.assign_slot({"group": "g3"}), csp.assign_slot({"group": "G3"}))

    def test_unknown_group_rejected(self):
        with self.assertRaises(ValueError):
            csp.assign_slot({"group": "G9"})

    def test_missing_group_rejected(self):
        with self.assertRaises(ValueError):
            csp.assign_slot({})

    def test_is_valid_detects_clash(self):
        self.assertFalse(csp.is_valid("G2", 1, {"G1": 1}))
        self.assertTrue(csp.is_valid("G2", 2, {"G1": 1}))

    def test_is_valid_detects_precedence_violation(self):
        self.assertFalse(csp.is_valid("G4", 3, {"G3": 2}))


# ---------------------------------------------------------------------------
# Search & Navigation
# ---------------------------------------------------------------------------
class TestSearch(unittest.TestCase):
    """Checks BFS, UCS and A* and the route policy."""

    def test_bfs_finds_fewest_hops(self):
        path, hops = search.bfs("Main_Gate", "AI_Lab")
        self.assertEqual(path[0], "Main_Gate")
        self.assertEqual(path[-1], "AI_Lab")
        self.assertEqual(hops, len(path) - 1)

    def test_bfs_path_is_connected(self):
        path, _ = search.bfs("Bus_Stop", "Seminar_Room")
        for first, second in zip(path, path[1:]):
            neighbours = [name for name, _ in search.UNWEIGHTED_GRAPH[first]]
            self.assertIn(second, neighbours)

    def test_known_weighted_route(self):
        path, cost = search.a_star("Main_Gate", "AI_Lab")
        self.assertEqual(path, ["Main_Gate", "Parking", "Science_Block", "AI_Lab"])
        self.assertEqual(cost, 6)

    def test_ucs_matches_a_star_for_every_pair(self):
        for source in search.COORDINATES:
            for destination in search.COORDINATES:
                if source != destination:
                    self.assertEqual(search.a_star(source, destination)[1],
                                     search.ucs(source, destination)[1],
                                     msg=source + " -> " + destination)

    def test_weighted_cost_is_sum_of_road_costs(self):
        path, cost = search.ucs("Hostel", "Seminar_Room")
        total = 0
        for first, second in zip(path, path[1:]):
            total += dict(search.WEIGHTED_GRAPH[first])[second]
        self.assertEqual(total, cost)

    def test_weighted_route_never_worse_than_bfs_route(self):
        bfs_path, _ = search.bfs("Hostel", "Exam_Hall")
        bfs_cost = sum(dict(search.WEIGHTED_GRAPH[a])[b] for a, b in zip(bfs_path, bfs_path[1:]))
        self.assertLessEqual(search.a_star("Hostel", "Exam_Hall")[1], bfs_cost)

    def test_heuristic_is_admissible(self):
        for source in search.COORDINATES:
            for destination in search.COORDINATES:
                if source != destination:
                    self.assertLessEqual(search.heuristic(source, destination),
                                         search.ucs(source, destination)[1] + 1e-9)

    def test_route_is_symmetric_in_cost(self):
        self.assertEqual(search.a_star("Library", "Hostel")[1], search.a_star("Hostel", "Library")[1])

    def test_same_location_rejected(self):
        with self.assertRaises(ValueError):
            search.find_route("Library", "Library")

    def test_unknown_location_rejected(self):
        with self.assertRaises(ValueError):
            search.find_route("Library", "Narnia")

    def test_policy_unweighted_uses_bfs(self):
        self.assertEqual(search.find_route("Main_Gate", "AI_Lab", weighted=False),
                         search.bfs("Main_Gate", "AI_Lab"))

    def test_policy_weighted_without_heuristic_uses_ucs(self):
        self.assertEqual(search.find_route("Main_Gate", "AI_Lab", has_heuristic=False),
                         search.ucs("Main_Gate", "AI_Lab"))

    def test_policy_default_uses_a_star(self):
        self.assertEqual(search.find_route("Main_Gate", "AI_Lab"), search.a_star("Main_Gate", "AI_Lab"))

    def test_graph_is_symmetric(self):
        for place, neighbours in search.WEIGHTED_GRAPH.items():
            for neighbour, cost in neighbours:
                self.assertIn((place, cost), search.WEIGHTED_GRAPH[neighbour])

    def test_every_location_is_reachable(self):
        for destination in search.COORDINATES:
            if destination != "Main_Gate":
                self.assertIsNotNone(search.bfs("Main_Gate", destination)[0])


# ---------------------------------------------------------------------------
# Final Response
# ---------------------------------------------------------------------------
class TestFinalResponse(unittest.TestCase):
    """Checks that the answer text only contains what the modules produced."""

    def test_full_result_contains_every_section(self):
        answer = final_response.build_response({
            "priority": "High", "allowed": True, "reason": "ok",
            "assignment": ("AI_Lab", 2), "route": (["A", "B"], 3)})
        for key in ("Priority", "Eligibility", "Reason", "Room and Slot", "Route", "Explanation"):
            self.assertIn(key, answer)
        self.assertEqual(answer["Eligibility"], "Allowed")
        self.assertIn("AI_Lab", answer["Room and Slot"])
        self.assertIn("A -> B", answer["Route"])

    def test_rejection_has_no_room_or_route(self):
        answer = final_response.build_response({"allowed": False, "reason": "no"})
        self.assertEqual(answer["Eligibility"], "Rejected")
        self.assertNotIn("Room and Slot", answer)
        self.assertNotIn("Route", answer)

    def test_error_is_reported(self):
        answer = final_response.build_response({"allowed": True, "assignment": None, "error": "boom"})
        self.assertEqual(answer["Error"], "boom")

    def test_explanation_says_ann_only_predicts(self):
        answer = final_response.build_response({"priority": "Low"})
        self.assertIn("does not approve or reject", answer["Explanation"])


# ---------------------------------------------------------------------------
# End-to-end integration
# ---------------------------------------------------------------------------
class TestIntegration(unittest.TestCase):
    """Runs complete requests through main.process_request_detailed."""

    def test_full_service_runs_every_module(self):
        detail = main.process_request_detailed(make_request())
        self.assertEqual(detail["executed"], ["ann", "logic", "csp", "search"])
        self.assertIsNone(detail["failed_at"])
        for key in ("Priority", "Eligibility", "Room and Slot", "Route"):
            self.assertIn(key, detail["answer"])

    def test_full_service_route_ends_at_assigned_room(self):
        detail = main.process_request_detailed(make_request())
        room = detail["results"]["assignment"][0]
        self.assertEqual(detail["results"]["route"][0][-1], room)

    def test_rejected_request_stops_before_csp_and_search(self):
        detail = main.process_request_detailed(make_request(user_name="Sara"))
        self.assertEqual(detail["failed_at"], "logic")
        self.assertEqual(detail["executed"], ["ann", "logic"])
        self.assertNotIn("Room and Slot", detail["answer"])
        self.assertNotIn("Route", detail["answer"])
        self.assertEqual(detail["answer"]["Eligibility"], "Rejected")

    def test_ann_priority_does_not_override_logic(self):
        detail = main.process_request_detailed(make_request(
            user_name="Sara", severity="5", time_sensitivity="5"))
        self.assertEqual(detail["answer"]["Eligibility"], "Rejected")

    def test_navigation_only_uses_search_only(self):
        detail = main.process_request_detailed(make_request(request_type="Navigation_Only"))
        self.assertEqual(detail["executed"], ["search"])
        self.assertIn("Route", detail["answer"])
        self.assertNotIn("Priority", detail["answer"])

    def test_eligibility_only_uses_logic_only(self):
        detail = main.process_request_detailed(make_request(request_type="Eligibility_Check"))
        self.assertEqual(detail["executed"], ["logic"])
        self.assertEqual(detail["answer"]["Eligibility"], "Allowed")

    def test_booking_uses_logic_then_csp(self):
        detail = main.process_request_detailed(make_request(request_type="Booking_or_Scheduling"))
        self.assertEqual(detail["executed"], ["logic", "csp"])
        self.assertIn("Room and Slot", detail["answer"])

    def test_urgent_without_group_has_priority_but_no_room(self):
        detail = main.process_request_detailed(make_request(
            request_type="Urgent_Service_Request", group=""))
        self.assertIn("Priority", detail["answer"])
        self.assertNotIn("Room and Slot", detail["answer"])

    def test_invalid_input_raises_value_error(self):
        with self.assertRaises(ValueError):
            main.process_request_detailed(make_request(role=""))

    def test_process_request_matches_detailed_answer(self):
        request = make_request()
        self.assertEqual(main.process_request(request), main.process_request_detailed(request)["answer"])

    def test_input_is_not_modified(self):
        request = make_request()
        snapshot = copy.deepcopy(request)
        main.process_request(request)
        self.assertEqual(request, snapshot)

    def test_instructor_and_staff_requests(self):
        self.assertEqual(main.process_request(make_request(
            user_name="DrKhan", role="Instructor", request_type="Eligibility_Check"))["Eligibility"], "Allowed")
        self.assertEqual(main.process_request(make_request(
            user_name="Nadia", role="Staff", request_type="Eligibility_Check"))["Eligibility"], "Allowed")


# ---------------------------------------------------------------------------
# GUI helper logic (no Tkinter needed)
# ---------------------------------------------------------------------------
class TestGuiLogic(unittest.TestCase):
    """Checks the pure logic behind the graphical interface."""

    def test_active_fields_per_request_type(self):
        self.assertEqual(gui_logic.get_active_fields("Navigation_Only"), ["role", "source", "destination"])
        self.assertNotIn("source", gui_logic.get_active_fields("Eligibility_Check"))
        self.assertIn("group", gui_logic.get_active_fields("Booking_or_Scheduling"))
        self.assertEqual(set(gui_logic.get_active_fields("Full_Service_Request")),
                         set(gui_logic.FIELD_LABELS) - {"request_type"})

    def test_active_fields_for_unknown_type_is_everything(self):
        self.assertEqual(set(gui_logic.get_active_fields("")), set(gui_logic.FIELD_LABELS))

    def test_every_request_type_has_info_and_fields(self):
        for request_type in preprocessing.VALID_REQUEST_TYPES:
            self.assertIn(request_type, gui_logic.REQUEST_TYPE_INFO)
            self.assertIn(request_type, gui_logic.ACTIVE_FIELDS)

    def test_field_from_error(self):
        cases = {
            "Missing field: role": "role",
            "Invalid source: 'x'. Choose from: a, b": "source",
            "severity must be between 1 and 5.": "severity",
            "crowd_level must be a whole number from 1 to 5.": "crowd_level",
            "Source and destination are the same location.": "destination",
            "Unknown request type: Foo": "request_type",
            "Something else entirely": None,
        }
        for message, field in cases.items():
            with self.subTest(message=message):
                self.assertEqual(gui_logic.field_from_error(message), field)

    def test_field_from_real_preprocessing_errors(self):
        for field, bad_request in (("role", make_request(role="")),
                                   ("severity", make_request(severity="9")),
                                   ("group", make_request(group="G9"))):
            with self.subTest(field=field):
                with self.assertRaises(ValueError) as context:
                    preprocessing.clean_request(bad_request)
                self.assertEqual(gui_logic.field_from_error(context.exception), field)

    def test_node_states_full_service(self):
        states = gui_logic.get_node_states(
            ["ann", "logic", "csp", "search"], ["ann", "logic", "csp", "search"], None)
        self.assertTrue(all(state == "done" for state in states.values()))

    def test_node_states_navigation(self):
        states = gui_logic.get_node_states(["search"], ["search"], None)
        self.assertEqual(states["search"], "done")
        for skipped in ("ann", "logic", "csp"):
            self.assertEqual(states[skipped], "skipped")

    def test_node_states_rejection(self):
        states = gui_logic.get_node_states(
            ["ann", "logic", "csp", "search"], ["ann", "logic"], "logic")
        self.assertEqual(states["logic"], "failed")
        self.assertEqual(states["ann"], "done")
        self.assertEqual(states["csp"], "skipped")
        self.assertEqual(states["search"], "skipped")

    def test_node_states_when_input_invalid(self):
        states = gui_logic.get_node_states([], [], None, input_failed=True)
        self.assertEqual(states["input"], "failed")
        self.assertEqual(states["response"], "skipped")

    def test_animation_order(self):
        self.assertEqual(gui_logic.get_animation_order(["logic"]), ["input", "router", "logic", "response"])
        self.assertEqual(gui_logic.get_animation_order([], input_failed=True), ["input"])

    def test_summarize_outcome(self):
        self.assertEqual(gui_logic.summarize_outcome({"failed_at": "logic"}), "Rejected")
        self.assertEqual(gui_logic.summarize_outcome({"failed_at": "csp"}), "No slot")
        self.assertEqual(gui_logic.summarize_outcome({"failed_at": None}), "Completed")

    def test_scale_point_stays_inside_margin(self):
        for point in search.COORDINATES.values():
            pixel_x, pixel_y = gui_logic.scale_point(point, 800, 400, 40)
            self.assertTrue(40 <= pixel_x <= 760)
            self.assertTrue(40 <= pixel_y <= 360)

    def test_scale_point_flips_y_axis(self):
        _, low_y = gui_logic.scale_point((0, 0), 800, 400, 40)
        _, high_y = gui_logic.scale_point((0, 5), 800, 400, 40)
        self.assertGreater(low_y, high_y)

    def test_find_location_at_hits_and_misses(self):
        pixel_x, pixel_y = gui_logic.scale_point(search.COORDINATES["Library"], 800, 400, 40)
        self.assertEqual(gui_logic.find_location_at(pixel_x + 3, pixel_y - 2, 800, 400, 40), "Library")
        self.assertIsNone(gui_logic.find_location_at(-500, -500, 800, 400, 40))

    def test_edge_bend_for_collinear_places(self):
        # Student_Services lies exactly on the straight road Admin_Block -> Exam_Hall
        self.assertIsNotNone(gui_logic.find_edge_bend("Admin_Block", "Exam_Hall", 900, 500, 62))

    def test_edge_bend_not_needed_for_clear_roads(self):
        self.assertIsNone(gui_logic.find_edge_bend("Main_Gate", "Parking", 900, 500, 62))

    def test_only_expected_roads_are_bent(self):
        bent = [(a, b) for a, b, _ in search.ROADS if gui_logic.find_edge_bend(a, b, 900, 500, 62)]
        self.assertEqual(bent, [("Admin_Block", "Exam_Hall")])

    def test_route_edges(self):
        self.assertEqual(gui_logic.route_edges(["A", "B", "C"]), [("A", "B"), ("B", "C")])
        self.assertEqual(gui_logic.route_edges(["A"]), [])
        self.assertEqual(gui_logic.route_edges(None), [])

    def test_is_edge_on_route_either_direction(self):
        path = ["Main_Gate", "Parking", "Science_Block"]
        self.assertTrue(gui_logic.is_edge_on_route("Parking", "Main_Gate", path))
        self.assertTrue(gui_logic.is_edge_on_route("Parking", "Science_Block", path))
        self.assertFalse(gui_logic.is_edge_on_route("Main_Gate", "Science_Block", path))

    def test_schedule_grid(self):
        grid = gui_logic.build_schedule_grid(csp.solve_schedule())
        self.assertEqual(len(grid), len(csp.GROUPS))
        self.assertEqual(gui_logic.build_schedule_grid(None), {})

    def test_solve_with_slot_count(self):
        self.assertIsNone(gui_logic.solve_with_slot_count(2))
        self.assertIsNotNone(gui_logic.solve_with_slot_count(3))
        with self.assertRaises(ValueError):
            gui_logic.solve_with_slot_count(0)

    def test_constraints_for_group(self):
        lines = gui_logic.constraints_for_group("G3")
        self.assertIn("Cannot share a slot with G5", lines)
        self.assertIn("Cannot share a slot with G1", lines)
        self.assertIn("Must be in a later slot than G4", lines)
        with self.assertRaises(ValueError):
            gui_logic.constraints_for_group("G9")

    def test_every_group_has_a_colour_and_constraints(self):
        for group in csp.GROUPS:
            self.assertIn(group, gui_logic.GROUP_COLORS)
            self.assertTrue(gui_logic.constraints_for_group(group))

    def test_constraint_descriptions(self):
        lines = gui_logic.describe_constraints()
        self.assertEqual(len(lines), len(csp.NOT_EQUAL_PAIRS) + len(csp.PRECEDENCE_PAIRS) + 1)

    def test_every_scenario_runs_without_crashing(self):
        for scenario in gui_logic.SCENARIOS:
            with self.subTest(scenario=scenario["name"]):
                detail = main.process_request_detailed(scenario["values"])
                self.assertIn("Explanation", detail["answer"])

    def test_scenario_expected_outcomes(self):
        failed_modules = [main.process_request_detailed(scenario["values"])["failed_at"]
                          for scenario in gui_logic.SCENARIOS]
        self.assertEqual(failed_modules, [None, "logic", None, None, None, None, "logic", None])

    def test_scenarios_have_complete_values(self):
        for scenario in gui_logic.SCENARIOS:
            self.assertEqual(set(scenario["values"]), set(gui_logic.DEFAULT_VALUES))

    def test_colours_are_valid_hex(self):
        every_colour = (list(gui_logic.COLORS.values()) + list(gui_logic.PRIORITY_COLORS.values()) +
                        list(gui_logic.NODE_STATE_COLORS.values()) + list(gui_logic.GROUP_COLORS.values()))
        for colour in every_colour:
            self.assertRegex(colour, r"^#[0-9a-f]{6}$")

    def test_neutral_colours_share_the_base_hue(self):
        for name in ("bg", "panel", "card", "card_hover", "border", "accent"):
            hue = gui_logic.get_hue(gui_logic.COLORS[name])
            self.assertLess(gui_logic.hue_distance(hue, gui_logic.BASE_HUE), 8, msg=name)

    def test_gold_and_lime_are_split_complements_of_violet(self):
        for name in ("warn", "ok"):
            distance = gui_logic.hue_distance(gui_logic.get_hue(gui_logic.COLORS[name]),
                                              gui_logic.BASE_HUE)
            self.assertGreater(distance, 135, msg=name)
            self.assertLess(distance, 165, msg=name)

    def test_group_colours_are_evenly_spaced_on_the_wheel(self):
        hues = [gui_logic.get_hue(gui_logic.GROUP_COLORS[group]) for group in csp.GROUPS]
        for first, second in zip(hues, hues[1:] + hues[:1]):
            self.assertAlmostEqual(gui_logic.hue_distance(first, second), 60, delta=3)

    def test_readable_text_colour(self):
        self.assertEqual(gui_logic.readable_text_color("#120e24"), "#ffffff")
        self.assertEqual(gui_logic.readable_text_color("#ffffa0"), "#1d1638")

    def test_text_is_readable_on_every_group_tile(self):
        def luminance(colour):
            return sum(int(colour[i:i + 2], 16) * weight for i, weight in ((1, .299), (3, .587), (5, .114)))
        for colour in gui_logic.GROUP_COLORS.values():
            text = gui_logic.readable_text_color(colour)
            self.assertGreater(abs(luminance(colour) - luminance(text)), 90)

    def test_model_info_has_both_models(self):
        info = gui_logic.load_model_info()
        self.assertIn("mlp_test", info)
        self.assertIn("perceptron_test", info)


if __name__ == "__main__":
    unittest.main(verbosity=2)
