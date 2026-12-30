#!/bin/sh
# Déploiement commun à GitLab et GitHub. Variables : KUBECONFIG, IMAGE (avec empreinte @sha256), HOTE_PUBLIC.
set -eu
case "$IMAGE" in *@sha256:*) ;; *) echo "IMAGE doit être figée par empreinte" >&2; exit 1;; esac
kubectl get secret cadastre-secrets -n cadastre >/dev/null 2>&1 || echo "Attention : créez d'abord le secret cadastre-secrets (docs/DEPLOIEMENT.md)" >&2
for f in deploy/k8s/*.yaml; do sed -e "s|IMAGE_CADASTRE|$IMAGE|g" -e "s|HOTE_PUBLIC|$HOTE_PUBLIC|g" "$f" | kubectl apply -f -; done
if ! kubectl rollout status deployment/api -n cadastre --timeout=300s; then
  kubectl rollout undo deployment/api -n cadastre
  echo "Échec : retour à la version précédente" >&2; exit 1
fi
