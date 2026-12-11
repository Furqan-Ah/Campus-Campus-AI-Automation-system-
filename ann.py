import csv
import json
import math
import os
import random

FEATURE_COUNT = 7
LABELS = ["Urgent", "High", "Normal", "Low"]
FOLDER = os.path.dirname(os.path.abspath(__file__))
DATASET_FILE = os.path.join(FOLDER, "dataset.csv")
WEIGHTS_FILE = os.path.join(FOLDER, "ann_weights.json")

HIDDEN_ONE_SIZE = 4
HIDDEN_TWO_SIZE = 3
OUTPUT_SIZE = 4

loaded_models = None


def load_dataset():
    rows = []
    with open(DATASET_FILE, newline="") as file:
        reader = csv.reader(file)
        next(reader)
        for line in reader:
            if len(line) != FEATURE_COUNT + 1:
                continue
            features = [float(value) for value in line[:FEATURE_COUNT]]
            rows.append((features, line[FEATURE_COUNT]))
    return rows


def split_dataset(rows, test_fraction=0.2):
    shuffled = list(rows)
    random.Random(7).shuffle(shuffled)
    test_size = int(len(shuffled) * test_fraction)
    return shuffled[test_size:], shuffled[:test_size]


def perceptron_output(weights, features):
    total = weights[FEATURE_COUNT]
    for position in range(FEATURE_COUNT):
        total += weights[position] * features[position]
    return 1 if total >= 0 else 0


def perceptron_accuracy(weights, rows):
    correct = 0
    for features, label in rows:
        target = 1 if label == "Urgent" else 0
        if perceptron_output(weights, features) == target:
            correct += 1
    return correct / len(rows)


def train_perceptron(train_rows, epochs=200, learning_rate=0.05):
    generator = random.Random(1)
    weights = [0.0] * (FEATURE_COUNT + 1)
    best_weights = list(weights)
    best_accuracy = perceptron_accuracy(weights, train_rows)
    rows = list(train_rows)
    for epoch in range(epochs):
        generator.shuffle(rows)
        for features, label in rows:
            target = 1 if label == "Urgent" else 0
            error = target - perceptron_output(weights, features)
            if error != 0:
                for position in range(FEATURE_COUNT):
                    weights[position] += learning_rate * error * features[position]
                weights[FEATURE_COUNT] += learning_rate * error
        accuracy = perceptron_accuracy(weights, train_rows)
        if accuracy > best_accuracy:
            best_accuracy = accuracy
            best_weights = list(weights)
    return best_weights


def sigmoid(value):
    if value < -30:
        return 0.0
    if value > 30:
        return 1.0
    return 1 / (1 + math.exp(-value))


def softmax(values):
    biggest = max(values)
    exponentials = [math.exp(value - biggest) for value in values]
    total = sum(exponentials)
    return [value / total for value in exponentials]


def make_layer(input_size, output_size, generator):
    weights = []
    for neuron in range(output_size):
        weights.append([generator.uniform(-0.5, 0.5) for _ in range(input_size)])
    return weights


def layer_output(weights, biases, inputs, use_sigmoid):
    outputs = []
    for neuron in range(len(weights)):
        total = biases[neuron]
        for position in range(len(inputs)):
            total += weights[neuron][position] * inputs[position]
        outputs.append(sigmoid(total) if use_sigmoid else total)
    return outputs


def mlp_forward(model, features):
    hidden_one = layer_output(model["w1"], model["b1"], features, True)
    hidden_two = layer_output(model["w2"], model["b2"], hidden_one, True)
    raw_output = layer_output(model["w3"], model["b3"], hidden_two, False)
    return hidden_one, hidden_two, softmax(raw_output)


def mlp_predict_label(model, features):
    probabilities = mlp_forward(model, features)[2]
    return LABELS[probabilities.index(max(probabilities))]


def mlp_accuracy(model, rows):
    correct = 0
    for features, label in rows:
        if mlp_predict_label(model, features) == label:
            correct += 1
    return correct / len(rows)


