"""Réglages, dans un fichier JSON du dossier de données. Jamais de clé d'API ici."""
import json
import os
import sys
from pathlib import Path

DEFAUTS = {
    "moteur": "parakeet",  # ou "elevenlabs" : la voix quitte alors le PC
    "port_voix": 8178,
    "port_dossiers": 8179,
    "noms": ["Duolingo", "WhatsApp", "Outlook", "Gmail"],
    "corrections": {
        "duo lingo": "Duolingo",
        "duolinguo": "Duolingo",
        "what's app": "WhatsApp",
        "whats app": "WhatsApp",
        "watsapp": "WhatsApp",
        "g mail": "Gmail",
        "out look": "Outlook",
    },
    "accord_au_dela_de": 50,  # nombre de fichiers à partir duquel il faut le code du proche
    "code": None,
}


def dossier_donnees() -> Path:
    if perso := os.environ.get("COMPAGNON_DONNEES"):
        base = Path(perso)
    elif sys.platform == "win32":
        base = Path(os.environ["LOCALAPPDATA"]) / "Compagnon"
    else:
        base = Path.home() / ".local/share/compagnon"
    base.mkdir(parents=True, exist_ok=True)
    return base


def lire() -> dict:
    fichier = dossier_donnees() / "reglages.json"
    if not fichier.exists():
        return dict(DEFAUTS)
    # Un fichier abîmé doit se voir : revenir aux défauts effacerait le code du proche.
    return {**DEFAUTS, **json.loads(fichier.read_text(encoding="utf-8"))}


def ecrire(reglages: dict) -> None:
    fichier = dossier_donnees() / "reglages.json"
    brouillon = fichier.with_suffix(".tmp")
    brouillon.write_text(json.dumps(reglages, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(brouillon, fichier)
