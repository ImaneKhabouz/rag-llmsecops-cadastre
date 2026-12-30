# La chaîne DevSecOps appliquée au RAG-LLMSecOps

| Où ? | Fichier |
|---|---|
| Pipeline GitLab | `.gitlab-ci.yml` |
| Pipeline GitHub | `.github/workflows/llmsecops.yml` |
| Les 11 portes | `llmsecops/portes.py` |
| Les seuils de blocage | `llmsecops/politique.json` |
| L'exercice de sabotage | `llmsecops/exercice.py` |
| Le déploiement | `scripts/deployer.sh`, `deploy/` |

> `.gitlab-ci.yml` et `.github/` commencent par un point : ils sont **cachés** par défaut. Sous Linux et macOS : `ls -a`. Sous Windows : Affichage > Éléments masqués.

```mermaid
flowchart TD
  A["1. Planifier<br/>conception, conformite"] --> B["2. Données et RAG<br/>donnees, rag"]
  B --> C["3. Modèle<br/>modele"] --> D["4. Code<br/>code, dependances, semgrep, fuites_secrets"]
  D --> E["5. Tester<br/>tests"] --> F["6. Attaquer<br/>adverse, dynamique, sabotage"]
  F --> G["7. Infrastructure<br/>infrastructure, configuration"] --> H["8. Construire et signer<br/>conteneur, signature"]
  H --> I["9. Préproduction<br/>preproduction, zap"] --> J["10. Production<br/>clic humain"]
  J -. "nouvelle attaque observée" .-> F
```

Un seul job en échec bloque tous les stages suivants.

## Essayer sans GitLab
```
python -m llmsecops.portes            # les 11 portes
python -m llmsecops.portes rag        # la porte du RAG seule
python -m llmsecops.exercice          # 14 sabotages : tous doivent être bloqués
npx gitlab-ci-local --force-shell-executor conception rag adverse   # les vrais jobs GitLab
```

## État
Exécutés en local avec `gitlab-ci-local` : conception, conformite, donnees, rag, modele, code, dependances, tests, adverse, dynamique, sabotage, infrastructure.
Configurés, à exécuter sur une plateforme réelle : fuites_secrets, configuration, conteneur, signature, preproduction, zap, production, miroir GitHub, et le pipeline GitHub.
