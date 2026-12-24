# Assistant PME Algérie

Un assistant avec qui l'on discute pour créer ou gérer une petite entreprise en Algérie : statut juridique, registre du commerce, impôts, CASNOS et CNAS, financement, marque, vente en ligne. Il se souvient de la conversation, fait les calculs, donne le bon site officiel et dit clairement quand il ne sait pas.

*English summary: a conversational assistant for small businesses in Algeria, in French, Arabic or English. It remembers the conversation, calls tested calculators, gives verified official links, and removes any sentence whose numbers or links it cannot prove.*

**[Essayer l'assistant en ligne](https://assistant-pme-algerie-btzrctwm8ujsswkhfzhtnb.streamlit.app/)** · *Try the live app.* Rien à installer, pas de compte. Si l'application est en veille, cliquez sur le bouton pour la réveiller et patientez un instant.

![Une conversation avec l'assistant, avec ses sources et les questions proposées](docs/assistant.png)

## Ce qu'il fait

- **Une vraie conversation.** « Je suis graphiste », puis « et je paie combien si je gagne 2 millions ? », puis « donne-moi le site pour m'inscrire » : chaque message s'appuie sur les précédents.
- **Des liens sûrs.** L'assistant ne peut donner que les adresses d'un [annuaire de 28 pages officielles](corpus/sites.yaml), toutes ouvertes et vérifiées. Il dit quand il n'a pas l'adresse demandée.
- **Des calculs justes.** Impôt forfaitaire, impôt d'une société ou d'une entreprise individuelle, CASNOS, coût d'un salarié, financement NESDA et ANGEM, prix de vente. Ils sont faits par du code testé, jamais par le modèle de langage.
- **La liste officielle des 1 564 activités d'auto-entrepreneur**, avec recherche par métier.
- **Des preuves.** Chaque règle ou montant renvoie à sa source, avec le lien et la date.

Les simulateurs et toutes les sources ont aussi leur propre page.

## Résultats

**Test final en conversation.** 12 conversations nouvelles, 32 messages, posés une seule fois le 24 décembre 2026 avec les modèles gratuits de l'application.

| Vérification | Résultat |
|---|---|
| Contrôle automatique : le nombre, le lien ou le mot attendu est dans la réponse | 31 sur 32 |
| Relecture de chaque réponse, comparée aux documents | **26 sur 32** |

La relecture est plus sévère, et c'est elle qui compte. Les six réponses à corriger étaient incomplètes ou mélangeaient deux règles, par exemple un prêt réservé aux matières premières proposé pour acheter une machine. Les causes ont été corrigées après le test, mais le test n'a pas été refait avec des conversations nouvelles. Les 32 réponses, avec leur relecture, sont dans [`eval/reponses_finales.json`](eval/reponses_finales.json).

**Avec et sans les documents.** 28 questions isolées, dont 16 attendent un chiffre précis et 6 doivent être refusées. Elles avaient déjà servi à tester la version précédente.

| | Modèle seul | Assistant |
|---|---|---|
| Le chiffre exact est dans la réponse | 6 sur 16 | **15 sur 16** |
| Question piège ou hors sujet refusée | 4 sur 6 | **5 sur 6** |

L'assistant a oublié le droit de 0,5 % sur le capital d'une société et accepté d'écrire un poème. Les deux points ont été corrigés ensuite. Les réponses sont dans [`eval/comparaison.json`](eval/comparaison.json).

**Recherche.** Le bon passage est parmi les sept premiers pour 42 questions sur 43, contre 38 avec les mots-clés seuls.

Ces tests sont petits et les réponses attendues viennent des documents du projet : ils mesurent la fidélité aux documents, pas une exactitude juridique.

## Comment ça marche

```mermaid
flowchart LR
    Q[Message] --> R[Recherche hybride<br/>mots-clés + sens]
    M[(Conversation)] --> G
    R --> G[Gemini rédige]
    G <-->|appelle| O[Outils : recherche,<br/>calculs, liste des activités]
    G --> C{Contrôle<br/>phrase par phrase}
    C -->|nombres et liens prouvés| A[Réponse et sources]
    C -->|sans preuve| X[Phrase retirée]
```

1. **Documents.** 92 passages courts, rédigés d'après 49 pages, dont 44 officielles (DGI, CNRC, CASNOS, CNAS, ANAE, NESDA, ANGEM, INAPI…). Chaque passage indique ses sources, et le registre [`corpus/sources.yaml`](corpus/sources.yaml) garde les liens et les dates.
2. **Recherche.** BM25 pour les mots exacts et [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) pour le sens, fusionnés par rang. Le modèle tourne sur le processeur, sans service payant.
3. **Conversation.** Gemini reçoit les huit derniers échanges, les passages trouvés et l'annuaire. Il peut relancer une recherche ou appeler un calculateur avant de répondre.
4. **Contrôle.** Chaque phrase est vérifiée avant de s'afficher. Elle est retirée si l'un de ses nombres ne figure pas dans une preuve, ou si un lien n'est pas dans l'annuaire.

Si le modèle est saturé, l'application essaie un modèle de secours, puis affiche simplement les passages trouvés.

## Lancer le projet

Il faut Python 3.11 ou plus récent. Au premier démarrage, l'application télécharge le modèle de recherche (environ 135 Mo).

```bash
git clone https://github.com/ayaaouimeur/assistant-pme-algerie.git
cd assistant-pme-algerie
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS et Linux
pip install -r requirements.txt
python scripts/set_key.py
streamlit run streamlit_app.py
```

La clé Gemini est gratuite et se crée sur [Google AI Studio](https://aistudio.google.com/apikey). `set_key.py` l'enregistre dans un fichier `.env`, qui n'est jamais envoyé sur GitHub. Sans clé, l'application fonctionne aussi, mais elle montre les passages et les sites trouvés au lieu de discuter.

**Mise en ligne avec Streamlit Cloud** : choisissez `streamlit_app.py` comme fichier principal, puis ajoutez `GEMINI_API_KEY = "votre clé"` dans *Settings → Secrets*.

## Tester

```bash
pip install -r requirements-dev.txt
pytest                          # code, documents, simulateurs et pages, sans clé
python -m eval.retrieval        # la recherche trouve-t-elle le bon passage ?
python -m eval.conversations    # vraies conversations, avec la clé
```

## Mettre à jour les documents

1. Modifiez ou ajoutez une section `## Titre` dans [`corpus/fiches/`](corpus/fiches), avec sa ligne `Sources :`.
2. Ajoutez la page utilisée dans `corpus/sources.yaml`, et dans `corpus/sites.yaml` si l'assistant doit pouvoir en donner l'adresse.
3. Lancez `pytest` : il refuse une section sans source et vérifie que les simulateurs utilisent les mêmes chiffres que les fiches.

## Limites

- Les règles changent souvent. Les documents ont été vérifiés le 24 décembre 2026 et la loi de finances 2027 n'est pas encore intégrée.
- Le contrôle porte sur les nombres et les liens. Il ne voit pas un vrai nombre attribué à la mauvaise situation, par exemple « 15 % » au lieu de « 5 % » quand les deux figurent dans le passage, ni une phrase sans nombre mal comprise. Les conversations de test servent à mesurer ce risque.
- L'offre gratuite de Gemini a une limite par minute et par jour. Quand elle est atteinte, l'application affiche les passages et les sites trouvés.
- Les messages sont envoyés à Google Gemini, dont l'offre gratuite peut utiliser les textes reçus. N'écrivez pas d'information personnelle.
- L'outil donne une information générale. Il ne remplace ni un notaire, ni un comptable, ni l'administration.

## Organisation du code

```text
streamlit_app.py   point d'entrée
vues/              pages de l'interface
pme/               conversation, recherche, outils, calculs, contrôle
corpus/            fiches, sources, annuaire officiel, liste des activités
eval/              conversations et questions de test, mesures
tests/             tests automatiques
```

Conçu et développé par **Aya Aouimeur**.
