"""Les dossiers où l'outil a le droit de regarder."""
import os
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Lieux:
    """`a_ranger` : on y range les fichiers en vrac. `a_lire` : on y cherche seulement des copies."""

    maison: Path
    a_ranger: tuple[Path, ...]
    a_lire: tuple[Path, ...]


def trouver() -> Lieux:
    maison = Path.home()
    if sys.platform != "win32":
        noms = [maison / n for n in ("Downloads", "Desktop", "Documents", "Pictures")]
    else:
        # OneDrive peut avoir déplacé ces dossiers. Windows sait où ils sont.
        import winreg

        cles = ["{374DE290-123F-4565-9164-39C4925E467B}", "Desktop", "Personal", "My Pictures"]
        chemin = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        noms = []
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, chemin) as cle:
            for nom, defaut in zip(cles, ("Downloads", "Desktop", "Documents", "Pictures")):
                try:
                    noms.append(Path(os.path.expandvars(winreg.QueryValueEx(cle, nom)[0])))
                except FileNotFoundError:
                    noms.append(maison / defaut)
    return verifier(maison, noms[:2], noms[2:])


def verifier(maison: Path, a_ranger, a_lire) -> Lieux:
    """Refuse un disque entier, le dossier personnel entier ou un dossier de Windows."""
    systeme = [os.environ.get(v) for v in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData")]
    interdits = [Path(s).resolve() for s in systeme if s]
    maison = maison.resolve()

    def bons(dossiers):
        gardes = []
        for d in dossiers:
            if not d.is_dir():
                continue
            d = d.resolve()
            if d == Path(d.anchor) or maison.is_relative_to(d):
                raise ValueError(f"{d} est trop large pour être rangé")
            if any(d.is_relative_to(i) for i in interdits):
                raise ValueError(f"{d} appartient à Windows")
            gardes.append(d)
        return tuple(gardes)

    return Lieux(maison, bons(a_ranger), bons(a_lire))
