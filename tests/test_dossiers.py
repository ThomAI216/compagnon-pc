import os
import random
import sys
from collections import Counter
from dataclasses import replace

import pytest

from compagnon.dossiers import ranger
from compagnon.dossiers.lieux import verifier as verifier_lieux
from compagnon.dossiers.plan import proposer
from compagnon.dossiers.ranger import Journal, Refus, annuler, executer


@pytest.fixture
def journal(tmp_path):
    return Journal(tmp_path / "journal.jsonl")


def genres(plan):
    return {a.source.name: a.genre for a in plan.actions}


def test_range_et_remet_exactement(maison, lieux, poser, photo, journal):
    d = maison / "Downloads"
    poser(d / "plage.jpg", "sable")
    poser(d / "facture.pdf", "facture")
    poser(d / "facture (1).pdf", "facture")
    poser(d / "vieux-setup.exe", "prog", jours=200)
    poser(d / "setup.exe", "prog2", jours=5)
    poser(maison / "Desktop/Chrome.lnk", "lien")
    avant = photo(maison)
    plan = proposer(lieux)
    assert photo(maison) == avant, "regarder ne change rien"
    assert genres(plan) == {
        "plage.jpg": "ranger", "facture.pdf": "ranger",
        "facture (1).pdf": "copie", "vieux-setup.exe": "a_verifier",
    }
    bilan = executer(plan, journal)
    assert (bilan.faits, bilan.refuses) == (4, [])
    assert Counter(photo(maison).values()) == Counter(avant.values()), "aucun contenu perdu"
    assert (maison / "À vérifier/Downloads/facture (1).pdf").exists()
    assert (maison / "Desktop/Chrome.lnk").exists() and (d / "setup.exe").exists()
    assert annuler(journal).faits == 4
    assert photo(maison) == avant
    assert annuler(journal) is None


def test_garde_la_copie_rangee_a_la_main(maison, lieux, poser):
    poser(maison / "Pictures/Noël 2019/a.jpg", "sapin", jours=1)
    poser(maison / "Downloads/a.jpg", "sapin", jours=900)
    (action,) = proposer(lieux).actions
    assert action.genre == "copie" and action.source == maison / "Downloads/a.jpg"
    assert action.original == maison / "Pictures/Noël 2019/a.jpg"


def test_ne_touche_pas_aux_doublons_deja_ranges(maison, lieux, poser):
    poser(maison / "Pictures/a.jpg", "z")
    poser(maison / "Documents/album/a.jpg", "z")
    assert proposer(lieux).actions == []


def test_meme_taille_mais_autre_photo(maison, lieux, poser):
    poser(maison / "Downloads/a.jpg", "abc")
    poser(maison / "Downloads/b.jpg", "abd")
    assert set(genres(proposer(lieux)).values()) == {"ranger"}


def test_laisse_les_fichiers_recents_caches_et_inconnus(maison, lieux, poser):
    d = maison / "Downloads"
    poser(d / "en-cours.pdf", jours=0)
    poser(d / ".cache.pdf")
    poser(d / "~$lettre.docx")
    poser(d / "mystere.xyz")
    assert proposer(lieux).actions == []


def test_fichier_modifie_apres_la_proposition(maison, lieux, poser, journal):
    f = poser(maison / "Downloads/lettre.docx", "un")
    plan = proposer(lieux)
    f.write_text("deux mots de plus")
    bilan = executer(plan, journal)
    assert bilan.faits == 0 and len(bilan.refuses) == 1 and f.exists()


def test_original_disparu_la_copie_reste(maison, lieux, poser, journal):
    original = poser(maison / "Pictures/a.jpg", "unique")
    copie = poser(maison / "Downloads/a.jpg", "unique")
    plan = proposer(lieux)
    os.rename(original, maison.parent / "ailleurs.jpg")
    assert executer(plan, journal).faits == 0 and copie.exists()


def test_original_modifie_meme_taille_et_meme_date(maison, lieux, poser, journal):
    original = poser(maison / "Pictures/a.jpg", "aaaa")
    copie = poser(maison / "Downloads/a.jpg", "aaaa")
    plan = proposer(lieux)
    infos = original.stat()
    original.write_text("bbbb")
    os.utime(original, ns=(infos.st_atime_ns, infos.st_mtime_ns))
    assert executer(plan, journal).faits == 0 and copie.exists()


def test_n_ecrase_jamais(maison, lieux, poser, photo, journal):
    poser(maison / "Downloads/note.pdf", "nouveau")
    poser(maison / "Downloads/Rangé/Documents/note.pdf", "ancien")
    executer(proposer(lieux), journal)
    contenus = photo(maison / "Downloads/Rangé/Documents")
    assert contenus == {"note.pdf": b"ancien", "note (2).pdf": b"nouveau"}


def test_deplacer_refuse_une_cible_existante(tmp_path, poser):
    a, b = poser(tmp_path / "a", "a"), poser(tmp_path / "b", "b")
    with pytest.raises(OSError):
        ranger.deplacer(a, b)
    assert (a.read_text(), b.read_text()) == ("a", "b")


