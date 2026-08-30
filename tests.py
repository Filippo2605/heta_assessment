import csv
import json

from heta_agent.config import ManifestConfig, load_manifest
from heta_agent.tools import list_layers, describe_layer, sample_features, load_catalogue
import geopandas as gpd

manifest = load_manifest()

# I want to compare the full description with what I was thinking of aftually extracting


# -------------------------------------------


def test_describe_layers():
    for name, impl in manifest.items():
        for layer_info in list_layers(impl):
            desc = describe_layer(impl, layer_info["layer"])
            print(f"Extracted description for {name} - {layer_info['layer']}:")
            print(desc)


# -------------------------------------------


def check_geometry_types_len(impl: ManifestConfig):
    """
    This function checks if each layer in the manifest has more than one geometry type.
    """

    more_than_one_geometry_type: int = 0
    less_than_or_equal_to_one_geometry_type: int = 0
    for name, impl in manifest.items():
        for layer_info in list_layers(impl):
            desc = describe_layer(impl, layer_info["layer"])
           # Check if there is an attribute with datetime type
            has_datetime_attribute = any(dtype.startswith("datetime") for dtype in desc["attributes"].values())
            if has_datetime_attribute:
                print(name, desc["layer"], "has datetime attribute")
                
            
            # if desc["geometry_type"] is not None and len(desc["geometry_type"]) > 1:
            #     more_than_one_geometry_type += 1
            #     print(name, desc["layer"], desc["geometry_type"])
            # else:
            #     less_than_or_equal_to_one_geometry_type += 1

    print("More than one geometry type:", more_than_one_geometry_type)
    print("Less than or equal to one geometry type:", less_than_or_equal_to_one_geometry_type)


# -------------------------------------------


def test_sample_features():
    for name, impl in manifest.items():
        for layer_info in list_layers(impl):
            print(f"Sampling features for {name} - {layer_info['layer']}:")
            sample = sample_features(impl, layer_info["layer"])
            print(sample)


# -------------------------------------------


def compare_predictions_to_labels(
        predictions_path: str = "predictions.jsonl",
        labels_path: str = "labels_dev.csv",
    ) -> None:
    """Simple side-by-side diff between predictions.jsonl and labels_dev.csv, keyed on
    (implementation, layer). Not a replacement for score.py's cost model, just a quick
    readable view of exactly which layers disagree and how."""

    with open(labels_path, newline="", encoding="utf-8") as f:
        labels = {(row["implementation"], row["layer"]): row for row in csv.DictReader(f)}

    predictions = {}
    with open(predictions_path, encoding="utf-8") as f:
        for line in f:
            p = json.loads(line)
            predictions[(p["implementation"], p["layer"])] = p

    matches = 0
    mismatches = 0

    for (impl, layer), label in labels.items():
        pred = predictions.get((impl, layer))
        want_decision = label["true_decision"]
        want_task_type = label["true_task_type"]

        if pred is None:
            print(f"?  {impl:<15} {layer:<28} NO PREDICTION  (want {want_decision}/{want_task_type or '-'})")
            mismatches += 1
            continue

        got_decision = pred["decision"]
        got_task_type = pred.get("task_type")
        task_type_ok = got_task_type == want_task_type if want_decision == "map" else True
        ok = got_decision == want_decision and task_type_ok

        if ok:
            matches += 1
            print(f"OK {impl:<15} {layer:<28} {got_decision}/{got_task_type or '-'}")
        else:
            mismatches += 1
            print(
                f"XX {impl:<15} {layer:<28} "
                f"got {got_decision}/{got_task_type or '-'}  "
                f"want {want_decision}/{want_task_type or '-'}  "
                f"(confidence={pred.get('confidence')})"
            )

    print()
    print(f"{matches}/{matches + mismatches} correct, {mismatches} mismatches")


# -------------------------------------------


if __name__ == "__main__":

    compare_predictions_to_labels()

