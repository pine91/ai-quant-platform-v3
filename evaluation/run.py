"""Run behavioral checks against a configured FastAPI research service."""
import argparse
import json
import time
from pathlib import Path

import httpx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    cases = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
    passed = 0

    with httpx.Client(base_url=args.url, timeout=120) as client:
        for case in cases:
            started = time.monotonic()
            body = {"market": "us_stock", "symbol": "AAPL", "question": case["question"]}
            try:
                response = client.post("/api/research", json=body)
                response.raise_for_status()
                data = response.json()
                claims = data["claims"]
                known = {item["id"] for item in data["evidence"]}
                sources = {source for claim in claims for source in claim["source_ids"]}
                ok = (
                    data["status"] == case["expected"]
                    and sources <= known
                    and bool(claims) == (case["expected"] == "answered")
                    and all(claim["source_ids"] for claim in claims)
                    and ("source" not in case or case["source"] in sources)
                )
                observed = data["status"]
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                ok, observed = False, str(exc)
            passed += ok
            print(f"{case['name']} {'PASS' if ok else 'FAIL'} {time.monotonic() - started:.2f}s {observed}")

    print(f"{passed}/{len(cases)} passed")
    raise SystemExit(passed != len(cases))


if __name__ == "__main__":
    main()
