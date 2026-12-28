"""compagnon voix | dossiers | modele | code"""
import getpass
import logging
import sys

from . import config

AIDE = """compagnon voix      écoute pour Opensky
compagnon dossiers  ouvre l'écran de rangement
compagnon modele    télécharge le modèle de voix (660 Mo)
compagnon essai a.wav b.wav   montre ce que le PC comprend dans des enregistrements
compagnon code      choisit le code demandé avant un grand rangement"""


def main() -> None:
    commande = sys.argv[1] if len(sys.argv) > 1 else ""
    if commande in ("voix", "dossiers"):
        logging.basicConfig(
            filename=config.dossier_donnees() / f"{commande}.log",
            level=logging.INFO,
            format="%(asctime)s %(message)s",
            encoding="utf-8",
        )
        try:
            if commande == "voix":
                from .voix.serveur import lancer
            else:
                from .dossiers.page import lancer
            lancer()
        except KeyboardInterrupt:
            pass
        except Exception:
            logging.exception("arrêt")
            raise
    elif commande == "modele":
        from .voix.modele import telecharger

        print("Modèle prêt :", telecharger())
    elif commande == "essai":
        from pathlib import Path

        from .voix.modele import dossier_modele
        from .voix.moteurs import Parakeet, corriger

        moteur = Parakeet(dossier_modele())
        for nom in sys.argv[2:]:
            texte = moteur.transcrire(Path(nom).read_bytes(), "fr")
            print(f"{nom} : {corriger(texte, config.lire()['corrections'])}")
    elif commande == "code":
        from .dossiers.accord import definir

        premier = getpass.getpass("Nouveau code : ")
        if premier != getpass.getpass("Encore une fois : "):
            raise SystemExit("Les deux codes sont différents.")
        try:
            definir(premier)
        except ValueError as e:
            raise SystemExit(str(e)) from None
        print("Code enregistré. Relancez l'écran de rangement.")
    else:
        print(AIDE)
        raise SystemExit(0 if commande in ("", "aide", "--help", "-h") else 2)


if __name__ == "__main__":
    main()
