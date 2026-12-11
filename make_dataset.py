import csv
import os
import random

ROW_COUNT = 600
NOISE_SIZE = 0.04
COLUMNS = ["role", "request_type", "severity", "time_sensitivity",
           "crowd_level", "distance", "eligibility", "priority"]


def make_row():
    role = random.choice([0.0, 0.5, 1.0])
    request_type = random.choice([0.0, 0.25, 0.5, 0.75, 1.0])
    severity = random.choice([0.0, 0.25, 0.5, 0.75, 1.0])
    time_sensitivity = random.choice([0.0, 0.25, 0.5, 0.75, 1.0])
    crowd_level = random.choice([0.0, 0.25, 0.5, 0.75, 1.0])
    distance = round(random.random(), 2)
    eligibility = 1.0 if random.random() < 0.7 else 0.0

    score = (0.35 * severity + 0.30 * time_sensitivity + 0.10 * crowd_level
             + 0.10 * request_type + 0.05 * role + 0.05 * (1 - distance)
             + 0.05 * eligibility + random.gauss(0, NOISE_SIZE))
    features = [role, request_type, severity, time_sensitivity, crowd_level, distance, eligibility]
    return score, features


def main():
    random.seed(42)
    rows = [make_row() for _ in range(ROW_COUNT)]
    rows.sort(key=lambda item: item[0])

    quarter = ROW_COUNT // 4
    labels = ["Low"] * quarter + ["Normal"] * quarter + ["High"] * quarter
    labels = labels + ["Urgent"] * (ROW_COUNT - 3 * quarter)

    final_rows = []
    for position in range(ROW_COUNT):
        final_rows.append(rows[position][1] + [labels[position]])
    random.shuffle(final_rows)

    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dataset.csv")
    with open(path, "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        writer.writerows(final_rows)
    print("Saved", ROW_COUNT, "rows to dataset.csv")


if __name__ == "__main__":
    main()
