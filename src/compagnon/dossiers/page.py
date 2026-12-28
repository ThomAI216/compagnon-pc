"""L'écran : gros textes, gros boutons espacés, un seul choix à la fois."""
import secrets
import threading
from collections import Counter
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from .. import config
from .accord import Gardien
from .lieux import Lieux, trouver
from .plan import Plan, proposer
from .ranger import Bilan, Journal, Refus, annuler, executer

STYLE = """
:root{color-scheme:light}*{box-sizing:border-box}
body{margin:0;background:#f7f5f0;color:#1b1b1b;font:26px/1.45 'Segoe UI',system-ui,sans-serif}
main{max-width:900px;margin:0 auto;padding:40px 28px 80px}
h1{font-size:44px;line-height:1.15;margin:0 0 20px;text-wrap:balance}
p{margin:0 0 20px}form{margin:32px 0}
button{display:block;width:100%;min-height:96px;padding:20px 28px;border-radius:18px;
border:3px solid #17492f;background:#17492f;color:#fff;font:600 30px 'Segoe UI',system-ui,sans-serif;
text-align:left;cursor:pointer}
button.second{background:#fff;color:#17492f}
button:focus-visible,summary:focus-visible,input:focus-visible{outline:6px solid #e0a100;outline-offset:4px}
button[disabled]{opacity:.55}
ul{list-style:none;padding:0;margin:0 0 20px}li{padding:14px 0;border-bottom:2px solid #ddd6c8}
li b{font-variant-numeric:tabular-nums}
summary{cursor:pointer;padding:18px 0;font-weight:600}
.petit{font-size:20px;color:#4a4a4a;overflow-wrap:anywhere}
label{display:block;margin-bottom:12px}
input{font:32px 'Segoe UI',sans-serif;padding:16px;width:100%;border:3px solid #6b6b6b;border-radius:14px;margin-bottom:24px}
"""
# Une main qui tremble clique souvent deux fois : le second clic ne doit rien faire.
SCRIPT = (
    "addEventListener('submit',e=>{const b=e.target.querySelector('button');"
    "if(b.disabled){e.preventDefault();return}setTimeout(()=>{b.disabled=true;b.textContent='Un instant…'})})"
)


def fichiers(n: int) -> str:
    return "1 fichier" if n == 1 else f"{n} fichiers"


