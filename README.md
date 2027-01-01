# Récap géopolitique

Script Python qui envoie chaque matin par e-mail un récap des 3 sujets géopolitiques et
macro-économiques majeurs de la veille, rédigé en français par Claude à partir de flux RSS.
Il tourne sur GitHub Actions (`.github/workflows/newsletter.yml`).

## Fonctionnement

1. **Collecte** : lecture des flux RSS de `FLUX_RSS` et conservation des articles publiés la
   veille (fuseau Europe/Paris), dédoublonnés.
2. **Filtrage** : les sujets hors ligne éditoriale (sport, culture…) sont écartés, les autres
   sont classés par mots-clés (politique monétaire en tête, voir `CLASSEMENT`). Les 70 meilleurs sont retenus
   (`MAX_ARTICLES_IA`).
3. **Rédaction** : Claude (via Claude Code et l'abonnement, modèle `CLAUDE_MODELE`) choisit les
   `NB_SUJETS` sujets et rédige un point sur chacun, avec les liens des articles sources.
4. **Envoi** : mise en page HTML + texte, envoyée par SMTP. En cas d'échec (moins de
   `MIN_ARTICLES` articles, erreur de Claude…), un e-mail d'alerte est envoyé à la place.

## Planning

Le planificateur de GitHub retarde souvent les tâches de plusieurs heures. Le workflow est
donc lancé chaque jour à **2h00, heure de Paris**, par le service externe **cron-job.org**, qui
appelle l'API GitHub (`workflow_dispatch`) avec un jeton limité à la permission « Actions ».

L'horaire GitHub (`cron: "0 4 * * *"`, heure de Paris) ne sert plus que de **secours** : un
garde-fou (`.github/deja_fait.py`) arrête tout passage si le récap du jour a déjà réussi, ce
qui évite les e-mails en double. Pour relancer quand même à la main : « Run workflow » en
cochant **forcer**.

## Secrets GitHub requis

À définir dans *Settings → Secrets and variables → Actions* :

| Secret | Rôle |
|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | Jeton de l'abonnement Claude, obtenu avec `claude setup-token` (valable 1 an) |
| `SMTP_HOST` | Serveur SMTP (défaut du script : `smtp.gmail.com`) |
| `SMTP_PORT` | Port SMTP (défaut : `465` en SSL ; tout autre port utilise STARTTLS) |
| `SMTP_USER` | Identifiant SMTP, aussi expéditeur par défaut |
| `SMTP_PASSWORD` | Mot de passe SMTP (mot de passe d'application pour Gmail) |
| `EMAIL_TO` | Destinataires, séparés par des virgules |

`EMAIL_FROM` (optionnel, variable d'environnement) remplace l'expéditeur ; il n'est pas
transmis par le workflow actuel.

## Modes (variable d'environnement `MODE`)

| Mode | Effet |
|---|---|
| `envoi` (défaut) | Génère le récap et l'envoie par e-mail |
| `apercu` | Génère le récap, l'écrit dans `apercu_recap.html` et l'affiche ; n'envoie rien (appelle Claude) |
| `sources` | Affiche seulement les 20 premiers articles retenus ; n'appelle ni Claude ni SMTP |

Le workflow n'injecte pas `MODE` : en production, c'est toujours `envoi`.

## Options (variables d'environnement)

| Variable | Valeurs | Effet |
|---|---|---|
| `VERIFICATION` | `1`, `true` ou `oui` (désactivée par défaut) | Après la rédaction, un second appel à Claude contrôle que chaque point est étayé par les articles cités. Un point douteux reste dans l'e-mail, avec un avertissement. Si le contrôle échoue, le récap part sans avertissement. |
| `CLASSEMENT` | `mots-cles` (défaut) ou `clusters` | `clusters` réordonne les articles retenus en les regroupant par événement (titres proches) ; les événements repris par plusieurs médias remontent. |

Le workflow ne transmet **aucune** de ces deux variables : en production, la vérification ne
tourne pas et le classement est celui par mots-clés. Pour changer cela, il faut ajouter la
variable au bloc `env` de l'étape « Générer et envoyer le récap » (par exemple
`VERIFICATION: "1"`). La vérification consomme un appel de plus sur le quota de l'abonnement et
allonge le run, limité par `timeout-minutes: 25`.

## Tester en local

```bash
pip install -r requirements.txt pytest ruff
ruff check .
pytest

MODE=sources python recap_geopolitique.py                          # collecte + filtrage seuls
CLAUDE_CODE_OAUTH_TOKEN=... MODE=apercu python recap_geopolitique.py   # rédaction, sans envoi (Claude Code requis)
```

## Coût et sécurité

Le récap est rédigé par Claude via **Claude Code** et le jeton de l'abonnement Claude : pas
d'API payante. En production, un appel par jour (la rédaction) consomme une petite part du quota
de l'abonnement ; un second appel (la vérification) n'a lieu que si `VERIFICATION=1`. Si le quota
est épuisé au moment de la rédaction, le récap du jour échoue et un e-mail d'alerte est
envoyé. En cas de surcharge, le script réessaie pendant 15 minutes au plus
(`ATTENTE_MAX_MINUTES`).

Les articles venant d'Internet, Claude tourne **sans aucun outil** (`--tools ""`), dans un
dossier vide et sans les secrets SMTP dans son environnement : il ne peut que lire le texte et
répondre.

Usage personnel : l'abonnement Claude couvre l'automatisation de ses propres outils. Pour
diffuser le récap à d'autres personnes, passer par l'API Claude.

## Ajouter un flux RSS

Dans `recap_geopolitique.py`, ajouter une entrée au dictionnaire `FLUX_RSS` :

```python
"Nom affiché": "https://exemple.org/rss.xml",
```

Vérifier ensuite avec `MODE=sources` que le flux apparaît avec un nombre d'articles non nul
(un flux en échec s'affiche `erreur`). Les mots-clés de la ligne éditoriale sont dans
`MOTS_MONETAIRE`, `MOTS_GEOPO` et `MOTS_EXCLUS`.
