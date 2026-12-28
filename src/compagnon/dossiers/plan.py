"""Regarde les dossiers et propose un rangement. Ne modifie rien."""
import hashlib
import json
import os
import re
import secrets
import stat
import time
from collections import defaultdict
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path

from .lieux import Lieux

REGLES = json.loads(files(__package__).joinpath("regles.json").read_text(encoding="utf-8"))
CATEGORIES = {ext: nom for nom, exts in REGLES["categories"].items() for ext in exts}
# Caché, système, lien, et fichiers OneDrive qui ne sont pas vraiment sur le disque :
# les lire les téléchargerait tous.
ATTRIBUTS_EXCLUS = 0x2 | 0x4 | 0x400 | 0x1000 | 0x40000 | 0x400000
NOM_DE_COPIE = re.compile(r"(\(\d+\)|copie|copy)", re.IGNORECASE)


@dataclass(frozen=True)
class Fichier:
    chemin: Path
    taille: int
    modifie_ns: int


@dataclass(frozen=True)
class Action:
    genre: str  # "ranger", "copie" ou "a_verifier"
    source: Path
    cible: Path
    taille: int
    modifie_ns: int
    raison: str
    empreinte: str | None = None
    original: Path | None = None  # la copie identique qui ne bouge pas


@dataclass
class Plan:
    lieux: Lieux
    actions: list[Action]
    laisses: int
    illisibles: int = 0
    id: str = field(default_factory=lambda: secrets.token_urlsafe(9))
    fait: bool = False


def extension(chemin: Path) -> str:
    return chemin.suffix[1:].lower()


def ordinaire(infos: os.stat_result, nom: str) -> bool:
    return (
        stat.S_ISREG(infos.st_mode)
        and not nom.startswith((".", "~$"))
        and not getattr(infos, "st_file_attributes", 0) & ATTRIBUTS_EXCLUS
    )


def empreinte(chemin: Path) -> str:
    with chemin.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def lister(dossier: Path, profond: bool, erreurs: list) -> list[Fichier]:
    trouves, reste = [], [dossier]
    while reste:
        ici = reste.pop()
        try:
            entrees = list(os.scandir(ici))
        except OSError as e:
            erreurs.append(e)
            continue
        # Un dossier de programme ou de catalogue photo casse si on lui prend un fichier.
        if ici != dossier and any(extension(Path(e.name)) in REGLES["marques_de_programme"] for e in entrees):
            continue
        for e in entrees:
            try:
                # Sous Windows, DirEntry.stat ne donne pas le disque : os.lstat, si.
                infos = os.lstat(e.path)
            except OSError as erreur:
                erreurs.append(erreur)
                continue
            if ordinaire(infos, e.name):
                trouves.append(Fichier(Path(e.path), infos.st_size, infos.st_mtime_ns))
            elif (
                profond
                and stat.S_ISDIR(infos.st_mode)
                and not e.name.startswith(".")
                and not getattr(infos, "st_file_attributes", 0) & ATTRIBUTS_EXCLUS
                and e.name not in REGLES["dossiers_intouchables"]
                and e.name != REGLES["dossier_a_verifier"]
            ):
                reste.append(Path(e.path))
    return trouves


def dossier_a_verifier(lieux: Lieux, racine: Path) -> Path:
    """Sur le même disque que le fichier : changer de disque voudrait dire copier puis effacer."""
    meme = os.stat(lieux.maison).st_dev == os.stat(racine).st_dev
    return (lieux.maison if meme else racine) / REGLES["dossier_a_verifier"]


def proposer(lieux: Lieux, maintenant: float | None = None) -> Plan:
    maintenant = time.time() if maintenant is None else maintenant
    erreurs: list = []
    actions: dict[Path, Action] = {}
    en_vrac = {r: lister(r, False, erreurs) for r in lieux.a_ranger}
    age = lambda f: maintenant - f.modifie_ns / 1e9
    # Un fichier tout récent est peut-être en train d'être écrit.
    calmes = {
        r: [f for f in fs if age(f) > REGLES["minutes_de_repos"] * 60] for r, fs in en_vrac.items()
    }

    for racine, fichiers in calmes.items():
        for f in fichiers:
            for regle in REGLES["a_verifier"]:
                if extension(f.chemin) in regle["extensions"] and age(f) > regle["jours"] * 86400:
                    cible = dossier_a_verifier(lieux, racine) / racine.name / f.chemin.name
                    actions[f.chemin] = Action(
                        "a_verifier", f.chemin, cible, f.taille, f.modifie_ns, regle["raison"]
                    )

    # Des copies exactes, au bit près. Une photo qui ressemble à une autre n'en est pas une.
    mobiles = {f.chemin: r for r, fs in calmes.items() for f in fs if f.chemin not in actions}
    tailles = defaultdict(dict)
    for racine in (*lieux.a_lire, *lieux.a_ranger):
        for f in lister(racine, True, erreurs):
            if f.taille and extension(f.chemin) in CATEGORIES:
                tailles[f.taille][f.chemin] = f
    for groupe in tailles.values():
        if len(groupe) < 2 or not mobiles.keys() & groupe.keys():
            continue
        pareils = defaultdict(list)
        for f in groupe.values():
            try:
                pareils[empreinte(f.chemin)].append(f)
            except OSError as e:
                erreurs.append(e)
        for somme, copies in pareils.items():
            # On garde de préférence celle qu'il a rangée lui-même, sinon la plus ancienne.
            copies.sort(
                key=lambda f: (
                    f.chemin in mobiles,
                    bool(NOM_DE_COPIE.search(f.chemin.stem)),
                    f.modifie_ns,
                    str(f.chemin),
                )
            )
            for f in copies[1:]:
                if racine := mobiles.get(f.chemin):
                    actions[f.chemin] = Action(
                        "copie",
                        f.chemin,
                        dossier_a_verifier(lieux, racine) / racine.name / f.chemin.name,
                        f.taille,
                        f.modifie_ns,
                        "copie identique",
                        somme,
                        copies[0].chemin,
                    )

    laisses = 0
    for racine, fichiers in en_vrac.items():
        for f in fichiers:
            if f.chemin in actions:
                continue
            categorie = CATEGORIES.get(extension(f.chemin))
            if not categorie or f not in calmes[racine]:
                laisses += 1
                continue
            cible = racine / REGLES["dossier_range"] / categorie
            if categorie in REGLES["par_annee"]:
                cible /= time.strftime("%Y", time.localtime(f.modifie_ns / 1e9))
            actions[f.chemin] = Action(
                "ranger", f.chemin, cible / f.chemin.name, f.taille, f.modifie_ns, categorie
            )
    ordre = sorted(actions.values(), key=lambda a: (a.genre, str(a.source)))
    return Plan(lieux, ordre, laisses, len(erreurs))
