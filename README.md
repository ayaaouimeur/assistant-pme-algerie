# Assistant PME Algérie

Un assistant qui répond aux questions sur la création et la gestion d'une petite entreprise en Algérie : statut juridique, registre du commerce, impôts, CASNOS et CNAS, financement, label start-up. Chaque phrase cite sa source, et l'assistant dit clairement quand il ne sait pas.

*English summary: a retrieval-augmented assistant for small businesses in Algeria. It answers in French, Arabic or English from a small, dated and sourced knowledge base, removes any sentence whose citation or numbers cannot be verified, and says when it does not know.*

![Réponse de l'assistant avec ses sources](docs/assistant.png)

## Ce qu'il fait

- **Assistant** : questions en français, en arabe ou en anglais, réponses courtes avec les passages et les liens qui les prouvent.
- **Simulateurs** : impôt forfaitaire (IFU), financement NESDA et ANGEM, cotisation CASNOS, prix de vente. Les calculs sont faits par du code testé, jamais par le modèle de langage.
- **Sources et limites** : toutes les pages utilisées, leur date, les résultats des tests et ce que l'outil ne sait pas faire.

## Résultats

Après les derniers réglages, 28 questions nouvelles ont été posées une seule fois (24 décembre 2026, `gemini-3.5-flash-lite`). Le même modèle a aussi répondu sans les documents, pour comparer.

| Test final | Modèle seul | Avec les documents |
|---|---|---|
| Le chiffre exact est dans la réponse (16 questions) | 6 sur 16 | **16 sur 16** |
| Question piège ou hors sujet refusée (6 questions) | 4 sur 6 | **6 sur 6** |

Exemple : pour l'impôt d'un auto-entrepreneur, le modèle seul annonce 5 %, l'ancien taux de 2023. Avec les documents, il donne 0,5 % et cite sa source.

La recherche trouve le bon passage parmi les huit premiers pour les 43 questions de réglage, contre 39 avec les mots-clés seuls.

Ce test est petit et les chiffres de référence viennent des documents du projet : il mesure la fidélité aux documents, pas une exactitude juridique. Toutes les réponses sont dans [`eval/reponses_finales.json`](eval/reponses_finales.json).

## Comment ça marche

```mermaid
flowchart LR
    Q[Question] --> R[Recherche hybride<br/>mots-clés + sens]
    F[(Fiches sourcées)] --> R
    R --> G[Rédaction par Gemini<br/>avec citations]
    G --> C{Contrôle<br/>phrase par phrase}
    C -->|preuve trouvée| A[Réponse et sources]
    C -->|sans preuve| X[Phrase retirée]
```

1. **Documents.** 80 passages courts, rédigés d'après 37 pages, dont 32 officielles (DGI, CNRC, CNAS, NESDA, ANGEM, AAPI…). Chaque passage indique ses sources, et le registre [`corpus/sources.yaml`](corpus/sources.yaml) garde les liens et les dates.
2. **Recherche.** BM25 pour les mots exacts et [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) pour le sens, fusionnés par rang. Le modèle tourne sur le processeur, sans service payant.
3. **Rédaction.** Gemini reçoit seulement les passages trouvés et doit citer un passage pour chaque phrase.
4. **Contrôle.** Une phrase est retirée si sa citation n'existe pas ou si l'un de ses nombres ne figure pas dans les passages cités.

Si le modèle est saturé, l'application essaie un modèle de secours, puis affiche simplement les passages trouvés.

## Lancer le projet

Il faut Python 3.11 ou plus récent. Au premier démarrage, l'application télécharge le modèle de recherche (environ 135 Mo).

```bash
git clone https://github.com/ayaaouimeur/aide-decision-pme.git
cd aide-decision-pme
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS et Linux
pip install -r requirements.txt
python scripts/set_key.py
streamlit run streamlit_app.py
```

La clé Gemini est gratuite et se crée sur [Google AI Studio](https://aistudio.google.com/apikey). `set_key.py` l'enregistre dans un fichier `.env`, qui n'est jamais envoyé sur GitHub. Sans clé, l'application fonctionne aussi, mais elle montre les passages au lieu de rédiger une réponse.

**Mise en ligne avec Streamlit Cloud** : choisissez `streamlit_app.py` comme fichier principal, puis ajoutez `GEMINI_API_KEY = "votre clé"` dans *Settings → Secrets*.

## Tester

```bash
pip install -r requirements-dev.txt
pytest                          # code, documents, simulateurs et pages, sans clé
python -m eval.retrieval        # la recherche trouve-t-elle le bon passage ?
python -m eval.answers --final  # réponses complètes, avec la clé
```

## Mettre à jour les documents

1. Modifiez ou ajoutez une section `## Titre` dans [`corpus/fiches/`](corpus/fiches), avec sa ligne `Sources :`.
2. Ajoutez la page utilisée dans `corpus/sources.yaml`.
3. Lancez `pytest` : il refuse une section sans source et vérifie que les simulateurs utilisent les mêmes chiffres que les fiches.

## Limites

- Les règles changent souvent. Les documents ont été vérifiés le 24 décembre 2026 et la loi de finances 2027 n'est pas encore intégrée.
- Le contrôle porte sur les citations et les nombres. Il ne voit pas un vrai nombre attribué à la mauvaise situation, par exemple « 15 % » au lieu de « 5 % » quand les deux figurent dans le passage. Les questions de test servent à mesurer ce risque.
- Les questions sont envoyées à Google Gemini, dont l'offre gratuite peut utiliser les textes reçus. N'écrivez pas d'information personnelle.
- L'outil donne une information générale. Il ne remplace ni un notaire, ni un comptable, ni l'administration.

## Organisation du code

```text
streamlit_app.py   point d'entrée
vues/              pages de l'interface
pme/               documents, recherche, appel au modèle, contrôle, calculs
corpus/            fiches et registre des sources
eval/              questions de test et mesures
tests/             tests automatiques
```

Conçu et développé par **Aya Aouimeur**.
