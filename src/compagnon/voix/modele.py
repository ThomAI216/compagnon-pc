"""Téléchargement du modèle Parakeet (NVIDIA, CC BY 4.0), version et empreintes figées."""
import hashlib
import os
import urllib.request
from pathlib import Path

from ..config import dossier_donnees

REVISION = "14bad591109f9512ad41f964d38c55b3c5d4a67e"
BASE = f"https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx/resolve/{REVISION}/"
FICHIERS = {
    "config.json": "eaab520009b972fb278a2ecdadb80661031aac7d14cda8b23b6a89eefe1ddd1c",
    "vocab.txt": "d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d",
    "decoder_joint-model.int8.onnx": "4a4a463225c6fb65618ce2d26b4a38e825a372a170b7dcbc1cd23a3e6d6dc5b0",
    "encoder-model.int8.onnx": "9aae7296cc0207f48dab8f983a8a359ec21cf7bdc224d0e70af1a817681cc441",
}


def dossier_modele() -> Path:
    return dossier_donnees() / "parakeet-v3"


def empreinte(fichier: Path) -> str:
    with fichier.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def present() -> bool:
    return all((dossier_modele() / nom).is_file() for nom in FICHIERS)


def telecharger(dire=print) -> Path:
    dossier = dossier_modele()
    dossier.mkdir(parents=True, exist_ok=True)
    for nom, attendu in FICHIERS.items():
        cible = dossier / nom
        if cible.is_file() and empreinte(cible) == attendu:
            continue
        dire(f"Téléchargement de {nom}…")
        partiel = cible.with_name(nom + ".partiel")
        with urllib.request.urlopen(BASE + nom, timeout=60) as source, partiel.open("wb") as f:
            while bloc := source.read(1 << 20):
                f.write(bloc)
        if empreinte(partiel) != attendu:
            raise RuntimeError(f"{nom} est incomplet ou modifié. Relancez l'installation.")
        os.replace(partiel, cible)
    return dossier
