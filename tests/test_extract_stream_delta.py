from etl_dvsa.extract import stream_delta_records
import io, json, gzip, zipfile

def build_zip_with_jsonl(records_list):
    """helper: build a fake zip -> gz -> jsonl structure in memory"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for i, recs in enumerate(records_list):
            inner = io.BytesIO()
            with gzip.GzipFile(fileobj=inner, mode="wb") as gz:
                for r in recs:
                    line = (json.dumps(r) + "\n").encode("utf-8")
                    gz.write(line)
            z.writestr(f"part{i}.json.gz", inner.getvalue())
    buf.seek(0)
    return buf.getvalue()

class DummyHttp:
    def __init__(self, content_bytes):
        self.content = content_bytes
    def get(self, url, stream, timeout, headers=None):
        class R:
            def __init__(self, content): self._content=content
            def raise_for_status(self): pass
            @property
            def content(self): return self._content
        return R(self.content)

def test_stream_delta_records_reads_zip_and_yields_json():
    zip_bytes = build_zip_with_jsonl([
        [{"registration":"AB12CDE","make":"FORD"}],
        [{"registration":"ZZ99YYY","make":"AUDI"}],
    ])
    http = DummyHttp(zip_bytes)
    items = list(stream_delta_records("https://signed.s3/url.zip", http_client=http))
    assert items[0]["registration"] == "AB12CDE"
    assert items[1]["make"] == "AUDI"
    assert len(items) == 2
