# Déploiement

## Sur un poste, sans Docker
```
python3 -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r requirements.lock
./scripts/env.sh && set -a && . ./.env && set +a
python -m scripts.preparer          # affiche les mots de passe de démonstration une seule fois
uvicorn --factory app.main:creer --port 8000
```

## Avec Docker Compose (TLS, Qdrant, Prometheus)
```
./scripts/env.sh
mkdir -p deploy/compose/certs && openssl req -x509 -newkey rsa:3072 -nodes -days 90 -subj /CN=localhost \
  -addext subjectAltName=DNS:localhost -keyout deploy/compose/certs/tls.key -out deploy/compose/certs/tls.crt
chmod 644 deploy/compose/certs/tls.key
docker compose --env-file .env -f deploy/compose/compose.yaml up --build
docker compose -f deploy/compose/compose.yaml logs preparation     # mots de passe de démonstration
```
Puis ouvrir https://localhost:8443.

## GitLab (principal)
1. Créer le projet, pousser le code, protéger la branche par défaut et les étiquettes `v*`.
2. Variables protégées et masquées : `KUBECONFIG` (type fichier), `HOTE_PUBLIC`, puis `DEPLOIEMENT_ACTIF=oui` quand le cluster est prêt.
3. Miroir GitHub facultatif : `GITHUB_DEPOT`, `GITHUB_CLE_DEPLOIEMENT` et `GITHUB_HOTES_CONNUS` (types fichier). Relevez la clé d'hôte sur la documentation de GitHub.
4. Une étiquette `v1.0.0` propose la production. Une personne doit cliquer.

## GitHub
1. Pousser le code. Le pipeline s'exécute sans réglage, jusqu'à l'image signée dans GHCR.
2. Créer l'environnement `production` avec un relecteur obligatoire, le secret `KUBECONFIG_PRODUCTION` et la variable `HOTE_PUBLIC`.

N'activez le déploiement que d'un seul côté à la fois.

## Kubernetes
```
kubectl apply -f deploy/k8s/00-espace.yaml
./scripts/env.sh && grep -v APP_ENV .env > secrets.env
kubectl create secret generic cadastre-secrets -n cadastre --from-env-file=secrets.env && shred -u secrets.env
```
En production réelle, remplacez ce secret par un coffre (Vault, External Secrets). Les NetworkPolicy exigent un réseau qui les applique (Calico, Cilium).
