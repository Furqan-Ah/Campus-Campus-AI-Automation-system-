# Campus-Campus-AI-Automation-system-
# Smart Campus AI Decision Support and Automation System

## How to run
    python main.py                      # opens the graphical interface (needs Tkinter, included with standard Python)
    python -m unittest -v test_smart_campus    # runs all unit tests in the terminal

The same tests can be run from the **Tests** tab of the GUI.

## Files
| File | Purpose |
|------|---------|
| main.py | Connects the modules: preprocessing -> router -> ANN / Logic / CSP / Search -> final response |
| preprocessing.py, router.py, ann.py, logic_kb.py, csp.py, search.py, final_response.py | The AI modules |
| ui.py | Tkinter graphical interface (form, animated pipeline, result cards, campus map, schedule, history, tests) |
| gui_logic.py | Plain-Python helpers behind the GUI (colours, scenarios, field rules, map geometry, test runner) |
| test_smart_campus.py | Unit and integration tests for every module and for gui_logic |
| make_dataset.py, dataset.csv, ann_weights.json | ANN training data and saved weights |

## GUI tabs
* **Dashboard** - the pipeline boxes light up one by one; result cards fill in as each module finishes; click places on the map to set source / destination.
* **Schedule** - CSP timetable; choose 1-4 slots (1 and 2 slots have no solution); click a group to see its constraints.
* **History** - every request of the session; double-click a row to reload it.
* **Tests** - runs the unit tests and lists every result.
