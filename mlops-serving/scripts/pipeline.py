"""Pipeline reproductible (T5) : une commande, du package de P2 au modele servi depuis le Registry.

    python scripts/pipeline.py                      # toutes les etapes (serveur MLflow demarre)
    python scripts/pipeline.py --steps check smoke  # certaines etapes seulement

Etapes : check (package champion conforme au MANIFEST), benchmark (P2.4 -> MLflow),
stats (P2.5 -> MLflow), champion (P2.7 -> Registry, alias production),
smoke (charge models:/fraud-model@production et rejoue les 3 transactions de demo).
Chaque execution ajoute des runs et une nouvelle version du modele 'fraud-model'.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
SERVING = ROOT / "mlops-serving"
CHAMPION = ROOT / "ml-research" / "artifacts" / "champion"
TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000")
TEXT_SUFFIXES = {".py", ".json", ".md", ".txt"}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_package():
    """Compare les fichiers du package champion au MANIFEST.json de P2.
    Les fichiers texte sont aussi compares avec les fins de ligne normalisees (Git sous Windows)."""
    manifest = json.loads((CHAMPION / "MANIFEST.json").read_text(encoding="utf-8"))["files"]
    bad = []
    for name, info in manifest.items():
        f = CHAMPION / name
        if not f.exists():
            bad.append(f"{name} : manquant")
            continue
        raw = f.read_bytes()
        ok = _sha(raw) == info["sha256"]
        if not ok and f.suffix in TEXT_SUFFIXES:
            ok = _sha(raw.replace(b"\r\n", b"\n")) == info["sha256"]
        if not ok:
            bad.append(f"{name} : somme de controle differente")
    if bad:
        raise SystemExit("Package champion invalide :\n  " + "\n  ".join(bad))
    print(f"Package champion conforme au MANIFEST ({len(manifest)} fichiers)")


def check_mlflow():
    try:
        urlopen(TRACKING_URI.rstrip("/") + "/health", timeout=5)
    except HTTPError:
        pass  # le serveur repond : il est joignable
    except Exception as e:
        raise SystemExit(f"Serveur MLflow injoignable ({TRACKING_URI}) : {e}\n"
                         "Le demarrer d'abord (README, section 6).")


def run_script(name: str):
    rc = subprocess.run([sys.executable, str(SERVING / "scripts" / name)], cwd=SERVING).returncode
    if rc != 0:
        raise SystemExit(f"Etape echouee : {name} (code {rc})")


def smoke():
    """Charge le modele depuis le Registry et verifie les decisions des 3 transactions de demo."""
    sys.path.insert(0, str(SERVING))
    os.environ["MODEL_URI"] = "models:/fraud-model@production"
    os.environ["MLFLOW_TRACKING_URI"] = TRACKING_URI
    os.environ.pop("CANARY_URI", None)
    os.environ.pop("CANARY_PERCENT", None)
    from app.model_loader import load_predictor
    from app.schemas import PredictRequest
    from app.uncertainty import decision

    predictor = load_predictor()
    rule = predictor.uncertainty_params["decision_rule"]
    demos = json.loads((CHAMPION / "demo_transactions.json").read_text(encoding="utf-8"))["transactions"]
    bad = []
    for d in demos:
        feats = {c: d["features"][c] for c in predictor.columns}
        out = predictor.predict(PredictRequest(tx_id="PIPELINE", features=feats))
        got = decision(out["probability"], out["is_uncertain"], rule)
        print(f"  {d['scenario']:<10} -> {got} (attendu {d['expected']['decision']})")
        if got != d["expected"]["decision"]:
            bad.append(d["scenario"])
    if bad:
        raise SystemExit("Verification du modele servi en echec : " + ", ".join(bad))
    print(f"Modele servi depuis le Registry : {predictor.version}")


STEPS = {
    "check": ("Verification du package champion", check_package),
    "benchmark": ("Benchmark P2.4 -> MLflow", lambda: run_script("log_benchmark.py")),
    "stats": ("Validation statistique P2.5 -> MLflow", lambda: run_script("log_stat_validation.py")),
    "champion": ("Champion P2.7 -> Registry (alias production)", lambda: run_script("log_champion.py")),
    "smoke": ("Verification du modele servi", smoke),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--steps", nargs="+", choices=list(STEPS), default=list(STEPS))
    args = ap.parse_args()
    selected = [k for k in STEPS if k in args.steps]
    if any(k != "check" for k in selected):
        check_mlflow()
    t0 = time.time()
    for i, key in enumerate(selected, 1):
        label, fn = STEPS[key]
        print(f"\n[{i}/{len(selected)}] {label}")
        fn()
    print(f"\nPipeline termine en {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()