"""Rédaction par Claude : parsing des réponses et appel de Claude Code (simulés)."""
import json
import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import recap_geopolitique as r  # noqa: E402

VEILLE = date(2026, 1, 15)
ARTICLES = [
    {"id": i, "source": f"Média{i}", "lien": f"https://x.test/{i}", "titre": f"T{i}",
     "resume": "", "monetaire": False}
    for i in (1, 2, 3, 4)
]


def sujet(**kw):
    base = {"titre": "Titre", "zone": "Monde", "theme": "Conflit", "point": "Texte", "articles": [1]}
    base.update(kw)
    return base


def repondre(monkeypatch, brut):
    monkeypatch.setattr(r, "appeler_ia", lambda prompt: brut)


def test_json_simple(monkeypatch):
    repondre(monkeypatch, json.dumps({"sujets": [sujet(articles=[1, 2])]}))
    res = r.generer_recap(ARTICLES, VEILLE)
    assert res[0]["sources"] == [{"nom": "Média1", "url": "https://x.test/1"},
                                 {"nom": "Média2", "url": "https://x.test/2"}]


def test_json_entoure_de_backticks(monkeypatch):
    brut = "```json\n" + json.dumps({"sujets": [sujet()]}) + "\n```"
    repondre(monkeypatch, brut)
    assert len(r.generer_recap(ARTICLES, VEILLE)) == 1


def test_json_precede_de_texte(monkeypatch):
    repondre(monkeypatch, "Voici : " + json.dumps({"sujets": [sujet()]}) + " Cordialement")
    assert len(r.generer_recap(ARTICLES, VEILLE)) == 1


def test_ids_invalides_ignores(monkeypatch):
    s = sujet(articles=[99, "1", None, 2.0, True, 3, -1])
    repondre(monkeypatch, json.dumps({"sujets": [s]}))
    res = r.generer_recap(ARTICLES, VEILLE)
    # True == 1 en Python (bool est un int) : comportement actuel conservé
    assert [src["nom"] for src in res[0]["sources"]] == ["Média1", "Média3"]


def test_maximum_trois_sources_par_sujet(monkeypatch):
    repondre(monkeypatch, json.dumps({"sujets": [sujet(articles=[1, 2, 3, 4])]}))
    assert len(r.generer_recap(ARTICLES, VEILLE)[0]["sources"]) == 3


def test_sujets_incomplets_ignores(monkeypatch):
    sujets = [sujet(titre=""), sujet(point=""), {"zone": "x"}, sujet(titre="Bon")]
    repondre(monkeypatch, json.dumps({"sujets": sujets}))
    res = r.generer_recap(ARTICLES, VEILLE)
    assert [s["titre"] for s in res] == ["Bon"]


def test_limite_nb_sujets(monkeypatch):
    repondre(monkeypatch, json.dumps({"sujets": [sujet(titre=f"S{i}") for i in range(6)]}))
    assert len(r.generer_recap(ARTICLES, VEILLE)) == r.NB_SUJETS


def test_aucun_sujet_exploitable(monkeypatch):
    repondre(monkeypatch, json.dumps({"sujets": []}))
    with pytest.raises(ValueError):
        r.generer_recap(ARTICLES, VEILLE)


def test_json_invalide(monkeypatch):
    repondre(monkeypatch, "pas du json")
    with pytest.raises(json.JSONDecodeError):
        r.generer_recap(ARTICLES, VEILLE)


def test_prompt_contient_articles_et_marque_monetaire():
    arts = [dict(ARTICLES[0], monetaire=True)]
    prompt = r.build_prompt(arts, VEILLE)
    assert "[1] [POLITIQUE MONÉTAIRE] Média1 | T1" in prompt
    assert "jeudi 15 janvier 2026" in prompt


class _Processus:
    def __init__(self, code=0, resultat="ok", erreur=False, stderr=""):
        self.returncode, self.stderr = code, stderr
        self.stdout = json.dumps({"type": "result", "is_error": erreur, "result": resultat})


def lancer(monkeypatch, *reponses):
    """Remplace subprocess.run : renvoie les réponses données et mémorise les appels."""
    appels, file = [], list(reponses)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "jeton-test")
    monkeypatch.setenv("SMTP_PASSWORD", "secret-smtp")

    def run(cmd, **kw):
        appels.append((cmd, kw))
        return file.pop(0) if len(file) > 1 else file[0]

    monkeypatch.setattr(r.subprocess, "run", run)
    return appels


def test_reponse_de_claude_renvoyee(monkeypatch):
    lancer(monkeypatch, _Processus(resultat='{"sujets": []}'))
    assert r.appeler_ia("prompt") == '{"sujets": []}'


def test_claude_sans_outils_et_sans_secrets_smtp(monkeypatch):
    appels = lancer(monkeypatch, _Processus())
    r.appeler_ia("le prompt")
    cmd, kw = appels[0]
    assert cmd[cmd.index("--tools") + 1] == "", "aucun outil : Claude ne peut que répondre"
    assert kw["input"] == "le prompt"
    assert "SMTP_PASSWORD" not in kw["env"] and kw["env"]["CLAUDE_CODE_OAUTH_TOKEN"] == "jeton-test"


def test_jeton_absent(monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    with pytest.raises(PermissionError, match="CLAUDE_CODE_OAUTH_TOKEN"):
        r.appeler_ia("prompt")


@pytest.mark.parametrize("message", ["Invalid API key · Please run /login",
                                     "Claude AI usage limit reached|1764000000"])
def test_erreur_definitive_sans_reessai(monkeypatch, message):
    appels = lancer(monkeypatch, _Processus(code=1, resultat=message, erreur=True))
    monkeypatch.setattr(r.time, "sleep", lambda s: pytest.fail("ne doit pas attendre"))
    with pytest.raises(PermissionError, match="refusé"):
        r.appeler_ia("prompt")
    assert len(appels) == 1


def test_surcharge_reessayee_puis_reponse(monkeypatch):
    appels = lancer(monkeypatch, _Processus(code=1, resultat="API Error: 529 Overloaded", erreur=True),
                    _Processus(resultat="enfin"))
    monkeypatch.setattr(r.time, "sleep", lambda s: None)
    assert r.appeler_ia("prompt") == "enfin" and len(appels) == 2


def test_surcharge_persistante_abandon(monkeypatch):
    lancer(monkeypatch, _Processus(code=1, resultat="API Error: 529 Overloaded", erreur=True))
    monkeypatch.setattr(r.time, "sleep", lambda s: None)
    monkeypatch.setattr(r, "ATTENTE_MAX_MINUTES", 0)
    with pytest.raises(RuntimeError, match="n'a pas répondu"):
        r.appeler_ia("prompt")


def test_claude_code_absent(monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "jeton-test")

    def absent(*a, **k):
        raise FileNotFoundError("claude")

    monkeypatch.setattr(r.subprocess, "run", absent)
    with pytest.raises(PermissionError, match="pas installé"):
        r.appeler_ia("prompt")