def train_mlp(train_rows, epochs=300, learning_rate=0.1):
    generator = random.Random(3)
    model = {
        "w1": make_layer(FEATURE_COUNT, HIDDEN_ONE_SIZE, generator),
        "b1": [0.0] * HIDDEN_ONE_SIZE,
        "w2": make_layer(HIDDEN_ONE_SIZE, HIDDEN_TWO_SIZE, generator),
        "b2": [0.0] * HIDDEN_TWO_SIZE,
        "w3": make_layer(HIDDEN_TWO_SIZE, OUTPUT_SIZE, generator),
        "b3": [0.0] * OUTPUT_SIZE,
    }
    rows = list(train_rows)

    for epoch in range(epochs):
        generator.shuffle(rows)
        for features, label in rows:
            hidden_one, hidden_two, probabilities = mlp_forward(model, features)

            output_error = []
            for k in range(OUTPUT_SIZE):
                target = 1.0 if LABELS[k] == label else 0.0
                output_error.append(probabilities[k] - target)

            error_two = []
            for j in range(HIDDEN_TWO_SIZE):
                total = 0.0
                for k in range(OUTPUT_SIZE):
                    total += output_error[k] * model["w3"][k][j]
                error_two.append(total * hidden_two[j] * (1 - hidden_two[j]))

            error_one = []
            for i in range(HIDDEN_ONE_SIZE):
                total = 0.0
                for j in range(HIDDEN_TWO_SIZE):
                    total += error_two[j] * model["w2"][j][i]
                error_one.append(total * hidden_one[i] * (1 - hidden_one[i]))

            for k in range(OUTPUT_SIZE):
                for j in range(HIDDEN_TWO_SIZE):
                    model["w3"][k][j] -= learning_rate * output_error[k] * hidden_two[j]
                model["b3"][k] -= learning_rate * output_error[k]
            for j in range(HIDDEN_TWO_SIZE):
                for i in range(HIDDEN_ONE_SIZE):
                    model["w2"][j][i] -= learning_rate * error_two[j] * hidden_one[i]
                model["b2"][j] -= learning_rate * error_two[j]
            for i in range(HIDDEN_ONE_SIZE):
                for p in range(FEATURE_COUNT):
                    model["w1"][i][p] -= learning_rate * error_one[i] * features[p]
                model["b1"][i] -= learning_rate * error_one[i]
    return model


def train_and_report():
    rows = load_dataset()
    train_rows, test_rows = split_dataset(rows)
    print("Rows:", len(rows), "| training:", len(train_rows), "| testing:", len(test_rows))

    urgent_share = sum(1 for _, label in test_rows if label == "Urgent") / len(test_rows)
    print("Always answering 'Not Urgent' would score:", round((1 - urgent_share) * 100, 1), "% on the test set")

    perceptron_weights = train_perceptron(train_rows)
    perceptron_train = perceptron_accuracy(perceptron_weights, train_rows)
    perceptron_test = perceptron_accuracy(perceptron_weights, test_rows)
    print("Perceptron (Urgent vs Not Urgent): train", round(perceptron_train * 100, 1),
          "% | test", round(perceptron_test * 100, 1), "%")

    model = train_mlp(train_rows)
    mlp_train = mlp_accuracy(model, train_rows)
    mlp_test = mlp_accuracy(model, test_rows)
    print("MLP 7-4-3-4 (4 classes):           train", round(mlp_train * 100, 1),
          "% | test", round(mlp_test * 100, 1), "%")
    print("Random guessing on 4 classes would score about 25 %")

    saved = {
        "perceptron": perceptron_weights,
        "mlp": model,
        "accuracy": {
            "perceptron_test": perceptron_test,
            "mlp_test": mlp_test,
        },
    }
    with open(WEIGHTS_FILE, "w") as file:
        json.dump(saved, file)
    print("Weights saved to ann_weights.json")


def get_mlp_model():
    global loaded_models
    if loaded_models is None:
        if not os.path.exists(WEIGHTS_FILE):
            train_and_report()
        with open(WEIGHTS_FILE) as file:
            loaded_models = json.load(file)
    return loaded_models["mlp"]


def predict_priority(feature_vector):
    if len(feature_vector) != FEATURE_COUNT:
        raise ValueError("The ANN needs exactly 7 features.")
    for value in feature_vector:
        if not isinstance(value, (int, float)):
            raise ValueError("All ANN features must be numbers.")
    return mlp_predict_label(get_mlp_model(), feature_vector)


if __name__ == "__main__":
    train_and_report()
