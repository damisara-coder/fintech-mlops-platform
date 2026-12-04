# FinTech MLOps Platform — Kubernetes, HA, Monitoring & DevSecOps

## Architecture & Deployments (`fintech` namespace)
- **Microservices**: `auth-service` (`8081`), `customer-service` (`8082`), `transaction-service` (`8083`), `risk-service` (`8084`), `notification-service` (`8085`), `audit-service` (`8086`), and `ml-service` (`8000`).
- **High Availability & Rollouts**: `RollingUpdate` strategy (`maxSurge: 1`, `maxUnavailable: 0`), readiness/liveness probes, and multi-replica deployments on `risk-service` and `transaction-service`.
- **Autoscaling & Ingress**: `HorizontalPodAutoscaler` (`minReplicas: 2`, `maxReplicas: 6`, CPU target `60%`) and `Ingress` (`fintech-ingress` via `ingress-nginx`).

## Monitoring & Alerting (`monitoring` namespace)
- **Prometheus & Grafana**: Scraping `/actuator/prometheus` on `fintech` pods via Kubernetes service discovery.
- **Alert Rules (`devops-k8s/monitoring/alerts.yaml`)**: High CPU usage (`> 80%`), P95 HTTP latency (`> 2s`), 5xx error rate (`> 5%`), ML uncertainty ratio (`> 2%`), and target down (`up == 0`).
- **Dashboards (`devops-k8s/monitoring/dashboards/`)**: `fintech-services.json`, `ha-hpa-load.json`, and `ml-uncertainty.json`.

## Load Testing, Chaos & Demo
- **Load Test (`devops-k8s/k6/load.js`)**: Replayable `k6` script with ramp-up/down stages and `p(95) < 2000ms` threshold.
- **Chaos Resilience**: Pod deletion (`kubectl delete pod`) verified with automatic ReplicaSet recreation and zero service disruption.
- **Demo Script (`./devops-k8s/demo.sh`)**: Quick cluster, pod, HPA, Ingress, and monitoring status check.