class Ecran:
    def __init__(self, lieux: Lieux, journal: Journal, gardien: Gardien, seuil: int):
        self.lieux, self.journal, self.gardien, self.seuil = lieux, journal, gardien, seuil
        self.jeton = secrets.token_urlsafe(24)
        self.verrou = threading.Lock()
        self.plan: Plan | None = None

    def bouton(self, vers: str, texte: str, classe: str = "", dedans: str = "") -> str:
        return (
            f'<form method="post" action="{vers}"><input type="hidden" name="jeton" value="{self.jeton}">'
            f'{dedans}<button class="{classe}">{escape(texte)}</button></form>'
        )

    def accueil(self, message: str = "") -> str:
        annulable = self.journal.dernier_lot() is not None
        return (
            f"<h1>{escape(message) or 'Mes dossiers'}</h1>"
            "<p>Rien n’est jamais effacé. Tout peut revenir à sa place.</p>"
            + self.bouton("/regarder", "Regarder ce qu’il y a à ranger")
            + (self.bouton("/annuler", "Remettre comme avant", "second") if annulable else "")
        )

    def proposition(self, erreur: str = "") -> str:
        plan = self.plan
        if not plan.actions:
            return self.accueil("Tout est déjà rangé")
        genres = Counter(a.genre for a in plan.actions)
        lignes = [
            ("ranger", "à classer dans « Rangé »"),
            ("copie", "à mettre dans « À vérifier » (copies identiques)"),
            ("a_verifier", "à mettre dans « À vérifier » (vieux téléchargements)"),
        ]
        liste = "".join(f"<li><b>{fichiers(genres[g])}</b> {t}</li>" for g, t in lignes if genres[g])
        detail = "".join(
            f'<li class="petit"><b>{escape(a.source.name)}</b><br>{escape(a.raison)} → {escape(str(a.cible.parent))}</li>'
            for a in plan.actions
        )
        n = len(plan.actions)
        cache = f'<input type="hidden" name="plan" value="{plan.id}">'
        if n > self.seuil and not self.gardien.defini:
            action = "<p>C’est un grand rangement. Il faut d’abord qu’un proche choisisse un code sur ce PC.</p>"
        else:
            if n > self.seuil:
                cache += (
                    "<label for=code>C’est un grand rangement. Demandez le code à votre proche.</label>"
                    '<input id=code name=code type=password inputmode=numeric autocomplete=off>'
                )
            action = self.bouton("/ranger", f"Ranger {fichiers(n)}", dedans=cache)
        return (
            f"<h1>{escape(erreur) or f'Je peux ranger {fichiers(n)}'}</h1><ul>{liste}</ul>{action}"
            '<form action="/"><button class="second">Ne rien changer</button></form>'
            f"<details><summary>Voir la liste</summary><ul>{detail}</ul></details>"
        )

    def resultat(self, bilan: Bilan, titre: str) -> str:
        refuses = "".join(
            f'<li class="petit"><b>{escape(nom)}</b> : {escape(r)}</li>' for nom, r in bilan.refuses
        )
        suite = f"<p>Resté à sa place : {fichiers(len(bilan.refuses))}</p><ul>{refuses}</ul>" if refuses else ""
        return self.accueil(titre) + suite

    def agir(self, chemin: str, champs: dict[str, str]) -> tuple[int, str]:
        with self.verrou:
            if chemin == "/regarder":
                self.plan = proposer(self.lieux)
                return 200, self.proposition()
            if chemin == "/annuler":
                bilan = annuler(self.journal)
                if bilan is None:
                    return 200, self.accueil("Il n’y a rien à remettre")
                return 200, self.resultat(bilan, f"{fichiers(bilan.faits)} remis en place")
            if chemin == "/ranger":
                plan = self.plan
                # On n'exécute que la liste qui est à l'écran, une seule fois.
                if plan is None or plan.fait or champs.get("plan") != plan.id:
                    return 409, self.accueil("Cette liste n’est plus à jour")
                if len(plan.actions) > self.seuil and not self.gardien.accepte(champs.get("code", "")):
                    return 403, self.proposition("Ce code ne va pas")
                try:
                    bilan = executer(plan, self.journal)
                except Refus as e:
                    return 409, self.accueil(str(e).capitalize())
                return 200, self.resultat(bilan, f"{fichiers(bilan.faits)} rangé" + ("s" if bilan.faits > 1 else ""))
        return 404, self.accueil("Page inconnue")


def creer_serveur(ecran: Ecran, port: int) -> ThreadingHTTPServer:
    class Requete(BaseHTTPRequestHandler):
        def rendre(self, code: int, contenu: str):
            corps = (
                '<!doctype html><html lang="fr"><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width"><title>Mes dossiers</title>'
                f"<style>{STYLE}</style><main>{contenu}</main>"
                f'<script nonce="{ecran.jeton}">{SCRIPT}</script></html>'
            ).encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(corps)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header(
                "Content-Security-Policy",
                f"default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-{ecran.jeton}'; "
                "form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
            )
            self.end_headers()
            self.wfile.write(corps)

        def permis(self) -> bool:
            # Contre un site qui se ferait passer pour ce PC (DNS rebinding).
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if not self.permis():
                return self.rendre(403, "<h1>Refusé</h1>")
            if self.path.split("?")[0] != "/":
                return self.rendre(404, ecran.accueil("Page inconnue"))
            self.rendre(200, ecran.accueil())

        def do_POST(self):
            taille = int(self.headers.get("Content-Length") or 0)
            if not self.permis() or not 0 <= taille <= 4096:
                self.close_connection = True
                return self.rendre(403, "<h1>Refusé</h1>")
            brut = parse_qs(self.rfile.read(taille).decode("utf-8", "replace"))
            champs = {c: v[0] for c, v in brut.items()}
            if not secrets.compare_digest(champs.get("jeton", "").encode(), ecran.jeton.encode()):
                return self.rendre(403, ecran.accueil("Recommencez, s’il vous plaît"))
            self.rendre(*ecran.agir(self.path, champs))

        def log_message(self, *_):
            pass

    serveur = ThreadingHTTPServer(("127.0.0.1", port), Requete)
    serveur.daemon_threads = True
    return serveur


def lancer(lieux: Lieux | None = None) -> None:
    reglages = config.lire()
    journal = Journal(config.dossier_donnees() / "rangements.jsonl")
    ecran = Ecran(lieux or trouver(), journal, Gardien(reglages["code"]), reglages["accord_au_dela_de"])
    creer_serveur(ecran, reglages["port_dossiers"]).serve_forever()
