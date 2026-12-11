GIVEN_FACTS = [
    ("Student", "Sara"),
    ("Student", "Ali"),
    ("Student", "Bilal"),
    ("Student", "Hamza"),
    ("Completed", "Ali", "ProgrammingFundamentals"),
    ("Completed", "Bilal", "ProgrammingFundamentals"),
    ("Completed", "Bilal", "AI"),
    ("Teaches", "DrKhan", "AI"),
    ("Teaches", "DrSana", "Databases"),
    ("Enrolled", "Ali", "AI"),
    ("Staff", "Nadia"),
]

RULES = [
    ("R1", [("Student", "?x"), ("Completed", "?x", "ProgrammingFundamentals")], ("Eligible", "?x", "AI")),
    ("R2", [("Teaches", "?x", "AI")], ("Instructor", "?x", "AI")),
    ("R3", [("Enrolled", "?x", "AI")], ("UsesLab", "?x", "Lab1")),
    ("R4", [("Instructor", "?x", "AI")], ("UsesLab", "?x", "Lab1")),
    ("R5", [("Teaches", "?x", "Databases")], ("Instructor", "?x", "Databases")),
    ("R6", [("Student", "?x"), ("Completed", "?x", "ProgrammingFundamentals")], ("Eligible", "?x", "Databases")),
    ("R7", [("Student", "?x"), ("Completed", "?x", "AI")], ("Eligible", "?x", "MachineLearning")),
    ("R8", [("Staff", "?x")], ("Authorized", "?x", "AllCourses")),
]


def is_variable(term):
    return term.startswith("?")


def match_pattern(pattern, fact, bindings):
    if len(pattern) != len(fact):
        return None
    new_bindings = dict(bindings)
    for position in range(len(pattern)):
        pattern_term = pattern[position]
        fact_term = fact[position]
        if is_variable(pattern_term):
            if pattern_term in new_bindings:
                if new_bindings[pattern_term] != fact_term:
                    return None
            else:
                new_bindings[pattern_term] = fact_term
        elif pattern_term != fact_term:
            return None
    return new_bindings


def find_all_bindings(premises, known_facts, bindings):
    if len(premises) == 0:
        return [bindings]
    all_results = []
    for fact in known_facts:
        new_bindings = match_pattern(premises[0], fact, bindings)
        if new_bindings is not None:
            all_results.extend(find_all_bindings(premises[1:], known_facts, new_bindings))
    return all_results


def fill_pattern(pattern, bindings):
    filled = []
    for term in pattern:
        if term in bindings:
            filled.append(bindings[term])
        else:
            filled.append(term)
    return tuple(filled)


def build_knowledge_base():
    facts = {}
    for fact in GIVEN_FACTS:
        facts[fact] = ("given", [])
    something_changed = True
    while something_changed:
        something_changed = False
        for rule_name, premises, conclusion in RULES:
            for bindings in find_all_bindings(premises, list(facts.keys()), {}):
                new_fact = fill_pattern(conclusion, bindings)
                if new_fact not in facts:
                    used_facts = []
                    for premise in premises:
                        used_facts.append(fill_pattern(premise, bindings))
                    facts[new_fact] = (rule_name, used_facts)
                    something_changed = True
    return facts


KNOWN_FACTS = build_knowledge_base()


def collect_known_names():
    names = []
    for fact in KNOWN_FACTS:
        for term in fact[1:]:
            if term not in names:
                names.append(term)
    return names


KNOWN_NAMES = collect_known_names()


def find_known_name(name):
    cleaned = str(name).strip()
    for known_name in KNOWN_NAMES:
        if known_name.lower() == cleaned.lower():
            return known_name
    return cleaned


def format_fact(fact):
    return fact[0] + "(" + ", ".join(fact[1:]) + ")"


def entails(fact):
    return fact in KNOWN_FACTS


def explain_success(fact):
    rule_name, used_facts = KNOWN_FACTS[fact]
    if rule_name == "given":
        return format_fact(fact) + " is a known fact."
    used_text = " and ".join(format_fact(used) for used in used_facts)
    return format_fact(fact) + " follows by rule " + rule_name + " from " + used_text + "."


def explain_failure(goal):
    explanations = []
    for rule_name, premises, conclusion in RULES:
        bindings = match_pattern(conclusion, goal, {})
        if bindings is None:
            continue
        missing = []
        for premise in premises:
            needed = fill_pattern(premise, bindings)
            if needed not in KNOWN_FACTS:
                missing.append(format_fact(needed))
        if missing:
            explanations.append("rule " + rule_name + " needs " + " and ".join(missing) + ", which is not known")
    if not explanations:
        return format_fact(goal) + " cannot be proved because no rule leads to it."
    return format_fact(goal) + " cannot be proved: " + "; ".join(explanations) + "."


def check_access(user_name, role, course):
    user = find_known_name(user_name)
    course_name = find_known_name(course)

    if not user:
        return False, "Rejected: no user name was given."

    if role == "Student":
        goal = ("Eligible", user, course_name)
    elif role == "Instructor":
        goal = ("Instructor", user, course_name)
    elif role == "Staff":
        goal = ("Authorized", user, "AllCourses")
    else:
        return False, "Rejected: unknown role '" + str(role) + "'."

    if entails(goal):
        return True, "Allowed: " + explain_success(goal)

    if user not in KNOWN_NAMES:
        return False, "Rejected: '" + user + "' is not in the knowledge base."

    if role == "Student" and ("Student", user) not in KNOWN_FACTS:
        return False, "Rejected: " + user + " is not registered as a student."

    return False, "Rejected: " + explain_failure(goal)


def is_eligible(user_name, role, course):
    allowed, reason = check_access(user_name, role, course)
    return allowed


def check_request(clean_request):
    return check_access(
        clean_request.get("user_name", ""),
        clean_request.get("role", ""),
        clean_request.get("course", ""),
    )


def test_knowledge_base():
    print("Facts derived by the knowledge base:")
    checks = [
        ("Eligible", "Ali", "AI"),
        ("Instructor", "DrKhan", "AI"),
        ("UsesLab", "DrKhan", "Lab1"),
        ("UsesLab", "Ali", "Lab1"),
        ("Eligible", "Sara", "AI"),
        ("Eligible", "Bilal", "MachineLearning"),
    ]
    for fact in checks:
        print("  ", format_fact(fact), "->", entails(fact))

    print()
    print("Access checks (user, role, course):")
    cases = [
        ("Ali", "Student", "AI"),
        ("Sara", "Student", "AI"),
        ("Hamza", "Student", "Databases"),
        ("Bilal", "Student", "MachineLearning"),
        ("DrKhan", "Instructor", "AI"),
        ("DrKhan", "Instructor", "Databases"),
        ("Nadia", "Staff", "AI"),
        ("Zara", "Student", "AI"),
    ]
    for user, role, course in cases:
        allowed, reason = check_access(user, role, course)
        print("  ", user, "/", role, "/", course, "->", allowed)
        print("      ", reason)


if __name__ == "__main__":
    test_knowledge_base()
