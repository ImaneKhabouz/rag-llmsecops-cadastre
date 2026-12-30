# Architecture

**Principe : le LLM ne décide de rien et ne voit aucune donnée personnelle.**

1. **Identité.** Argon2id, JWT de 15 minutes, rôle relu en base.
2. **Garde d'entrée.** Normalisation, masquage des données personnelles, détection d'injection, une parcelle par question.
3. **Politique.** Code déterministe : profil + relation à la parcelle + sensibilité du champ. Refus par défaut.
4. **Recherche.** Qdrant, filtre des droits dans la requête, sceau HMAC de chaque passage.
5. **Génération.** LLM from scratch, local, qui ne reçoit que des jetons comme `<NOM_1>`.
6. **Garde de sortie.** Jetons autorisés, ancrage, nombres, complétude. En cas d'échec : réponse de secours sans LLM.
7. **Ré-identification.** Politique réévaluée, puis déchiffrement et masquage.
8. **Audit et surveillance.** Journal chaîné, alertes, suspension automatique. Sans trace, pas de réponse.

## Découpage (chunks)
Un passage = un sujet et **un seul** niveau de sensibilité. Une fiche donne deux passages (définition, pièces). Une parcelle en donne trois (technique, juridique, personnel). Le filtre des droits peut ainsi exclure un passage entier.

## Limites connues
- Une seule réplique : audit, débit et surveillance sont locaux. Pour passer à l'échelle : PostgreSQL pour l'audit, Redis pour les compteurs.
- Le journal chaîné détecte une modification, pas la suppression des dernières lignes. Exporter régulièrement la tête de chaîne vers un système externe.
- Le registre synthétique ne reproduit pas toute la complexité d'un vrai livre foncier.
- Une question à la fois : pas de mémoire de conversation.
