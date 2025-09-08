# analyse_mot.py
# ------------------------------------------------------------
# DVSA MOT analytics for a FIXED DATE: 02/09/2025 (UTC).
# Loads dvsa.json, filters tests to that date only, builds tables,
# and writes everything to mot_analysis.xlsx.
# ------------------------------------------------------------

import json
from math import floor
import pandas as pd
import numpy as np

# -----------------------------
# Config
# -----------------------------
INPUT_JSON = "dvsa.json"
OUTPUT_XLSX = "mot_analysis.xlsx"

# League-table minimums to avoid tiny-sample noise
MIN_TESTS_PER_MAKE = 50
MIN_TESTS_PER_MODEL = 30

# Mileage bins (miles) for "Mileage vs Pass Rate"
MILEAGE_BINS = [0, 20000, 40000, 60000, 80000, 100000, 125000, 150000, 200000, np.inf]
MILEAGE_LABELS = [
    "0–20k", "20–40k", "40–60k", "60–80k", "80–100k",
    "100–125k", "125–150k", "150–200k", "200k+"
]

KNOWN_BRANDS = [
    # Mainstream, all these lists written by chatgpt
    "FORD", "VAUXHALL", "OPEL", "RENAULT", "PEUGEOT", "CITROEN", "FIAT", "SEAT", "SKODA",
    "VOLKSWAGEN", "VW", "TOYOTA", "HONDA", "NISSAN", "MAZDA", "MITSUBISHI", "HYUNDAI", "KIA",
    
    # Premium / German
    "AUDI", "BMW", "MERCEDES-BENZ", "MERCEDES", "VOLVO", "MINI",
    
    # Luxury / Performance
    "PORSCHE", "JAGUAR", "LAND ROVER", "RANGE ROVER", "ASTON MARTIN", "BENTLEY",
    "ROLLS-ROYCE", "MASERATI", "FERRARI", "LAMBORGHINI", "LOTUS", "ALFA ROMEO",
    
    # US
    "CHEVROLET", "CHRYSLER", "DODGE", "JEEP", "CADILLAC", "TESLA",
    
    # Other
    "SUZUKI", "SUBARU", "SAAB", "DAIHATSU"
]


# Keyword buckets for defect categorisation 
DEFECT_KEYWORDS = {
    "tyres": ["tyre", "tire", "tread", "ply", "cord", "perish", "cracking", "pressure", "tpms"],
    "brakes": ["brake", "pad", "disc", "caliper", "handbrake", "parking brake", "servo"],
    "suspension": ["suspension", "shock", "damper", "coil spring", "spring", "anti-roll", "bush", "arm", "track rod", "swivel pin", "ball joint", "sub-frame", "subframe"],
    "lights": ["lamp", "headlamp", "headlight", "indicator", "stop lamp", "position lamp", "daytime running"],
    "visibility": ["windscreen", "wiper", "washer", "mirror"],
    "steering": ["steering", "rack", "column"],
    "emissions": ["emission", "exhaust", "cat", "lambda", "dpf", "smoke"],
    "body/chassis": ["corroded", "corrosion", "chassis", "body", "floor", "mounting", "sill", "seat", "seatbelt", "airbag", "shield"],
    "electrical": ["battery", "electrical", "wiring", "sensor", "ecu", "tpms"],
}
DEFAULT_DEFECT_CATEGORY = "other"


# -----------------------------
# Helpers
# -----------------------------
def load_json(path: str):
    with open(path, "r") as f:
        return json.load(f)

def safe_to_datetime(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, errors="coerce", utc=True)

def year_fraction_days(delta_days: float) -> float:
    return delta_days / 365.25

def assign_defect_category(text: str) -> str:
    if not isinstance(text, str):
        return DEFAULT_DEFECT_CATEGORY
    t = text.lower()
    for cat in ["tyres", "brakes", "suspension", "lights", "visibility", "steering", "emissions", "body/chassis", "electrical"]:
        for kw in DEFECT_KEYWORDS[cat]:
            if kw in t:
                return cat
    return DEFAULT_DEFECT_CATEGORY


# -----------------------------
# Flattening
# -----------------------------
def flatten_tests(vehicles: list) -> pd.DataFrame:
    """One row per MOT test with vehicle context."""
    rows = []
    for car in vehicles:
        for test in (car.get("motTests") or []):
            rows.append({
                "registration": car.get("registration"),
                "make": car.get("make"),
                "model": car.get("model"),
                "firstUsedDate": car.get("firstUsedDate"),
                "completedDate": test.get("completedDate"),
                "result": test.get("testResult"),
                "odometer": test.get("odometerValue"),
                "odometerUnit": test.get("odometerUnit"),
                "defects": test.get("defects", []),
            })
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["completedDate"] = safe_to_datetime(df["completedDate"])
    df["firstUsedDate"] = safe_to_datetime(df["firstUsedDate"])
    df["test_year"] = df["completedDate"].dt.year
    # Age at MOT in whole years (floor)
    df["age_years"] = ((df["completedDate"] - df["firstUsedDate"]).dt.days).apply(
        lambda d: np.nan if pd.isna(d) else max(0, floor(year_fraction_days(d)))
    )
    return df

