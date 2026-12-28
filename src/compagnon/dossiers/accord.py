"""Le code du proche, demandé avant un grand rangement."""
import hashlib
import hmac
import secrets
import time

from .. import config

ESSAIS = 5
PAUSE = 300


def _calcul(code: str, sel: str) -> str:
    return hashlib.scrypt(code.encode(), salt=bytes.fromhex(sel), n=2**14, r=8, p=1).hex()


def definir(code: str) -> None:
    if len(code) < 4:
        raise ValueError("Le code doit avoir au moins 4 caractères.")
    sel = secrets.token_hex(16)
    config.ecrire({**config.lire(), "code": {"sel": sel, "somme": _calcul(code, sel)}})


class Gardien:
    def __init__(self, garde: dict | None, horloge=time.monotonic):
        self.garde, self.horloge = garde, horloge
        self.rates, self.bloque_jusqua = 0, 0.0

    @property
    def defini(self) -> bool:
        return self.garde is not None

    def accepte(self, code: str) -> bool:
        if not self.garde or self.horloge() < self.bloque_jusqua:
            return False
        if hmac.compare_digest(_calcul(code, self.garde["sel"]), self.garde["somme"]):
            self.rates = 0
            return True
        self.rates += 1
        if self.rates >= ESSAIS:
            self.rates, self.bloque_jusqua = 0, self.horloge() + PAUSE
        return False
