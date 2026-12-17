"""Vérifie qu'un package champion se charge ET se comporte comme attendu dans l'environnement COURANT.

Usage (depuis le dossier du package, ou en indiquant son chemin) :
    python verify_package.py
    python verify_package.py chemin/vers/artifacts/champion

À lancer dans l'environnement du serving (P3) AVANT d'intégrer le modèle : c'est le seul moyen de savoir si les
versions de scikit-learn / xgboost / numpy / pandas installées lisent correctement le modèle sérialisé.
Code de sortie : 0 = tout est bon, 1 = au moins un contrôle a échoué.
Dépendances : joblib, pandas, numpy (+ scikit-learn et xgboost pour désérialiser le modèle). Rien d'autre.
"""
import hashlib
import json
import sys
import time

sys.dont_write_bytecode = True        # ne pas créer de __pycache__ dans le package
from importlib import metadata
from pathlib import Path

TOL_P = 1e-5          # écart toléré sur la probabilité brute entre deux environnements
TOL_REF = 1e-9        # écart toléré sur le code de référence (Python pur, doit être exact)

failures, warnings_ = [], []


def ok(msg):
    print(f"  [OK]   {msg}")


def fail(msg):
    failures.append(msg)
    print(f"  [ÉCHEC] {msg}")


def warn(msg):
    warnings_.append(msg)
    print(f"  [ATTENTION] {msg}")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def installed(name):
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def main():
    pkg = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent
    print(f"Package vérifié : {pkg}\n")

    print("1. Intégrité des fichiers (somme de contrôle SHA-256)")
    manifest = json.loads((pkg / "MANIFEST.json").read_text(encoding="utf-8"))
    for name, info in manifest["files"].items():
        f = pkg / name
        if not f.exists():
            fail(f"fichier manquant : {name}")
        elif sha256(f) != info["sha256"]:
            fail(f"{name} a été modifié (somme de contrôle différente)")
    if not failures:
        ok(f"{len(manifest['files'])} fichiers conformes au manifeste")

    meta = json.loads((pkg / "meta.json").read_text(encoding="utf-8"))
    print(f"\n2. Versions des bibliothèques (modèle produit avec, vs installées ici) — modèle : {meta['model_version']}")
    for lib, wanted in meta["versions"].items():
        if lib == "python":
            continue
        have = installed(lib)
        if have is None:
            fail(f"{lib} n'est pas installé (version de production du modèle : {wanted})")
        elif have != wanted:
            warn(f"{lib} : installé {have}, modèle produit avec {wanted}")
        else:
            ok(f"{lib} {have}")

    print("\n3. Chargement du modèle")
    try:
        import joblib
        import numpy as np
        import pandas as pd
        t0 = time.time()
        model = joblib.load(pkg / "model.joblib")
        ok(f"model.joblib chargé en {time.time() - t0:.2f} s")
    except Exception as e:                                         # noqa: BLE001
        fail(f"chargement impossible : {type(e).__name__}: {e}")
        return finish()

    print("\n4. Le modèle redonne les probabilités attendues (échantillon de transactions du lot de test)")
    sample = json.loads((pkg / "verification_sample.json").read_text(encoding="utf-8"))["cases"]
    cols = meta["input_columns"]
    X = pd.DataFrame([[c["features"][k] for k in cols] for c in sample], columns=cols)
    p = model.predict_proba(X)[:, 1]
    expected = np.array([c["expected_p_raw"] for c in sample])
    gap = float(np.max(np.abs(p - expected)))
    (ok if gap < TOL_P else fail)(f"écart maximal sur la probabilité brute : {gap:.2e} (tolérance {TOL_P:g}) sur {len(sample)} transactions")
    if 1e-9 < gap < TOL_P:
        warn("écart non nul mais sous la tolérance : normal si les versions diffèrent légèrement")

    print("\n5. Bloc d'incertitude (code de référence en Python pur)")
    sys.path.insert(0, str(pkg))
    import uncertainty_reference as ref
    params = json.loads((pkg / "uncertainty.json").read_text(encoding="utf-8"))["params"]
    bad = 0
    for c in sample:
        out, exp = ref.apply(c["expected_p_raw"], params), c["expected"]
        same = (out["is_uncertain"] == exp["is_uncertain"] and out["decision"] == exp["decision"] and out["prediction"] == exp["prediction"]
                and abs(out["probability"] - exp["probability"]) < TOL_REF and abs(out["uncertainty_score"] - exp["uncertainty_score"]) < TOL_REF
                and all(abs(a - b) < TOL_REF for a, b in zip(out["interval"], exp["interval"])))
        bad += not same
    (ok if bad == 0 else fail)(f"{len(sample) - bad}/{len(sample)} résultats identiques à ceux attendus (échantillon de vérification)")
    golden = json.loads((pkg / "golden_cases.json").read_text(encoding="utf-8"))["cases"]
    badg = sum(not (ref.apply(g["input_probability"], params)["decision"] == g["expected"]["decision"]
                    and abs(ref.apply(g["input_probability"], params)["uncertainty_score"] - g["expected"]["uncertainty_score"]) < TOL_REF) for g in golden)
    (ok if badg == 0 else fail)(f"{len(golden) - badg}/{len(golden)} cas « golden » reproduits")

    print("\n6. De bout en bout (modèle puis incertitude) : mêmes décisions que prévu")
    flips = sum(ref.apply(float(pi), params)["decision"] != c["expected"]["decision"] for pi, c in zip(p, sample))
    (ok if flips == 0 else fail)(f"{len(sample) - flips}/{len(sample)} décisions identiques")

    print("\n7. Transactions de démonstration (simulateur)")
    for d in json.loads((pkg / "demo_transactions.json").read_text(encoding="utf-8"))["transactions"]:
        row = pd.DataFrame([[d["features"][k] for k in cols]], columns=cols)
        out = ref.apply(float(model.predict_proba(row)[:, 1][0]), params)
        (ok if out["decision"] == d["expected"]["decision"] else fail)(f"{d['scenario']:<9} -> {out['decision']} (attendu {d['expected']['decision']}, incertitude {out['uncertainty_score']:.2f})")
    return finish()


def finish():
    print("\n" + "=" * 70)
    if failures:
        print(f"RÉSULTAT : ÉCHEC ({len(failures)} contrôle(s) en échec)")
        for m in failures:
            print("  -", m)
        return 1
    print("RÉSULTAT : TOUT EST BON" + (f" ({len(warnings_)} avertissement(s) : voir ci-dessus)" if warnings_ else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
