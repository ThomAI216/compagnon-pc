import io
import json
import threading
import urllib.error
import urllib.request
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pytest

from compagnon.config import DEFAUTS
from compagnon.voix.moteurs import ElevenLabs, corriger
from compagnon.voix.serveur import creer_serveur, lire_formulaire


def wav(secondes=1.0):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes(np.zeros(int(16000 * secondes), "<i2").tobytes())
    return b.getvalue()


class Faux:
    nom = "faux"

    def __init__(self, texte="ouvre duo lingo"):
        self.texte, self.recus = texte, []

    def transcrire(self, son, langue):
        self.recus.append((son, langue))
        return self.texte


def ouvrir(serveur):
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{serveur.server_port}"


def formulaire(son):
    corps = (
        b'--L\r\nContent-Disposition: form-data; name="file"; filename="c.wav"\r\n\r\n' + son
        + b'\r\n--L\r\nContent-Disposition: form-data; name="language"\r\n\r\nfr\r\n--L--\r\n'
    )
    return corps, {"Content-Type": "multipart/form-data; boundary=L"}


def code(requete):
    try:
        with urllib.request.urlopen(requete) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, None


def test_service():
    s = creer_serveur(0, DEFAUTS["corrections"])
    base = ouvrir(s)
    son = wav()[:-2] + b"\r\n"  # un son peut finir comme une ligne de formulaire
    corps, entetes = formulaire(son)
    assert code(base + "/health")[0] == 503
    assert code(urllib.request.Request(base + "/inference", corps, entetes))[0] == 503
    s.moteur = Faux()
    assert code(base + "/health") == (200, {"status": "ok"})
    assert code(urllib.request.Request(base + "/inference", corps, entetes)) == (200, {"text": "ouvre Duolingo"})
    assert s.moteur.recus == [(son, "fr")]
    for mauvais in ({"Origin": "https://mechant.example"}, {"Host": "mechant.example"}):
        assert code(urllib.request.Request(base + "/inference", corps, entetes | mauvais))[0] == 404
    assert code(urllib.request.Request(base + "/inference", b"n'importe quoi", entetes))[0] == 500
    assert len(s.moteur.recus) == 1
    s.shutdown()


@pytest.mark.parametrize(
    "entendu, attendu",
    [
        ("Ouvre Duo Lingo.", "Ouvre Duolingo."),
        ("ouvre What’s App", "ouvre WhatsApp"),
        ("le duolinguo", "le Duolingo"),
        ("un gmailleur", "un gmailleur"),
        ("Arrête", "Arrête"),
    ],
)
def test_corrections(entendu, attendu):
    assert corriger(entendu, DEFAUTS["corrections"]) == attendu


def test_elevenlabs_et_secours():
    vus = []

    class Api(BaseHTTPRequestHandler):
        def do_POST(self):
            corps = self.rfile.read(int(self.headers["Content-Length"]))
            vus.append((self.headers["xi-api-key"], corps, lire_formulaire(self.headers["Content-Type"], corps)))
            reponse = b'{"text": " Bonjour "}' if len(vus) == 1 else b"{}"
            self.send_response(200 if len(vus) == 1 else 401)
            self.send_header("Content-Length", str(len(reponse)))
            self.end_headers()
            self.wfile.write(reponse)

        def log_message(self, *_):
            pass

    base = ouvrir(HTTPServer(("127.0.0.1", 0), Api))
    secours = Faux("local")
    m = ElevenLabs("cle", ["Duolingo", "Outlook"], secours, base)
    son = wav()
    assert m.transcrire(son, "fr") == "Bonjour"
    cle, corps, champs = vus[0]
    assert cle == "cle" and champs["file"] == son
    assert champs["model_id"] == b"scribe_v3" and champs["language_code"] == b"fr"
    assert corps.count(b'name="keyterms"') == 2
    assert m.transcrire(son, "fr") == "local", "refus de l'API : le PC prend le relais"
    m.adresse = "http://127.0.0.1:9"
    assert m.transcrire(son, "fr") == "local", "hors ligne : pareil"


def test_alphabet():
    from types import SimpleNamespace

    from compagnon.voix.alphabet import imposer

    vocab = {0: " Stop", 1: " Стоп", 2: "é", 3: "<blk>", 4: "'", 5: "λ", 6: "œ", 7: "12"}
    asr = SimpleNamespace(_vocab=vocab, _decode=lambda j, e, s: (np.zeros(8, np.float32), 1, "etat"))
    imposer(asr)
    scores, pas, etat = asr._decode([], None, None)
    assert np.isneginf(scores).nonzero()[0].tolist() == [1, 5] and (pas, etat) == (1, "etat")


@pytest.mark.modele
def test_vrai_modele():
    from compagnon.voix import modele
    from compagnon.voix.moteurs import Parakeet

    if not modele.present():
        pytest.skip("modèle absent")
    m = Parakeet(modele.dossier_modele())
    assert m.transcrire(wav(1), "fr") == "" and m.transcrire(wav(0.05), "fr") == ""
    with open(__file__.replace("test_voix.py", "calculatrice.wav"), "rb") as f:
        assert "ouvre la calculatrice" in m.transcrire(f.read(), "fr").lower()
