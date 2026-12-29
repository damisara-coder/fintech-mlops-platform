# FinTech MLOps Platform — Kubernetes, HA, Monitoring & DevSecOps

## 1. Architecture (`fintech` & `monitoring` namespaces)
- **Microservices (`fintech`)**: `auth-service` (`8081`), `customer-service` (`8082`), `transaction-service` (`8083`), `risk-service` (`8084`), `notification-service` (`8085`), `audit-service` (`8086`), and `ml-service` (`8000`).
- **High Availability & Rollouts**: `RollingUpdate` strategy (`maxSurge: 1`, `maxUnavailable: 0`), `readinessProbe` / `livenessProbe`, and multi-replica deployments on `risk-service` and `transaction-service`.
- **Autoscaling & Ingress**: `HorizontalPodAutoscaler` (`minReplicas: 2`, `maxReplicas: 6`, target CPU `60%`) in `devops-k8s/k8s/common/hpa.yaml`, and `Ingress` (`fintech-ingress` via `ingress-nginx`) in `devops-k8s/k8s/common/ingress.yaml`.
- **Observability (`monitoring`)**: Prometheus scraping `/actuator/prometheus` and Grafana dashboards.

## 2. Deployment Guide
### Prerequisites
- Docker, `kind`, and `kubectl` installed locally.

### Deploy Platform & HA Resources
```bash
# Deploy core services and monitoring stack
./devops-k8s/deploy.sh

# Apply HPA and Ingress manifests
kubectl apply -f devops-k8s/k8s/common/hpa.yaml
kubectl apply -f devops-k8s/k8s/common/ingress.yaml

# Apply Prometheus alert rules and restart Prometheus
kubectl apply -f devops-k8s/monitoring/prometheus.yaml
kubectl rollout restart deployment/prometheus -n monitoring
```

## 3. Monitoring & Alerting
- **Alert Rules (`devops-k8s/monitoring/alerts.yaml`)**:
  - `HighCPUUsage` (`> 80%`)
  - `HighHTTPLatency` (`P95 > 2s`)
  - `HighErrorRate` (`5xx > 5%`)
  - `HighMLUncertaintyRatio` (`> 2%`)
  - `TargetDown` (`up == 0`)
- **Grafana Dashboards (`devops-k8s/monitoring/dashboards/`)**: `fintech-services.json`, `ha-hpa-load.json`, and `ml-uncertainty.json`.
- **Local Access**:
  ```bash
  kubectl -n monitoring port-forward svc/grafana 3000:3000
  kubectl -n monitoring port-forward svc/prometheus 9090:9090
  ```

## 4. Load & Resilience Testing
- **Load Test (`devops-k8s/k6/load.js`)** (threshold `p(95) < 2000ms`):
  ```bash
  kubectl -n fintech port-forward svc/risk-service 8084:8084 >/dev/null 2>&1 &
  docker run --rm -i --add-host=host.docker.internal:host-gateway \
    -e TARGET_URL=[http://host.docker.internal:8084](http://host.docker.internal:8084) \
    grafana/k6 run - < devops-k8s/k6/load.js
  ```
- **Chaos Resilience (Pod Deletion)**:
  ```bash
  POD=$(kubectl get pods -n fintech -l app=risk-service -o jsonpath='{.items[0].metadata.name}')
  kubectl delete pod -n fintech "$POD"
  kubectl wait -n fintech --for=condition=ready pod -l app=risk-service --timeout=60s
  ```

## 5. Operations & Demo Runbook
- **Quick Health & Demo Check**:
  ```bash
  ./devops-k8s/demo.sh
  ```
- **Troubleshooting & Rollback Commands**:
  ```bash
  kubectl get pods,hpa,ingress -n fintech
  kubectl logs -n fintech -l app=risk-service --tail=100
  kubectl rollout status deployment/risk-service -n fintech
  kubectl rollout undo deployment/risk-service -n fintech
  ```
## Local Kind Access, Frontend Manifest & DB Guardrails

- **Local ingress access:** The `fintech-control-plane` Kind node exposes only `6443/tcp` (no `extraPortMappings` on `80/443`). Use `kubectl port-forward -n ingress-nginx svc/ingress-nginx-controller 8080:80` to verify `/`, `/api`, and `/ws`, or `kubectl port-forward -n fintech svc/frontend 8088:80` for `/healthz`.
- **Frontend manifest:** Deployed from `devops-k8s/k8s/frontend/frontend.yaml` (`fintech-frontend:latest` loaded into Kind with `VITE_USE_MOCKS=false`, `VITE_API_URL=/`, `VITE_WS_URL=/ws/tx`, `VITE_GRAFANA_URL=http://localhost:3000`).
- **PostgreSQL connection guardrails:** Keep `risk-service` and `transaction-service` at `1`–`2` replicas during rollouts and cap HikariCP pool sizes / check `max_connections` to avoid `FATAL: sorry, too many clients already`.
