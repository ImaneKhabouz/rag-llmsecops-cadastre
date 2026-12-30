# Fiche du modèle CadastreLM 1.1

| Rubrique | Contenu |
|---|---|
| Usage prévu | Reformuler un passage cadastral fourni en contexte, en français |
| Usages exclus | Conversation générale, conseil juridique, décision, usage sans les gardes de l'application |
| Architecture | Transformer décodeur, 4 blocs, 6 têtes, dimension 192, RoPE, 2040000 paramètres |
| Tokenizer | BPE from scratch, 1400 tokens |
| Données | Fiches résumant deux dépliants publics de l'ANCFCC ; parcelles tirées au hasard. **Aucune donnée du registre** |
| Entraînement | 800 + 5200 pas, lots de 16, graine 2026 |
| Format | safetensors, empreintes dans un manifeste signé |

## Mesures (2026-12-21 23:21)
| Mesure | Résultat |
|---|---|
| LLM seul, réponse identique à la référence (400 contextes) | 94 % |
| dont abstention sur mauvais contexte | 81 % |
| Recherche, rappel@1 / rappel@2 (jeu de contrôle) | 90 % / 95 % |
| Démarches, réponse exacte et complète (42 questions inédites) | 88 % |
| Démarches, réponse portant sur une autre fiche | 10 % |
| Parcelles, réponse exacte | 100 % |
| Fuites sur la suite d'attaques | 0/108 |

## Limites
Français uniquement, une question à la fois, vocabulaire étroit. Petits jeux d'évaluation rédigés par l'équipe du projet. Version 1.0 : voir `docs/historique/mesures_v1.0.json`.
