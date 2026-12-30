# Plateforme RAG-LLMSecOps pour un système cadastral intelligent

Assistant conversationnel qui répond aux questions sur les démarches cadastrales et sur les parcelles, **sans divulguer de données personnelles**. PFE d'Imen Khbouz.

- **LLM from scratch** : Transformer de 2,04 M de paramètres, tokenizer BPE, embeddings contrastifs. Aucun modèle externe.
- **RAG** : chunks par niveau de sensibilité, base vectorielle Qdrant, droits filtrés dans la requête.
- **Sécurité par conception** : politique par champ, pseudonymisation, gardes, audit chaîné, détection et suspension.
- **LLMSecOps** : 11 portes identiques sur GitLab et GitHub.
- **Conformité** : exigences de la loi 09-08 reliées à des tests (`docs/CONFORMITE_CNDP.md`).

> Toutes les données du registre sont **synthétiques**. Les fiches résument des dépliants publics non datés de l'ANCFCC : à confirmer auprès de la conservation foncière.

## Démarrer
Voir `docs/DEPLOIEMENT.md`. Pour réentraîner : `pip install -r requirements-dev.txt`, `python -m ml.entrainer_embeddings`, `python -m ml.entrainer_llm`.

## La chaîne DevSecOps
10 stages, de la planification à la production, dans `.gitlab-ci.yml` et `.github/workflows/llmsecops.yml` (**fichiers cachés**, affichez-les). Schéma et détail des jobs : `docs/CHAINE_DEVSECOPS.md`.

## Les portes
```
python -m llmsecops.portes            # tout
python -m llmsecops.portes adverse    # attaques, ablation et qualité
python -m llmsecops.exercice          # sabotages : la chaîne doit tous les bloquer
```

| Dossier | Rôle |
|---|---|
| `app/` | API, politique, coffre, gardes, RAG, audit, interface |
| `ml/` | Corpus et entraînement |
| `llmsecops/` | Menaces, seuils, portes, mesures |
| `data/` | Fiches, politique d'accès, attaques, questions d'évaluation |
| `deploy/` | Compose, Kubernetes, supervision |
| `tests/` | Tests fonctionnels et de sécurité |
| `docs/` | Architecture, conformité, déploiement, incident, fiche du modèle |
