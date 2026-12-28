"""Déplace, note chaque geste avant de le faire, et sait tout remettre.

Il n'y a volontairement aucune fonction de suppression dans ce programme :
tests/test_sans_suppression.py échoue si quelqu'un en ajoute une.
"""
import ctypes
import json
import os
import secrets
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .plan import REGLES, Action, Plan, dossier_a_verifier, empreinte, ordinaire

_verrou = threading.RLock()


class Refus(Exception):
    """Un geste que les garde-fous interdisent."""


@dataclass
class Bilan:
    lot: str
    faits: int = 0
    refuses: list[tuple[str, str]] = field(default_factory=list)


def deplacer(source: Path, cible: Path) -> None:
    """Renomme sur le même disque. N'écrase jamais et ne copie jamais."""
    if sys.platform == "win32":
        os.rename(source, cible)  # échoue si la cible existe ou si le disque change
        return
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.renameat2(-100, os.fsencode(source), -100, os.fsencode(cible), 1) != 0:  # NOREPLACE
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(source))


def place_libre(cible: Path) -> Path:
    n = 2
    libre = cible
    while os.path.lexists(libre):
        libre = cible.with_name(f"{cible.stem} ({n}){cible.suffix}")
        n += 1
    return libre


class Journal:
    """Une ligne par geste, écrite sur le disque avant le geste."""

    def __init__(self, fichier: Path):
        self.fichier = fichier

    def noter(self, **ligne) -> None:
        with self.fichier.open("a", encoding="utf-8") as f:
            # Le saut de ligne vient aussi avant : une ligne tronquée par une coupure
            # ne doit pas abîmer celle-ci.
            f.write("\n" + json.dumps({"quand": time.time(), **ligne}, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def lignes(self) -> list[dict]:
        if not self.fichier.exists():
            return []
        lues = []
        for brute in self.fichier.read_text(encoding="utf-8", errors="replace").split("\n"):
            try:
                lues.append(json.loads(brute))
            except json.JSONDecodeError:
                continue  # une coupure de courant peut tronquer la dernière ligne
        return lues

    def dernier_lot(self) -> str | None:
        lignes = self.lignes()
        annules = {l["lot"] for l in lignes if l["quoi"] == "lot_annule"}
        lots = [l["lot"] for l in lignes if l["quoi"] == "deplace" and l["lot"] not in annules]
        return lots[-1] if lots else None


def verifier(plan: Plan, a: Action) -> None:
    """Tout est revérifié au dernier moment, contre le disque et non contre le plan."""
    racine = next((r for r in plan.lieux.a_ranger if a.source.parent == r), None)
    if racine is None:
        raise Refus("ce fichier n'est pas en vrac dans un dossier autorisé")
    permis = (racine / REGLES["dossier_range"], dossier_a_verifier(plan.lieux, racine))
    if ".." in a.cible.parts or not any(a.cible.is_relative_to(p) for p in permis):
        raise Refus("destination interdite")
    if a.source.parent.resolve() != a.source.parent:
        raise Refus("le dossier a changé")
    infos = os.lstat(a.source)
    if not ordinaire(infos, a.source.name) or (infos.st_size, infos.st_mtime_ns) != (a.taille, a.modifie_ns):
        raise Refus("le fichier a changé depuis la proposition")
    if a.genre == "copie":
        if a.original is None or a.original == a.source:
            raise Refus("l'original manque")
        if empreinte(a.original) != a.empreinte or empreinte(a.source) != a.empreinte:
            raise Refus("les deux fichiers ne sont plus identiques")


def executer(plan: Plan, journal: Journal) -> Bilan:
    with _verrou:
        if plan.fait:
            raise Refus("ce rangement est déjà fait")
        plan.fait = True
        bilan = Bilan(secrets.token_hex(6))
        for a in plan.actions:
            try:
                verifier(plan, a)
                a.cible.parent.mkdir(parents=True, exist_ok=True)
                # Un lien posé à la place du dossier emmènerait le fichier ailleurs.
                if a.cible.parent.resolve() != a.cible.parent:
                    raise Refus("la destination est un lien")
                cible = place_libre(a.cible)
                journal.noter(
                    quoi="deplace", lot=bilan.lot, source=str(a.source), cible=str(cible),
                    genre=a.genre, taille=a.taille,
                )
                deplacer(a.source, cible)
                bilan.faits += 1
            except (Refus, OSError) as e:
                raison = str(e) if isinstance(e, Refus) else "fichier occupé ou inaccessible"
                bilan.refuses.append((a.source.name, raison))
        return bilan


def annuler(journal: Journal) -> Bilan | None:
    """Remet le dernier rangement en place, même s'il a été coupé au milieu."""
    with _verrou:
        lot = journal.dernier_lot()
        if lot is None:
            return None
        bilan = Bilan(lot)
        for l in reversed(journal.lignes()):
            if l["quoi"] != "deplace" or l["lot"] != lot:
                continue
            source, cible = Path(l["source"]), Path(l["cible"])
            if not os.path.lexists(cible):
                if not os.path.lexists(source):
                    bilan.refuses.append((source.name, "déplacé ou supprimé par quelqu'un d'autre"))
                continue  # jamais parti, ou déjà revenu
            try:
                source.parent.mkdir(parents=True, exist_ok=True)
                deplacer(cible, place_libre(source))
                bilan.faits += 1
            except OSError:
                bilan.refuses.append((source.name, "fichier occupé ou inaccessible"))
        # S'il reste un fichier occupé, on pourra réessayer.
        if not any(raison.startswith("fichier occupé") for _, raison in bilan.refuses):
            journal.noter(quoi="lot_annule", lot=lot)
        return bilan
