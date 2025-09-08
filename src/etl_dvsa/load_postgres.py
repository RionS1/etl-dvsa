import os
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
from dotenv import load_dotenv
from pathlib import Path
import hashlib

# Load env
load_dotenv()

PG_HOST = os.getenv("PG_HOST")
PG_PORT = os.getenv("PG_PORT")
PG_DB = os.getenv("PG_DB")
PG_USER = os.getenv("PG_USER")
PG_PASSWORD = os.getenv("PG_PASSWORD")

SCHEMA = "de_2506_a"
DATA_DIR = Path("data/transformed")

def get_connection():
    return psycopg2.connect(
        host=PG_HOST, port=PG_PORT,
        dbname=PG_DB, user=PG_USER, password=PG_PASSWORD
    )

def create_tables(conn):
    cur = conn.cursor()
    cur.execute(f"""
    CREATE TABLE IF NOT EXISTS {SCHEMA}.rion_vehicles (
        registration TEXT PRIMARY KEY,
        make TEXT,
        model TEXT,
        first_used_date DATE
    );
    CREATE TABLE IF NOT EXISTS {SCHEMA}.rion_tests (
        test_id TEXT PRIMARY KEY,
        registration TEXT REFERENCES {SCHEMA}.rion_vehicles(registration),
        make TEXT,
        model TEXT,
        completed_date DATE,
        test_result TEXT,
        odometer_value NUMERIC,
        odometer_unit TEXT,
        expiry_date DATE
    );
    CREATE TABLE IF NOT EXISTS {SCHEMA}.rion_defects (
        defect_id SERIAL PRIMARY KEY,
        test_id TEXT REFERENCES {SCHEMA}.rion_tests(test_id),
        type TEXT,
        dangerous BOOLEAN,
        text TEXT
    );
    """)
    conn.commit()
    cur.close()

def load_csv_to_table(conn, csv_path, table_name, columns, rename_map=None):
    df = pd.read_csv(csv_path)
    if df.empty:
        print(f" Skipping {table_name}, CSV is empty.")
        return

    if rename_map:
        df = df.rename(columns=rename_map)

    # 🔹 Generate synthetic test_id if missing
    if "test_id" in df.columns:
        def make_id(row):
            if pd.notnull(row.get("test_id")):
                return str(row["test_id"])
            key = f"{row.get('registration','')}_{row.get('completed_date','')}"
            return hashlib.md5(key.encode()).hexdigest()
        df["test_id"] = df.apply(make_id, axis=1)

    print(f"\nDEBUG loading {csv_path}")
    print("Columns after rename:", df.columns.tolist())
    print("Sample row:", df.head(1).to_dict("records"))

    # Convert to native Python types
    records = df.where(pd.notnull(df), None).to_dict("records")
    values = [tuple(r.get(col) for col in columns) for r in records]

    cur = conn.cursor()
    sql = f"INSERT INTO {SCHEMA}.{table_name} ({','.join(columns)}) VALUES %s ON CONFLICT DO NOTHING"
    execute_values(cur, sql, values)
    conn.commit()
    cur.close()
    print(f" Loaded {len(values)} rows into {SCHEMA}.{table_name}")

def main():
    conn = get_connection()
    create_tables(conn)

    load_csv_to_table(
        conn, DATA_DIR / "vehicles.csv",
        "rion_vehicles",
        ["registration","make","model","first_used_date"],
        rename_map={"firstUsedDate": "first_used_date"}
    )

    load_csv_to_table(
        conn, DATA_DIR / "tests.csv",
        "rion_tests",
        ["test_id","registration","make","model","completed_date","test_result","odometer_value","odometer_unit","expiry_date"],
        rename_map={
            "testId": "test_id",
            "completedDate": "completed_date",
            "testResult": "test_result",
            "odometerValue": "odometer_value",
            "odometerUnit": "odometer_unit",
            "expiryDate": "expiry_date"
        }
    )

    defects_path = DATA_DIR / "defects.csv"
    if defects_path.exists() and defects_path.stat().st_size > 0:
        load_csv_to_table(
            conn, defects_path,
            "rion_defects",
            ["test_id","type","dangerous","text"],
            rename_map={"testId": "test_id"}
        )

    conn.close()
    print("All done, data is now in Postgres!")

if __name__ == "__main__":
    main()
