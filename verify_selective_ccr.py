"""Exercise isolated CCR write, fresh-process recovery, concurrency and expiry."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from selective_ccr import SelectiveCCR


def process(operation, database, *args):
    run = subprocess.run([sys.executable, "-B", __file__, operation, str(database), *args],
                         check=True, capture_output=True, text=True, timeout=30)
    return json.loads(run.stdout)


def main():
    with tempfile.TemporaryDirectory(prefix="phase1c-ccr-") as path:
        root = Path(path)
        original = json.dumps([{"event": i, "severity": "critical" if i in (79, 151) else "info",
                                "detail": "Système check stable"} for i in range(200)],
                              ensure_ascii=False, indent=2)
        source = root / "fixture.json"
        source.write_text(original, encoding="utf-8")
        database = root / "audit.db"
        saved = process("write", database, str(source))
        locator = json.dumps(saved["locator"])
        assert saved["critical_preserved"] and saved["pass_through_preserved"]
        matches = process("read", database, locator)
        assert matches["sha256"] == hashlib.sha256(original.encode()).hexdigest()
        with ThreadPoolExecutor(max_workers=4) as pool:
            concurrent = list(pool.map(lambda _: process("read", database, locator), range(8)))
        assert concurrent == [matches] * 8
        expired = process("write", root / "expiry.db", str(source), "1")
        time.sleep(1.1)
        assert process("read", root / "expiry.db", json.dumps(expired["locator"]))["missing"]
        corrupt = {**saved["locator"], "sha256": "0" * 64}
        assert process("read", database, json.dumps(corrupt))["integrity_failure"]
        report = {
            "original_bytes": len(original.encode()),
            "preview_bytes": saved["preview_bytes"],
            "exact_after_fresh_process": True,
            "critical_preserved_in_preview": True,
            "concurrent_fresh_process_reads": len(concurrent),
            "expiry_fails_closed": True,
            "unknown_content_passed_through_exactly": True,
            "invalid_digest_rejected": True,
            "provider_requests": 0,
        }
        print(json.dumps(report))


if __name__ == "__main__":
    if len(sys.argv) == 1:
        main()
    else:
        command, database, argument, *ttl = sys.argv[1:]
        ccr = SelectiveCCR(Path(database), ttl_seconds=int(ttl[0]) if ttl else 3600)
        if command == "write":
            data = Path(argument).read_text(encoding="utf-8")
            preview, locator = ccr.compact(data)
            seen = {row["event"] for row in json.loads(preview)}
            print(json.dumps({"locator": locator, "preview_bytes": len(preview.encode()),
                              "critical_preserved": {79,151} <= seen,
                              "pass_through_preserved": ccr.compact("unknown") == ("unknown", None)}))
        else:
            try:
                original = ccr.recover(json.loads(argument))
                print(json.dumps({"sha256": hashlib.sha256(original.encode()).hexdigest()}))
            except LookupError:
                print(json.dumps({"missing": True}))
            except ValueError:
                print(json.dumps({"integrity_failure": True}))
