"""P3.8 : benchmark de latence de POST /predict (et /explain avec --explain).

Usage (API lancee sur le champion) :
    python scripts/benchmark_latency.py
    python scripts/benchmark_latency.py -n 500 --workers 1 4 8 --out benchmark_latency.json
Les requetes rejouent les transactions de verification_sample.json (champion P2.7).
La latence mesuree est celle du client (HTTP inclus), sur localhost.
"""
import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

COLS = [f"V{i}" for i in range(1, 29)] + ["Amount"]
SAMPLE = (Path(__file__).resolve().parents[2] / "ml-research" / "artifacts"
          / "champion" / "verification_sample.json")
SLO_P95_MS = 120.0


def load_payloads():
    cases = json.loads(SAMPLE.read_text(encoding="utf-8"))["cases"]
    return [{"tx_id": f"BENCH-{i}", "features": {k: c["features"][k] for k in COLS}}
            for i, c in enumerate(cases)]


def percentile(sorted_vals, q):
    return sorted_vals[min(len(sorted_vals) - 1, int(round(q * (len(sorted_vals) - 1))))]


def run(url, path, payloads, n, workers):
    def one(i):
        t0 = time.perf_counter()
        try:
            ok = client.post(url + path, json=payloads[i % len(payloads)]).status_code == 200
        except Exception:
            ok = False
        return (time.perf_counter() - t0) * 1000, ok

    with httpx.Client(timeout=5.0, limits=httpx.Limits(max_connections=workers)) as client:
        for i in range(20):  # chauffe, non comptee
            one(i)
        start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(one, range(n)))
        wall = time.perf_counter() - start

    lat = sorted(ms for ms, ok in results if ok)
    errors = sum(1 for _, ok in results if not ok)
    if not lat:
        return {"path": path, "workers": workers, "n": n, "errors": errors}
    return {
        "path": path, "workers": workers, "n": n, "errors": errors,
        "throughput_rps": round(n / wall, 1),
        "median_ms": round(percentile(lat, 0.50), 1),
        "p95_ms": round(percentile(lat, 0.95), 1),
        "p99_ms": round(percentile(lat, 0.99), 1),
        "max_ms": round(lat[-1], 1),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("-n", type=int, default=300, help="requetes par palier")
    ap.add_argument("--workers", type=int, nargs="+", default=[1, 4])
    ap.add_argument("--explain", action="store_true", help="mesure aussi /explain")
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    payloads = load_payloads()
    rows = []
    for path in ["/predict"] + (["/explain"] if a.explain else []):
        for w in a.workers:
            rows.append(run(a.url, path, payloads, a.n, w))

    print(f"{'route':<10}{'clients':>8}{'req/s':>9}{'median':>9}{'p95':>8}{'p99':>8}{'max':>8}{'erreurs':>9}")
    for r in rows:
        if "median_ms" not in r:
            print(f"{r['path']:<10}{r['workers']:>8}   aucune reponse valide ({r['errors']} erreurs)")
            continue
        print(f"{r['path']:<10}{r['workers']:>8}{r['throughput_rps']:>9}{r['median_ms']:>9}"
              f"{r['p95_ms']:>8}{r['p99_ms']:>8}{r['max_ms']:>8}{r['errors']:>9}")
    worst = max((r.get("p95_ms", 0) for r in rows if r["path"] == "/predict"), default=0)
    print(f"\nSLO p95 < {SLO_P95_MS:.0f} ms sur /predict : "
          f"{'RESPECTE' if worst < SLO_P95_MS else 'NON RESPECTE'} (pire p95 = {worst} ms)")
    if a.out:
        Path(a.out).write_text(json.dumps(rows, indent=2), encoding="utf-8")
        print("Resultats ecrits dans", a.out)


if __name__ == "__main__":
    main()