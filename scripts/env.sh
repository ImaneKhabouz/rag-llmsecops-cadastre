#!/bin/sh
# Crée un fichier .env local avec des secrets aléatoires. Ne jamais versionner ce fichier.
set -eu
[ -e .env ] && { echo ".env existe déjà" >&2; exit 1; }
umask 077
{ echo "APP_ENV=${APP_ENV:-developpement}"
  for k in CLE_JWT CLE_COFFRE CLE_INTEGRITE JETON_METRIQUES QDRANT_CLE GRAFANA_MDP; do echo "$k=$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))')"; done
} > .env
echo ".env créé"
