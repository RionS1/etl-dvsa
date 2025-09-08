import os
import psycopg2
from dotenv import load_dotenv

# Load env
load_dotenv()

PG_HOST = os.getenv("PG_HOST")
PG_PORT = os.getenv("PG_PORT")
PG_DB = os.getenv("PG_DB")
PG_USER = os.getenv("PG_USER")
PG_PASSWORD = os.getenv("PG_PASSWORD")

SCHEMA = "de_2506_a"

def get_connection():
    return psycopg2.connect(
        host=PG_HOST, port=PG_PORT,
        dbname=PG_DB, user=PG_USER, password=PG_PASSWORD
    )

def main():
    conn = get_connection()
    cur = conn.cursor()

    for table in ["rion_vehicles", "rion_tests", "rion_defects"]:
        cur.execute(f"SELECT COUNT(*) FROM {SCHEMA}.{table}")
        count = cur.fetchone()[0]
        print(f"{table}: {count} rows")

    cur.close()
    conn.close()

if __name__ == "__main__":
    main()