def test_annuler_quand_un_nouveau_fichier_a_pris_la_place(maison, lieux, poser, photo, journal):
    f = poser(maison / "Downloads/note.pdf", "ancien")
    executer(proposer(lieux), journal)
    poser(f, "nouveau")
    annuler(journal)
    assert photo(maison / "Downloads") == {"note.pdf": b"nouveau", "note (2).pdf": b"ancien"}


def test_destination_ou_source_hors_des_limites(maison, lieux, poser, journal):
    f = poser(maison / "Downloads/a.pdf")
    g = poser(maison / "Documents/impots.pdf", "y")
    plan = proposer(lieux)
    (a,) = plan.actions
    r = maison / "Downloads/Rangé"
    plan.actions = [
        replace(a, cible=maison / "Documents/a.pdf"),
        replace(a, cible=r / ".." / ".." / "Documents/a.pdf"),
        replace(a, source=g, cible=r / "impots.pdf", modifie_ns=g.stat().st_mtime_ns),
        replace(a, source=g, cible=maison / "Documents/Rangé/impots.pdf", modifie_ns=g.stat().st_mtime_ns),
    ]
    assert executer(plan, journal).faits == 0 and f.exists() and g.exists()


def test_un_plan_ne_sert_qu_une_fois(maison, lieux, poser, journal):
    poser(maison / "Downloads/a.pdf")
    plan = proposer(lieux)
    executer(plan, journal)
    with pytest.raises(Refus):
        executer(plan, journal)


@pytest.mark.skipif(sys.platform == "win32", reason="les liens demandent un droit spécial")
def test_ne_suit_pas_les_liens(maison, lieux, poser, tmp_path, journal):
    dehors = poser(tmp_path / "dehors/secret.pdf", "secret")
    (maison / "Downloads/lien.pdf").symlink_to(dehors)
    (maison / "Downloads/dossier").symlink_to(dehors.parent)
    assert proposer(lieux).actions == []
    f = poser(maison / "Downloads/a.pdf")
    (maison / "Downloads/Rangé").symlink_to(dehors.parent)
    assert executer(proposer(lieux), journal).faits == 0 and f.exists()


def test_dossier_de_programme_ignore(maison, lieux, poser):
    poser(maison / "Documents/Jeu/jeu.exe")
    poser(maison / "Documents/Jeu/image.png", "pixel")
    poser(maison / "Downloads/image.png", "pixel")
    assert genres(proposer(lieux)) == {"image.png": "ranger"}


@pytest.mark.parametrize("large", ["maison", "parent", "racine"])
def test_refuse_un_dossier_trop_large(maison, large):
    from pathlib import Path

    cible = {"maison": maison, "parent": maison.parent, "racine": Path(maison.anchor)}[large]
    with pytest.raises(ValueError):
        verifier_lieux(maison, [cible], [])


@pytest.mark.parametrize("panne", range(1, 6))
def test_coupure_au_milieu(maison, lieux, poser, photo, journal, monkeypatch, panne):
    """Le PC s'éteint juste avant ou juste après un déplacement."""
    for i in range(4):
        poser(maison / f"Downloads/f{i}.pdf", f"contenu {i}")
    avant = photo(maison)
    vrai, compte = ranger.deplacer, [0]

    def coupe(source, cible):
        compte[0] += 1
        if compte[0] == panne:
            raise KeyboardInterrupt
        vrai(source, cible)

    monkeypatch.setattr(ranger, "deplacer", coupe)
    try:
        executer(proposer(lieux), journal)
    except KeyboardInterrupt:
        pass
    monkeypatch.setattr(ranger, "deplacer", vrai)
    with journal.fichier.open("a") as f:
        f.write('{"quoi": "depl')  # ligne tronquée
    annuler(Journal(journal.fichier))
    assert photo(maison) == avant
    assert journal.dernier_lot() is None, "l'annulation est bien notée après la ligne tronquée"


@pytest.mark.parametrize("graine", range(25))
def test_au_hasard_rien_ne_se_perd(maison, lieux, poser, photo, journal, graine):
    r = random.Random(graine)
    lieux_possibles = ["Downloads", "Desktop", "Documents/x", "Pictures/y", "Downloads/sous", "Downloads/Rangé/Photos"]
    for _ in range(40):
        nom = r.choice(["a", "b", "été", "c (1)"]) + r.choice([".jpg", ".pdf", ".exe", ".xyz", ".PNG", ""])
        poser(maison / r.choice(lieux_possibles) / nom, r.choice(["1", "2", "33", ""]), jours=r.choice([0, 1, 200, 800]))
    avant = photo(maison)
    tours = 0
    while (plan := proposer(lieux)).actions and tours < 5:
        executer(plan, journal)
        tours += 1
        assert Counter(photo(maison).values()) == Counter(avant.values())
    assert proposer(lieux).actions == [], "ranger deux fois ne doit rien trouver de nouveau"
    while annuler(journal):
        pass
    assert photo(maison) == avant
