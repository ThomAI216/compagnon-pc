"""Répond à Opensky comme son serveur Whisper, sur ce PC seulement (127.0.0.1)."""
import json
import logging
import os
import threading
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .. import config
from . import modele
from .moteurs import ElevenLabs, Parakeet, corriger

journal = logging.getLogger("compagnon.voix")
TAILLE_MAX = 16 * 1024 * 1024  # deux minutes de voix tiennent dans 6 Mo


def lire_formulaire(type_contenu: str, corps: bytes) -> dict[str, bytes]:
    message = BytesParser(policy=HTTP).parsebytes(
        b"Content-Type: " + type_contenu.encode("latin-1") + b"\r\n\r\n" + corps
    )
    if not message.is_multipart():
        raise ValueError("formulaire attendu")
    return {
        p.get_param("name", header="content-disposition"): p.get_payload(decode=True) or b""
        for p in message.iter_parts()
    }


def creer_serveur(port: int, corrections: dict[str, str]) -> ThreadingHTTPServer:
    class Requete(BaseHTTPRequestHandler):
        def rendre(self, code: int, objet: dict):
            corps = json.dumps(objet).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)

        def permis(self) -> bool:
            # Une page web ouverte dans le navigateur ne doit pas pouvoir s'en servir.
            hote = self.headers.get("Host", "")
            return hote == f"127.0.0.1:{self.server.server_port}" and not self.headers.get("Origin")

        def do_GET(self):
            if self.path != "/health" or not self.permis():
                return self.rendre(404, {})
            pret = self.server.moteur is not None
            self.rendre(200 if pret else 503, {"status": "ok" if pret else "loading"})

        def do_POST(self):
            if self.path != "/inference" or not self.permis():
                self.close_connection = True
                return self.rendre(404, {})
            moteur = self.server.moteur
            taille = int(self.headers.get("Content-Length") or 0)
            if moteur is None or not 0 < taille <= TAILLE_MAX:
                self.close_connection = True
                return self.rendre(503 if moteur is None else 413, {})
            try:
                champs = lire_formulaire(self.headers.get("Content-Type", ""), self.rfile.read(taille))
                langue = champs.get("language", b"fr").decode()
                texte = moteur.transcrire(champs["file"], langue)
            except Exception as erreur:
                # Le type seulement : ni la voix ni les mots ne vont dans le journal.
                journal.error("transcription impossible : %s", type(erreur).__name__)
                return self.rendre(500, {})
            self.rendre(200, {"text": corriger(texte, corrections)})

        def log_message(self, *_):
            pass

    serveur = ThreadingHTTPServer(("127.0.0.1", port), Requete)
    serveur.daemon_threads = True
    serveur.moteur = None
    return serveur


def choisir_moteur(reglages: dict):
    local = Parakeet(modele.dossier_modele())
    if reglages["moteur"] != "elevenlabs":
        return local
    cle = os.environ.get("ELEVENLABS_API_KEY")
    if not cle:
        journal.error("ELEVENLABS_API_KEY manque : la voix reste sur ce PC")
        return local
    return ElevenLabs(cle, reglages["noms"], local)


def lancer() -> None:
    reglages = config.lire()
    if not modele.present():
        raise SystemExit("Le modèle manque. Lancez : compagnon modele")
    serveur = creer_serveur(reglages["port_voix"], reglages["corrections"])

    def charger():
        try:
            serveur.moteur = choisir_moteur(reglages)
            journal.info("prêt (%s)", serveur.moteur.nom)
        except Exception:
            journal.exception("le modèle ne se charge pas")
            serveur.shutdown()

    threading.Thread(target=charger, daemon=True).start()
    serveur.serve_forever()
