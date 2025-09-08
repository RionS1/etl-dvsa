from datetime import date
from etl_dvsa.extract import extract_file_listing, pick_delta_for_date

class DummyHttp:
    def __init__(self, payload): 
        self.payload = payload
    def get(self, url, headers, timeout):
        assert url.endswith("/v1/trade/vehicles/bulk-download")
        class R:
            def __init__(self, p): self._p = p
            def raise_for_status(self): pass
            def json(self): return self._p
        return R(self.payload)

def test_extract_file_listing_returns_json():
    http = DummyHttp({"bulk": [], "delta": []})
    data = extract_file_listing("https://history.mot.api.gov.uk", headers={"Authorization":"Bearer X"}, http_client=http)
    assert "bulk" in data
    assert "delta" in data

def test_pick_delta_by_exact_date():
    payload = {"delta": [
        {"fileCreatedOn":"2025-01-01","downloadUrl":"u1"},
        {"fileCreatedOn":"2025-01-02","downloadUrl":"u2"},
    ]}
    chosen = pick_delta_for_date(payload, date(2025,1,2))
    assert chosen == "u2"

def test_pick_delta_latest_if_no_exact_match():
    payload = {"delta": [
        {"fileCreatedOn":"2025-01-05","downloadUrl":"u5"},
        {"fileCreatedOn":"2025-01-06","downloadUrl":"u6"},
    ]}
    chosen = pick_delta_for_date(payload, date(2024,12,31))
    assert chosen == "u6"
