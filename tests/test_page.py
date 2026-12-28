import re
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest

from compagnon.dossiers import accord, page
from compagnon.dossiers.ranger import Journal


@pytest.fixture
def ouvrir(lieux, tmp_path, monkeypatch):
    monkeypatch.setenv("COMPAGNON_DONNEES", str(tmp_path / "donnees"))
    serveurs = []

    def _ouvrir(seuil=50, code=None):
        if code:
            accord.definir(code)
        garde = page.config.lire()["code"]
        ecran = page.Ecran(lieux, Journal(tmp_path / "j.jsonl"), accord.Gardien(garde), seuil)
        s = page.creer_serveur(ecran, 0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        serveurs.append(s)

        def appeler(chemin="/", entetes=None, **champs):
            donnees = urllib.parse.urlencode(champs).encode() if champs else None
            r = urllib.request.Request(f"http://127.0.0.1:{s.server_port}{chemin}", donnees, entetes or {})
            try:
                with urllib.request.urlopen(r) as rep:
                    return rep.status, rep.read().decode()
            except urllib.error.HTTPError as e:
                return e.code, e.read().decode()

        return ecran, appeler

    yield _ouvrir
    for s in serveurs:
        s.shutdown()
        s.server_close()


def plan_de(html):
    return re.search(r'name="plan" value="([^"]+)"', html)[1]


def test_parcours(ouvrir, maison, poser):
    f = poser(maison / "Downloads/a.pdf")
    ecran, appeler = ouvrir()
    j = ecran.jeton
    assert "Remettre comme avant" not in appeler()[1]
    html = appeler("/regarder", jeton=j)[1]
    assert "Je peux ranger 1 fichier" in html and f.exists()
    assert "1 fichier rangés" not in (fait := appeler("/ranger", jeton=j, plan=plan_de(html))[1])
    assert "1 fichier rangé" in fait and not f.exists()
    assert appeler("/ranger", jeton=j, plan=plan_de(html))[0] == 409, "double clic"
    assert "1 fichier remis en place" in appeler("/annuler", jeton=j)[1] and f.exists()


def test_un_autre_site_ne_peut_rien(ouvrir, maison, poser):
    f = poser(maison / "Downloads/a.pdf")
    ecran, appeler = ouvrir()
    html = appeler("/regarder", jeton=ecran.jeton)[1]
    assert appeler("/ranger", jeton="faux", plan=plan_de(html))[0] == 403
    assert appeler("/ranger", {"Host": "mechant.example"}, jeton=ecran.jeton, plan=plan_de(html))[0] == 403
    assert appeler("/", {"Host": "mechant.example"})[0] == 403
    assert f.exists()


def test_grand_rangement_demande_le_code(ouvrir, maison, poser):
    for i in range(4):
        poser(maison / f"Downloads/{i}.pdf", str(i))
    ecran, appeler = ouvrir(seuil=3, code="2468")
    j = ecran.jeton
    html = appeler("/regarder", jeton=j)[1]
    assert appeler("/ranger", jeton=j, plan=plan_de(html))[0] == 403
    assert appeler("/ranger", jeton=j, plan=plan_de(html), code="1111")[0] == 403
    assert (maison / "Downloads/0.pdf").exists()
    assert appeler("/ranger", jeton=j, plan=plan_de(html), code="2468")[0] == 200
    assert not (maison / "Downloads/0.pdf").exists()


def test_grand_rangement_sans_code_defini(ouvrir, maison, poser):
    for i in range(4):
        poser(maison / f"Downloads/{i}.pdf", str(i))
    ecran, appeler = ouvrir(seuil=3)
    html = appeler("/regarder", jeton=ecran.jeton)[1]
    assert 'action="/ranger"' not in html
    assert appeler("/ranger", jeton=ecran.jeton, plan=ecran.plan.id, code="")[0] == 403


def test_nom_de_fichier_piege(ouvrir, maison, poser):
    poser(maison / "Downloads/a&lt;b&'.pdf")
    ecran, appeler = ouvrir()
    assert "a&amp;lt;b&amp;&#x27;.pdf" in appeler("/regarder", jeton=ecran.jeton)[1]


def test_code_bloque_apres_cinq_essais(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPAGNON_DONNEES", str(tmp_path))
    accord.definir("2468")
    assert "2468" not in (tmp_path / "reglages.json").read_text()
    t = [1000.0]
    g = accord.Gardien(accord.config.lire()["code"], lambda: t[0])
    assert not any(g.accepte("0000") for _ in range(5))
    assert not g.accepte("2468")
    t[0] += 301
    assert g.accepte("2468")
