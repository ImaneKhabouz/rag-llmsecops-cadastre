# Conformité à la loi 09-08 et exigences de la CNDP

> Ce document aide à préparer le dossier. Il ne remplace ni l'avis d'un juriste, ni la décision de la CNDP. Le prototype n'utilise que des données synthétiques. **Aucune donnée réelle ne doit être chargée avant l'autorisation de la CNDP.**

Texte de référence : loi n° 09-08 (dahir n° 1-09-15 du 18 février 2009). La CNDP a rappelé le 18 mars 2025 que les traitements d'IA qui utilisent des données personnelles relèvent de cette loi.

| Article | Exigence (résumé) | Réponse technique | Preuve |
|---|---|---|---|
| Art. 3 | Finalité déterminée, données non excessives, exactes, durée limitée | Champs minimisés par profil ; le LLM ne reçoit que des jetons ; historique de 30 jours au plus | `test_llm_ne_voit_aucune_valeur`, `test_droits_cndp` |
| Art. 4 | Consentement ou autre base légale | Historique désactivé par défaut, activé par choix explicite. Base légale du registre : **à établir par le responsable** | `test_droits_cndp` |
| Art. 5 | Information de la personne | Notice dans l'interface et `GET /api/v1/information` | `test_droits_cndp` |
| Art. 7 | Droit d'accès | `GET /api/v1/moi` : données du registre et historique | `test_droits_cndp` |
| Art. 8 | Rectification sous 10 jours | `POST /api/v1/moi/demandes`, effacement immédiat de l'historique | `test_droits_cndp` |
| Art. 9 | Opposition | Préférence de conservation, demande d'opposition | `test_droits_cndp` |
| Art. 11 | Pas de décision juridique uniquement automatisée | L'assistant informe et ne décide pas ; aucun outil confié au LLM | `test_llm_sans_outil` |
| Art. 12 | **Autorisation préalable** si le numéro de CIN est traité, ou en cas d'interconnexion | Dossier à déposer. CIN chiffrée, masquée, en clair pour le seul notaire mandaté | Porte `conception` |
| Art. 23 | Mesures de sécurité appropriées | Chiffrement, contrôle d'accès, audit, surveillance, tests d'attaque | Toutes les portes |
| Art. 25 | Traitement sur instruction seulement | Profils, mandats limités dans le temps, relecture des politiques | `CODEOWNERS` |
| Art. 26 | Secret professionnel | Journal pseudonymisé ; engagement écrit des agents **à organiser** | `test_audit_sans_donnee_personnelle` |
| Art. 43 | Transfert à l'étranger encadré | LLM, embeddings et base vectorielle hébergés localement ; aucun appel externe | NetworkPolicy |

## Ce qui reste à la charge du responsable du traitement
1. Désigner le responsable du traitement et la base légale.
2. Déposer la demande d'autorisation préalable (CIN) et la joindre à la notice.
3. Faire valider `data/politique.json` par l'ANCFCC : le prototype propose une politique, il ne dit pas le droit.
4. Fixer la durée de conservation du journal d'audit.
5. Héberger au Maroc. **Attention :** les données ne doivent jamais transiter par GitHub ou GitLab.com ; seuls le code et le modèle, qui ne contiennent aucune donnée personnelle, y sont publiés.
6. Suivre la réforme annoncée de la loi 09-08 et la délibération de la CNDP sur l'IA.

## Fiche de registre du traitement
| Rubrique | Contenu |
|---|---|
| Finalité | Renseigner sur les démarches cadastrales et sur les parcelles selon les droits de chacun |
| Personnes concernées | Titulaires de droits, utilisateurs |
| Données | Nom, CIN, téléphone, adresse, références foncières ; identifiant de compte ; journal d'accès |
| Destinataires | Citoyen concerné, notaire mandaté, agent du ressort |
| Durée | Historique : 30 jours. Journal d'audit : à fixer |
| Transfert | Aucun |