def flatten_defects(df_tests: pd.DataFrame) -> pd.DataFrame:
    """One row per defect (linked to test rows)."""
    if df_tests.empty:
        return pd.DataFrame()
    exploded = df_tests.explode("defects").dropna(subset=["defects"]).copy()
    if exploded.empty:
        return pd.DataFrame()
    details = exploded["defects"].apply(pd.Series)
    out = pd.concat([exploded.drop(columns=["defects"]), details], axis=1)
    # Normalise columns we expect
    if "dangerous" not in out.columns: out["dangerous"] = False
    if "text" not in out.columns: out["text"] = None
    if "type" not in out.columns: out["type"] = None
    out["dangerous"] = out["dangerous"].fillna(False).astype(bool)
    out["defect_category"] = out["text"].apply(assign_defect_category)
    return out


# -----------------------------
# Tables
# -----------------------------
def build_tables(df_tests: pd.DataFrame, df_defects: pd.DataFrame) -> dict[str, pd.DataFrame]:
    tables: dict[str, pd.DataFrame] = {}

    # Pass/fail rate by make & model
    if not df_tests.empty:
        pf = (df_tests.groupby(["make", "model", "result"], dropna=False).size()
                      .unstack(fill_value=0).reset_index())
        for c in ["FAILED", "PASSED"]:
            if c not in pf.columns: pf[c] = 0
        pf["total_tests"] = pf["FAILED"] + pf["PASSED"]
        pf["pass_rate"] = np.where(pf["total_tests"] > 0, pf["PASSED"] / pf["total_tests"], np.nan)
        tables["PassFail by MakeModel"] = pf.sort_values(["pass_rate", "total_tests"], ascending=[True, False])

        # First MOT pass rate (by model + overall)
        first_tests = (df_tests.sort_values(["registration", "completedDate"])
                               .groupby("registration", as_index=False).first())
        by_model = (first_tests.groupby(["make", "model"])["result"]
                              .apply(lambda s: (s == "PASSED").mean())
                              .reset_index(name="first_mot_pass_rate")
                              .sort_values("first_mot_pass_rate"))
        overall = pd.DataFrame({
            "metric": ["first_mot_pass_rate_overall"],
            "value": [(first_tests["result"] == "PASSED").mean() if not first_tests.empty else np.nan],
        })
        tables["First MOT Pass Rate (Model)"] = by_model
        tables["First MOT Pass Rate (Overall)"] = overall

        # Average number of fails per car (by model)
        fails_per_car = (df_tests.assign(failed=df_tests["result"].eq("FAILED").astype(int))
                                  .groupby(["registration", "make", "model"], as_index=False)["failed"].sum()
                                  .rename(columns={"failed": "fails_for_this_car"}))
        tables["Avg Fails per Car (Model)"] = (
            fails_per_car.groupby(["make", "model"], as_index=False)["fails_for_this_car"].mean()
                        .rename(columns={"fails_for_this_car": "avg_fails_per_car"})
                        .sort_values("avg_fails_per_car", ascending=False)
        )

        # Age vs pass rate
        age_pass = (df_tests.dropna(subset=["age_years"])
                            .groupby("age_years")["result"]
                            .apply(lambda s: (s == "PASSED").mean())
                            .reset_index(name="pass_rate")
                            .sort_values("age_years"))
        tables["Age vs Pass Rate"] = age_pass

        # Mileage vs pass rate
        df_mileage = df_tests.dropna(subset=["odometer"]).copy()
        if not df_mileage.empty:
            df_mileage["mileage_bin"] = pd.cut(
                df_mileage["odometer"].astype(float),
                bins=MILEAGE_BINS,
                labels=MILEAGE_LABELS,
                include_lowest=True,
                right=False
            )
            mileage_pass = (df_mileage.dropna(subset=["mileage_bin"])
                                     .groupby("mileage_bin")["result"]
                                     .apply(lambda s: (s == "PASSED").mean())
                                     .reset_index(name="pass_rate")
                                     .sort_values("mileage_bin"))
            tables["Mileage vs Pass Rate"] = mileage_pass

        # League tables: makes
        make_stats = df_tests.groupby(["make", "result"]).size().unstack(fill_value=0).reset_index()
        for c in ["PASSED", "FAILED"]:
            if c not in make_stats.columns: make_stats[c] = 0
        make_stats["total_tests"] = make_stats["PASSED"] + make_stats["FAILED"]
        make_stats = make_stats[make_stats["total_tests"] >= MIN_TESTS_PER_MAKE].copy()
        make_stats["pass_rate"] = make_stats["PASSED"] / make_stats["total_tests"]
        tables["League — Makes (Most Reliable)"] = make_stats.sort_values(["pass_rate", "total_tests"], ascending=[False, False])
        tables["League — Makes (Most Unreliable)"] = make_stats.sort_values(["pass_rate", "total_tests"], ascending=[True, False])

        # League tables: models
        model_stats = df_tests.groupby(["make", "model", "result"]).size().unstack(fill_value=0).reset_index()
        for c in ["PASSED", "FAILED"]:
            if c not in model_stats.columns: model_stats[c] = 0
        model_stats["total_tests"] = model_stats["PASSED"] + model_stats["FAILED"]
        model_stats = model_stats[model_stats["total_tests"] >= MIN_TESTS_PER_MODEL].copy()
        model_stats["pass_rate"] = model_stats["PASSED"] / model_stats["total_tests"]
        tables["League — Models (Best)"] = model_stats.sort_values(["pass_rate", "total_tests"], ascending=[False, False])
        tables["League — Models (Worst)"] = model_stats.sort_values(["pass_rate", "total_tests"], ascending=[True, False])

    # Defect-driven tables
    if not df_defects.empty:
        # Most common defect texts (FAILED tests only)
        failed_only = df_defects[df_defects["result"].eq("FAILED")]
        common_defects = (failed_only["text"].fillna("(missing text)").value_counts()
                          .reset_index().rename(columns={"index": "defect_text", "text": "count"}))
        tables["Common Defects (Failed Tests)"] = common_defects

        # Defects by category (counts)
        defects_by_cat = (df_defects.assign(count=1)
                          .groupby(["make", "model", "defect_category"], as_index=False)["count"].sum()
                          .sort_values(["make", "model", "count"], ascending=[True, True, False]))
        tables["Defects by Category (Counts)"] = defects_by_cat

        # Dangerous defect rates (defect-level)
        danger_rate_defect = (df_defects.groupby(["make", "model"])["dangerous"].mean()
                              .reset_index(name="dangerous_defect_rate")
                              .sort_values("dangerous_defect_rate", ascending=False))
        tables["Dangerous Defect Rate (MakeModel)"] = danger_rate_defect

        # Dangerous test rate (any dangerous defect in a test)
        danger_by_test = (df_defects.groupby(["registration", "completedDate"], as_index=False)["dangerous"].max()
                          .rename(columns={"dangerous": "test_had_dangerous_defect"}))
        test_with_flag = (df_tests.merge(danger_by_test, on=["registration", "completedDate"], how="left")
                          .assign(test_had_dangerous_defect=lambda d: d["test_had_dangerous_defect"].fillna(False)))
        dangerous_test_rate = (test_with_flag.groupby(["make", "model"])["test_had_dangerous_defect"].mean()
                               .reset_index(name="dangerous_test_rate")
                               .sort_values("dangerous_test_rate", ascending=False))
        tables["Dangerous Test Rate (MakeModel)"] = dangerous_test_rate

    return tables


