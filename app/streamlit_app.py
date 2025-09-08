import os
import pandas as pd
import streamlit as st
from sqlalchemy import create_engine
from dotenv import load_dotenv

load_dotenv()

PG_HOST = os.getenv("PG_HOST")
PG_PORT = os.getenv("PG_PORT")
PG_DB = os.getenv("PG_DB")
PG_USER = os.getenv("PG_USER")
PG_PASSWORD = os.getenv("PG_PASSWORD")
SCHEMA = "de_2506_a"

engine = create_engine(
    f"postgresql+psycopg2://{PG_USER}:{PG_PASSWORD}@{PG_HOST}:{PG_PORT}/{PG_DB}"
)

# Whitelist brands
KNOWN_BRANDS = [
    "FORD", "VAUXHALL", "OPEL", "RENAULT", "PEUGEOT", "CITROEN", "FIAT", "SEAT", "SKODA",
    "VOLKSWAGEN", "VW", "TOYOTA", "HONDA", "NISSAN", "MAZDA", "MITSUBISHI", "HYUNDAI", "KIA",
    "AUDI", "BMW", "MERCEDES-BENZ", "MERCEDES", "VOLVO", "MINI",
    "PORSCHE", "JAGUAR", "LAND ROVER", "RANGE ROVER", "ASTON MARTIN", "BENTLEY",
    "ROLLS-ROYCE", "MASERATI", "FERRARI", "LAMBORGHINI", "LOTUS", "ALFA ROMEO",
    "CHEVROLET", "CHRYSLER", "DODGE", "JEEP", "CADILLAC", "TESLA",
    "SUZUKI", "SUBARU", "SAAB", "DAIHATSU"
]

whitelist = "(" + ",".join([f"'{m}'" for m in KNOWN_BRANDS]) + ")"

st.title("MOT Stats Dash - 02 - 09 - 2025")

# Sidebar: dropdown of makes
makes_df = pd.read_sql(f"SELECT DISTINCT make FROM {SCHEMA}.rion_tests WHERE make IN {whitelist}", engine)
available_makes = sorted([m for m in makes_df["make"].dropna().unique()])
selected_make = st.sidebar.selectbox("Choose a make:", ["All"] + available_makes)

tabs = st.tabs([
    "Pass/Fail Rates",
    "First MOT Pass Rate",
    "Avg Fails per Car",
    "Age vs Pass Rate",
    "Mileage vs Pass Rate",
    "League Tables"
])

# Add WHERE clause depending on dropdown
make_clause = f"make IN {whitelist}"
if selected_make != "All":
    make_clause = f"make = '{selected_make}'"

#  Tab 1: Pass/Fail Rates
with tabs[0]:
    query = f"""
    SELECT make,
           SUM(CASE WHEN test_result = 'PASSED' THEN 1 ELSE 0 END) AS passed,
           SUM(CASE WHEN test_result = 'FAILED' THEN 1 ELSE 0 END) AS failed,
           COUNT(*) AS total_tests,
           ROUND(SUM(CASE WHEN test_result = 'PASSED' THEN 1 ELSE 0 END)::numeric / COUNT(*) * 100, 2) AS pass_rate
    FROM {SCHEMA}.rion_tests
    WHERE {make_clause}
    GROUP BY make
    ORDER BY pass_rate ASC, total_tests DESC;
    """
    df = pd.read_sql(query, engine)
    st.dataframe(df)
    if not df.empty:
        st.bar_chart(df.set_index("make")["pass_rate"])

#  Tab 2: First MOT Pass Rate
with tabs[1]:
    query = f"""
    WITH first_tests AS (
        SELECT registration, MIN(completed_date) AS first_date
        FROM {SCHEMA}.rion_tests
        GROUP BY registration
    )
    SELECT t.make,
           ROUND(SUM(CASE WHEN t.test_result = 'PASSED' THEN 1 ELSE 0 END)::numeric / COUNT(*) * 100, 2) AS first_pass_rate,
           COUNT(*) AS num_first_tests
    FROM {SCHEMA}.rion_tests t
    JOIN first_tests f ON t.registration = f.registration AND t.completed_date = f.first_date
    WHERE {make_clause}
    GROUP BY t.make
    ORDER BY first_pass_rate ASC, num_first_tests DESC;
    """
    df = pd.read_sql(query, engine)
    st.dataframe(df)

