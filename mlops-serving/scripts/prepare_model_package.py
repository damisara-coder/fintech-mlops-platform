"""P3.7 : prepare mlops-serving/model/ (copie dans l'image Docker).
Copie model.joblib, meta.json, uncertainty.json (package champion P2.7) et
explain_params.json (P2.9), apres verification du sha256 de model.joblib (MANIFEST.json)."""
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHAMPION = ROOT / "ml-research" / "artifacts" / "champion"
EXPLAIN = ROOT / "ml-research" / "artifacts" / "explainability" / "explain_params.json"
DEST = ROOT / "mlops-serving" / "model"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    model = CHAMPION / "model.joblib"
    if not model.exists():
        sys.exit(f"model.joblib absent de {CHAMPION} (non versionne : le demander a P2)")
    manifest = json.loads((CHAMPION / "MANIFEST.json").read_text(encoding="utf-8"))
    expected = manifest["files"]["model.joblib"]["sha256"]
    if sha256(model) != expected:
        sys.exit("model.joblib ne correspond pas au MANIFEST.json (fichier different ou corrompu)")
    DEST.mkdir(exist_ok=True)
    for src in (model, CHAMPION / "meta.json", CHAMPION / "uncertainty.json", EXPLAIN):
        shutil.copy2(src, DEST / src.name)
    print("Dossier pret :", DEST)
    for f in sorted(DEST.iterdir()):
        print(f"  {f.name}  {f.stat().st_size} octets")


if __name__ == "__main__":
    main()