"""Ce qui n'existe que sous Windows."""
import sys

import pytest

if sys.platform != "win32":
    pytest.skip("Windows seulement", allow_module_level=True)

import ctypes
import winreg
from ctypes import wintypes

from compagnon.dossiers import lieux as module_lieux
from compagnon.dossiers.plan import proposer
from compagnon.dossiers.ranger import Journal, annuler, executer

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateFileW.restype = wintypes.HANDLE
k32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
]
k32.CloseHandle.argtypes = [wintypes.HANDLE]
k32.SetFileAttributesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD]


@pytest.fixture
def journal(tmp_path):
    return Journal(tmp_path / "journal.jsonl")


def test_fichier_ouvert_dans_un_autre_programme(maison, lieux, poser, photo, journal):
    ouvert = poser(maison / "Downloads/lettre.docx", "lettre")
    poser(maison / "Downloads/facture.pdf", "facture")
    avant = photo(maison)
    plan = proposer(lieux)
    prise = k32.CreateFileW(str(ouvert), 0x80000000, 1, None, 3, 0, None)  # lecture, sans droit de renommer
    assert prise not in (None, wintypes.HANDLE(-1).value)
    try:
        bilan = executer(plan, journal)
    finally:
        k32.CloseHandle(prise)
    assert bilan.faits == 1 and [n for n, _ in bilan.refuses] == ["lettre.docx"]
    assert ouvert.read_text() == "lettre"
    annuler(journal)
    assert photo(maison) == avant


def test_annuler_reessaie_apres_un_fichier_occupe(maison, lieux, poser, photo, journal):
    poser(maison / "Downloads/a.pdf", "a")
    poser(maison / "Downloads/b.pdf", "b")
    avant = photo(maison)
    executer(proposer(lieux), journal)
    prise = k32.CreateFileW(
        str(maison / "Downloads/Rangé/Documents/a.pdf"), 0x80000000, 1, None, 3, 0, None
    )
    try:
        assert annuler(journal).faits == 1
    finally:
        k32.CloseHandle(prise)
    assert annuler(journal).faits == 1
    assert photo(maison) == avant


@pytest.mark.parametrize("attribut", [0x2, 0x4, 0x1000], ids=["caché", "système", "hors ligne"])
def test_fichiers_speciaux_ignores(maison, lieux, poser, attribut):
    f = poser(maison / "Downloads/a.pdf")
    assert k32.SetFileAttributesW(str(f), attribut)
    if not f.lstat().st_file_attributes & attribut:
        pytest.skip("attribut refusé par ce système de fichiers")
    assert proposer(lieux).actions == []


def test_vrais_dossiers(maison, monkeypatch):
    """Bureau déplacé dans OneDrive : c'est Windows qui dit où il est."""
    bureau = maison / "OneDrive/Bureau"
    bureau.mkdir(parents=True)
    valeurs = {"Desktop": r"%PAPI%\OneDrive\Bureau"}
    monkeypatch.setenv("PAPI", str(maison))
    monkeypatch.setattr(module_lieux.Path, "home", classmethod(lambda c: maison))

    def lire(cle, nom):
        if nom in valeurs:
            return valeurs[nom], winreg.REG_EXPAND_SZ
        raise FileNotFoundError

    monkeypatch.setattr(winreg, "QueryValueEx", lire)
    trouves = module_lieux.trouver()
    assert trouves.a_ranger == (maison / "Downloads", bureau.resolve())


def test_la_vraie_base_de_registre_repond():
    module_lieux.trouver()


def test_chemin_tres_long(maison, lieux, poser, photo, journal):
    f = poser(maison / "Downloads" / ("n" * (250 - len(str(maison / "Downloads"))) + ".pdf"), "long")
    avant = photo(maison)
    executer(proposer(lieux), journal)
    annuler(journal)
    assert photo(maison) == avant and f.exists()