#  Tab 3: Avg Fails per Car
with tabs[2]:
    query = f"""
    SELECT make,
           ROUND(AVG(fails), 2) AS avg_fails_per_car
    FROM (
        SELECT registration, make,
               SUM(CASE WHEN test_result = 'FAILED' THEN 1 ELSE 0 END) AS fails
        FROM {SCHEMA}.rion_tests
        GROUP BY registration, make
    ) sub
    WHERE {make_clause}
    GROUP BY make
    ORDER BY avg_fails_per_car DESC;
    """
    df = pd.read_sql(query, engine)
    st.dataframe(df)

#  Tab 4: Age vs Pass Rate
with tabs[3]:
    query = f"""
    WITH first_dates AS (
        SELECT registration, MIN(completed_date) AS first_date
        FROM {SCHEMA}.rion_tests
        GROUP BY registration
    )
    SELECT ROUND(EXTRACT(YEAR FROM t.completed_date) - EXTRACT(YEAR FROM f.first_date)) AS age,
           ROUND(SUM(CASE WHEN t.test_result = 'PASSED' THEN 1 ELSE 0 END)::numeric / COUNT(*) * 100, 2) AS pass_rate
    FROM {SCHEMA}.rion_tests t
    JOIN first_dates f ON t.registration = f.registration
    WHERE {make_clause}
    GROUP BY age
    ORDER BY age;
    """
    df = pd.read_sql(query, engine)
    if not df.empty:
        st.bar_chart(df.set_index("age")["pass_rate"])

#  Tab 5: Mileage vs Pass Rate
with tabs[4]:
    query = f"""
    WITH mileage AS (
        SELECT CASE
                 WHEN odometer_value < 20000 THEN '0-20k'
                 WHEN odometer_value < 40000 THEN '20-40k'
                 WHEN odometer_value < 60000 THEN '40-60k'
                 WHEN odometer_value < 80000 THEN '60-80k'
                 WHEN odometer_value < 100000 THEN '80-100k'
                 WHEN odometer_value < 125000 THEN '100-125k'
                 WHEN odometer_value < 150000 THEN '125-150k'
                 WHEN odometer_value < 200000 THEN '150-200k'
                 ELSE '200k+'
               END AS mileage_band,
               test_result
        FROM {SCHEMA}.rion_tests
        WHERE {make_clause}
          AND odometer_value IS NOT NULL
    )
    SELECT mileage_band,
           ROUND(SUM(CASE WHEN test_result = 'PASSED' THEN 1 ELSE 0 END)::numeric / COUNT(*) * 100, 2) AS pass_rate,
           COUNT(*) AS num_tests
    FROM mileage
    GROUP BY mileage_band
    ORDER BY CASE mileage_band
        WHEN '0-20k' THEN 1
        WHEN '20-40k' THEN 2
        WHEN '40-60k' THEN 3
        WHEN '60-80k' THEN 4
        WHEN '80-100k' THEN 5
        WHEN '100-125k' THEN 6
        WHEN '125-150k' THEN 7
        WHEN '150-200k' THEN 8
        WHEN '200k+' THEN 9
    END;
    """
    df = pd.read_sql(query, engine)
    st.dataframe(df)
    if not df.empty:
        st.bar_chart(df.set_index("mileage_band")["pass_rate"])

#  Tab 6: League Tables
with tabs[5]:
    st.write("### Most Reliable Makes")
    query = f"""
    SELECT make,
           ROUND(SUM(CASE WHEN test_result = 'PASSED' THEN 1 ELSE 0 END)::numeric / COUNT(*) * 100, 2) AS pass_rate,
           COUNT(*) AS total_tests
    FROM {SCHEMA}.rion_tests
    WHERE make IN {whitelist}
    GROUP BY make
    HAVING COUNT(*) > 1000
    ORDER BY pass_rate DESC
    LIMIT 15;
    """
    st.dataframe(pd.read_sql(query, engine))

    st.write("### Least Reliable Makes")
    query = f"""
    SELECT make,
           ROUND(SUM(CASE WHEN test_result = 'PASSED' THEN 1 ELSE 0 END)::numeric / COUNT(*) * 100, 2) AS pass_rate,
           COUNT(*) AS total_tests
    FROM {SCHEMA}.rion_tests
    WHERE make IN {whitelist}
    GROUP BY make
    HAVING COUNT(*) > 1000
    ORDER BY pass_rate ASC
    LIMIT 15;
    """
    st.dataframe(pd.read_sql(query, engine))