# -----------------------------
# Main
# -----------------------------
def main():
    print("Loading JSON…")
    vehicles = load_json(INPUT_JSON)
    if not isinstance(vehicles, list):
        raise ValueError("Expected top-level JSON to be a list of vehicles.")
    print(f"Vehicles loaded: {len(vehicles)}")

    print("Flattening tests…")
    df_tests = flatten_tests(vehicles)
    print(f"Total test rows before date filter: {len(df_tests)}")

    #  DATE FILTER 2ND SEPT 2025
    if not df_tests.empty:
        target_date = pd.to_datetime("2025-09-02").tz_localize("UTC")
        next_day = target_date + pd.Timedelta(days=1)
        mask = (df_tests["completedDate"] >= target_date) & (df_tests["completedDate"] < next_day)
        df_tests = df_tests[mask].copy()
        print(f"Filtered to {len(df_tests)} tests on 2025-09-02")

    print("Flattening defects…")
    df_defects = flatten_defects(df_tests)
    print(f"Defect rows: {len(df_defects)}")

    print("Building tables…")
    tables = build_tables(df_tests, df_defects)

    print(f"Writing Excel → {OUTPUT_XLSX}")
    with pd.ExcelWriter(OUTPUT_XLSX, engine="openpyxl") as writer:
        df_tests.to_excel(writer, sheet_name="__raw_tests", index=False)
        if not df_defects.empty:
            df_defects.to_excel(writer, sheet_name="__raw_defects", index=False)
        for name, df in tables.items():
            sheet = name[:31]  # Excel sheet names max length 31
            df.to_excel(writer, sheet_name=sheet, index=False)

    print("Done")

if __name__ == "__main__":
    main()

