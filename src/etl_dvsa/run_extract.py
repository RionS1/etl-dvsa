import os, json
from datetime import datetime, timedelta, timezone, date
import requests
from dotenv import load_dotenv
from etl_dvsa.extract import extract_file_listing, pick_delta_for_date, stream_delta_records

load_dotenv()

print(">>> RUN_EXTRACT.PY IS RUNNING")

BASE_URL = os.getenv("MOT_BASE_URL", "https://history.mot.api.gov.uk")
API_KEY  = os.getenv("MOT_API_KEY")
TOKEN_URL = os.getenv("MOT_TOKEN_URL")
CLIENT_ID = os.getenv("MOT_CLIENT_ID")
CLIENT_SECRET = os.getenv("MOT_CLIENT_SECRET")
SCOPE = os.getenv("MOT_SCOPE", "https://tapi.dvsa.gov.uk/.default")

def get_bearer_header() -> dict:
    """Fetch OAuth2 token using client credentials from .env"""
    data = {
        "grant_type": "client_credentials",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "scope": SCOPE,
    }
    print("DEBUG TOKEN_URL:", TOKEN_URL)
    print("DEBUG CLIENT_ID:", CLIENT_ID)
    print("DEBUG SCOPE:", SCOPE)
    print("DEBUG SECRET length:", len(CLIENT_SECRET) if CLIENT_SECRET else None)

    r = requests.post(
        TOKEN_URL,
        data=data,
        headers={"content-type": "application/x-www-form-urlencoded"},
        timeout=30,
    )

    # print the response if not OK
    if r.status_code != 200:
        print("DEBUG RESPONSE TEXT:", r.text)

    r.raise_for_status()
    tok = r.json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}

def get_target_date() -> date:
    """Pick DVSA_TARGET_DATE (YYYY-MM-DD) or default to yesterday"""
    d = os.getenv("DVSA_TARGET_DATE")
    if d:
        return date.fromisoformat(d)
    return (datetime.now(timezone.utc) - timedelta(days=1)).date()

def main():
    target = get_target_date()
    headers = get_bearer_header()
    headers["X-API-Key"] = API_KEY

    listing = extract_file_listing(BASE_URL, headers)
    url = pick_delta_for_date(listing, target)
    if not url:
        print(f"No delta file for {target}")
        return

    print(f"Downloading delta for {target}...")

    os.makedirs("data", exist_ok=True)
    out_path = f"data/mot_delta_{target}.jsonl"

    n = 0
    MAX = int(os.getenv("DVSA_MAX_RECORDS", "0"))  # cap while testing (0 = no cap)
    with open(out_path, "w", encoding="utf-8") as f:
        for rec in stream_delta_records(url):
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
            if n <= 5:
                print(rec)
            if MAX and n >= MAX:
                print(f"Stopped early at {MAX} records.")
                break

    print(f"Saved {n} records to {out_path}")

if __name__ == "__main__":
    main()

print("DEBUG TOKEN_URL:", TOKEN_URL)
print("DEBUG CLIENT_ID:", CLIENT_ID)
print("DEBUG SCOPE:", SCOPE)
print("DEBUG SECRET length:", len(CLIENT_SECRET) if CLIENT_SECRET else None)
