# Procédure d'incident

Pour tout incident : **contenir, préserver les preuves, corriger, informer, apprendre.** Sauvegardez `audit.db` avant toute action et vérifiez sa chaîne (`GET /api/v1/securite/tableau`).

## Injection
Le compte est suspendu 30 minutes automatiquement. Relire ses événements dans l'audit. Ajouter l'attaque à `data/attaques.json`, vérifier que la porte `adverse` la bloque, puis livrer.

## Enumeration
Suspension automatique de 15 minutes, ou d'une heure pour une parcelle piège. Désactiver le compte si l'usage n'est pas justifié. Lister les parcelles consultées : elles définissent le périmètre d'une éventuelle fuite.

## Empoisonnement
Le passage non signé est ignoré par l'application. Supprimer le point, renouveler `QDRANT_CLE`, chercher qui a écrit dans la base, réindexer avec `scripts/preparer.py`.

## Integrite
L'application refuse de répondre sur la ligne modifiée. Restaurer depuis une sauvegarde, comparer, renouveler `CLE_INTEGRITE` si elle a pu être exposée.

## Derive
Trop de réponses de secours : lancer `python -m llmsecops.portes adverse`, comparer à la version précédente, revenir en arrière si nécessaire.

## Fuite de données personnelles
1. Couper l'accès (`kubectl scale deployment/api --replicas=0 -n cadastre`).
2. Établir les personnes et les champs concernés à partir de l'audit.
3. Prévenir le responsable du traitement, qui décide avec son juriste de l'information de la CNDP et des personnes.
4. Renouveler les clés, corriger, ajouter un test de non-régression.
