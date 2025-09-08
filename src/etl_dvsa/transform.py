import pandas as pd
import json

def load_jsonl(path: str):
    """Load JSONL into a list of dicts."""
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f]

def transform_records(path: str):
    """Split raw MOT records into vehicles, tests, and defects tables."""
    records = load_jsonl(path)

    vehicles = []
    tests = []
    defects = []

    for r in records:
        vehicles.append({
            "registration": r.get("registration"),
            "make": r.get("make"),
            "model": r.get("model"),
            "firstUsedDate": r.get("firstUsedDate"),
        })

        for t in r.get("motTests", []):
            tests.append({
                "registration": r.get("registration"),
                "make": r.get("make"),       # keep make/model here for analysis
                "model": r.get("model"),
                "testId": t.get("motTestNumber"),
                "completedDate": t.get("completedDate"),
                "testResult": t.get("testResult"),
                "odometerValue": t.get("odometerValue"),
                "odometerUnit": t.get("odometerUnit"),
                "expiryDate": t.get("expiryDate"),
            })

            for d in t.get("rfrAndComments", []):
                defects.append({
                    "testId": t.get("motTestNumber"),
                    "type": d.get("type"),
                    "dangerous": d.get("dangerous"),
                    "text": d.get("text"),
                })

    return (
        pd.DataFrame(vehicles).drop_duplicates(),
        pd.DataFrame(tests).drop_duplicates(),
        pd.DataFrame(defects).drop_duplicates(),
    )

if __name__ == "__main__":
    import sys
    from pathlib import Path

    # use CLI arg if given, else default to your latest delta
    path = sys.argv[1] if len(sys.argv) > 1 else "data/mot_delta_2025-09-02.jsonl"
    vehicles, tests, defects = transform_records(path)

    print("Vehicles:", vehicles.shape)
    print("Tests:", tests.shape)
    print("Defects:", defects.shape)

    # save to CSVs
    out_dir = Path("data/transformed")
    out_dir.mkdir(parents=True, exist_ok=True)

    vehicles.to_csv(out_dir / "vehicles.csv", index=False)
    tests.to_csv(out_dir / "tests.csv", index=False)
    defects.to_csv(out_dir / "defects.csv", index=False)

    print(f"CSV files written to {out_dir}/")
