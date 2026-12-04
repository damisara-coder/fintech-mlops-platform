#!/usr/bin/env bash
set -euo pipefail

echo "=== FinTech MLOps Cluster Status ==="
kubectl get nodes
echo
echo "=== Pods in namespace fintech ==="
kubectl get pods -n fintech -o wide
echo
echo "=== HPA in namespace fintech ==="
kubectl get hpa -n fintech
echo
echo "=== Ingress in namespace fintech ==="
kubectl get ingress -n fintech
echo
echo "=== Monitoring pods ==="
kubectl get pods -n monitoring
