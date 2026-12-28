"""Le garde-fou principal : aucun code du programme ne sait effacer un fichier."""
import ast
from pathlib import Path

SOURCES = Path(__file__).parent.parent / "src/compagnon"
INTERDITS = {
    "remove", "unlink", "rmtree", "rmdir", "removedirs", "truncate", "send2trash", "DeleteFileW",
    "SHFileOperationW", "system", "popen", "Popen", "run", "check_call", "check_output", "call",
    "startfile", "move", "copyfile", "copy2",
}


def trouver(source: str) -> set[str]:
    noms = set()
    for n in ast.walk(ast.parse(source)):
        if isinstance(n, ast.Attribute):
            noms.add(n.attr)
        elif isinstance(n, ast.Name):
            noms.add(n.id)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            noms |= {a.name.split(".")[0] for a in n.names} & {"shutil", "subprocess"}
            noms |= {a.name for a in n.names}
    return noms & (INTERDITS | {"shutil", "subprocess"})


def test_aucune_suppression():
    for fichier in SOURCES.rglob("*.py"):
        assert not trouver(fichier.read_text(encoding="utf-8")), fichier


def test_os_replace_ne_sert_jamais_aux_fichiers_de_la_personne():
    for fichier in (SOURCES / "dossiers").rglob("*.py"):
        arbre = ast.parse(fichier.read_text(encoding="utf-8"))
        for n in ast.walk(arbre):
            assert not (isinstance(n, ast.Attribute) and n.attr == "replace"), fichier


def test_le_controle_voit_une_suppression():
    assert trouver("import os\nos.remove('x')") == {"remove"}
    assert trouver("from shutil import rmtree") == {"rmtree"}
    assert "unlink" in trouver("from pathlib import Path\nPath('x').unlink()")
