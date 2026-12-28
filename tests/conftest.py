import os
import time

import pytest

from compagnon.dossiers.lieux import verifier


@pytest.fixture
def maison(tmp_path):
    m = tmp_path / "Papi"
    for nom in ("Downloads", "Desktop", "Documents", "Pictures"):
        (m / nom).mkdir(parents=True)
    return m.resolve()


@pytest.fixture
def lieux(maison):
    return verifier(maison, [maison / "Downloads", maison / "Desktop"], [maison / "Documents", maison / "Pictures"])


@pytest.fixture
def poser():
    def _poser(chemin, contenu="x", jours=2):
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_bytes(contenu.encode() if isinstance(contenu, str) else contenu)
        quand = time.time() - jours * 86400
        os.utime(chemin, (quand, quand))
        return chemin

    return _poser


@pytest.fixture
def photo():
    """L'état complet d'un dossier : chemins et contenus."""
    return lambda racine: {str(p.relative_to(racine)): p.read_bytes() for p in racine.rglob("*") if p.is_file()}
