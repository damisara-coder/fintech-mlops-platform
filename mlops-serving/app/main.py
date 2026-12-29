import asyncio
import json
import os
import random
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

from .model_loader import load_predictor
from .schemas import PredictRequest, PredictResponse

REQUESTS = Counter("predict_requests_total", "Requêtes /predict", ["status"])
UNCERTAIN = Counter("predict_uncertain_total", "Prédictions is_uncertain=true")
LATENCY = Histogram(
    "predict_latency_seconds", "Latence d'inférence",
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0),
)
PREDICT_BY_VERSION = Counter(
    "predict_by_model_version_total", "Prédictions par version de modèle", ["model_version"]
)
MODEL_INFO = Gauge("model_info", "Modèle actuellement servi (1 = actif)", ["model_version"])
EXPLAIN_REQUESTS = Counter("explain_requests_total", "Requêtes /explain", ["status"])


def _warm_up(predictor):
    """Requête à vide pour payer le coût d'initialisation (XGBoost) avant la première
    vraie requête. N'incrémente pas les métriques Prometheus."""
    try:
        feats = {f"V{i}": 0.0 for i in range(1, 29)}
        feats["Amount"] = 0.0
        predictor.predict(PredictRequest(tx_id="warmup", features=feats))
    except Exception:
        pass


def _load_explain_params():
    """Paramètres d'explication (P2.9). Ordre de recherche :
    1. variable EXPLAIN_PARAMS ;
    2. MODEL_URI = chemin local : explain_params.json à côté du modèle ;
    3. MODEL_URI = models:/ ou runs:/ : artefact explain_params.json du run (posé par log_champion.py).
    None si introuvable : /explain répond alors 503."""
    path = os.getenv("EXPLAIN_PARAMS", "").strip()
    if path and Path(path).exists():
        return json.loads(Path(path).read_text(encoding="utf-8"))
    uri = os.getenv("MODEL_URI", "").strip()
    if not uri or uri.lower() == "dummy":
        return None
    if uri.startswith(("models:/", "runs:/")):
        try:
            from .model_loader import _download_json, _resolve_mlflow

            _, run_id = _resolve_mlflow(uri)
            return _download_json(run_id, "explain_params.json") or None
        except Exception:
            return None
    candidate = Path(uri).parent / "explain_params.json"
    if candidate.exists():
        return json.loads(candidate.read_text(encoding="utf-8"))
    return None


@asynccontextmanager
async def lifespan(app: FastAPI):
    predictor = load_predictor()  # chargement unique
    app.state.predictor = predictor
    app.state.explain_params = _load_explain_params()
    if predictor is not None:
        _warm_up(predictor)
        MODEL_INFO.labels(predictor.version).set(1)
    yield


app = FastAPI(title="Fraud ML Serving", version="1.0.0", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    """422 sans l'écho de la valeur reçue : le détail par défaut de FastAPI contient `input`,
    et un NaN / Infinity dans ce champ ferait échouer la sérialisation JSON (erreur 500)."""
    errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.get("/health")
def health(request: Request):
    p = getattr(request.app.state, "predictor", None)
    loaded = p is not None
    body = {
        "status": "ok" if loaded else "unavailable",
        "model_loaded": loaded,
        "model_version": p.version if loaded else None,
    }
    return JSONResponse(status_code=200 if loaded else 503, content=body)


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/admin/reload")
def reload_model(request: Request):
    """Recharge le modèle (relit l'alias MLflow). Désactivé sauf ENABLE_ADMIN=true."""
    if os.getenv("ENABLE_ADMIN", "false").lower() != "true":
        raise HTTPException(status_code=404, detail="not found")
    predictor = load_predictor()
    _warm_up(predictor)
    request.app.state.predictor = predictor
    request.app.state.explain_params = _load_explain_params()
    MODEL_INFO.clear()
    MODEL_INFO.labels(predictor.version).set(1)
    return {"status": "reloaded", "model_version": predictor.version}


@app.post("/explain")
def explain_transaction(req: PredictRequest, request: Request):
    """Explication locale (log-odds calibrés) d'une transaction, pour la file de revue.
    À n'appeler que pour les transactions HUMAN_REVIEW (contrat d'explicabilité, P2.9)."""
    predictor = getattr(request.app.state, "predictor", None)
    stable = getattr(predictor, "stable", predictor)  # avec le canary : le modèle stable
    pipeline = getattr(stable, "model", None)
    params = getattr(request.app.state, "explain_params", None)
    if pipeline is None or params is None:
        EXPLAIN_REQUESTS.labels("unavailable").inc()
        raise HTTPException(
            status_code=503,
            detail="explication indisponible : modèle réel et explain_params.json requis",
        )
    from .explain import explain  # import tardif : xgboost n'est requis que pour cette route

    out = explain(pipeline, req.features.model_dump(), params)
    out["model_version"] = stable.version
    EXPLAIN_REQUESTS.labels("ok").inc()
    return out


@app.post("/predict", response_model=PredictResponse)
async def predict(req: PredictRequest, request: Request):
    # Simulation de pannes pour que P1 teste Resilience4j (désactivée par défaut)
    delay = int(os.getenv("SIMULATE_DELAY_MS", "0"))
    if delay:
        await asyncio.sleep(delay / 1000)
    if random.random() < float(os.getenv("SIMULATE_ERROR_RATE", "0")):
        REQUESTS.labels("error").inc()
        raise HTTPException(status_code=503, detail="simulated failure")

    start = time.perf_counter()
    result = request.app.state.predictor.predict(req)
    elapsed = time.perf_counter() - start

    LATENCY.observe(elapsed)
    REQUESTS.labels("ok").inc()
    PREDICT_BY_VERSION.labels(result["model_version"]).inc()
    if result["is_uncertain"]:
        UNCERTAIN.inc()
    return PredictResponse(**result, latency_ms=int(elapsed * 1000))