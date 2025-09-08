from datetime import date
from typing import Dict, Any
import requests

def extract_file_listing(base_url: str, headers: Dict[str, str], http_client=requests) -> Dict[str, Any]:
    url = f"{base_url.rstrip('/')}/v1/trade/vehicles/bulk-download"
    r = http_client.get(url, headers=headers, timeout=30)
    r.raise_for_status()
    return r.json()

def pick_delta_for_date(payload: Dict[str, Any], day: date) -> str | None:
    deltas = payload.get("delta") or []
    target = day.isoformat()
    for d in deltas:
        if d.get("fileCreatedOn") == target:
            return d.get("downloadUrl")
    return deltas[-1]["downloadUrl"] if deltas else None

import io, json, gzip, zipfile
from typing import Iterator, Dict, Any

def stream_delta_records(download_url: str, http_client=requests) -> Iterator[Dict[str, Any]]:
    """Download the delta .zip and yield JSON records one by one."""
    r = http_client.get(download_url, stream=True, timeout=30)
    r.raise_for_status()
    content = r.content
    with zipfile.ZipFile(io.BytesIO(content), "r") as z:
        for name in z.namelist():
            if not name.endswith(".json.gz"):
                continue
            with z.open(name, "r") as zipped_member:
                gz_bytes = zipped_member.read()
                with gzip.GzipFile(fileobj=io.BytesIO(gz_bytes), mode="rb") as gz:
                    for line in gz:
                        if not line.strip():
                            continue
                        yield json.loads(line)
