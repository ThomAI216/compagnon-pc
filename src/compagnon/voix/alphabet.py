"""Empêche Parakeet d'écrire dans un autre alphabet : « Stop » sortait parfois « Стоп »."""
import unicodedata

import numpy as np


def latin(texte: str) -> bool:
    return all(not c.isalpha() or "LATIN" in unicodedata.name(c, "") for c in texte)


def imposer(asr) -> None:
    """onnx-asr est figé en 0.13.0 : on enveloppe sa fonction de décodage."""
    interdits = np.array([i for i, t in asr._vocab.items() if not latin(t)], dtype=int)
    decoder = asr._decode

    def _decode(jetons, etat, son):
        scores, pas, suivant = decoder(jetons, etat, son)
        scores = scores.copy()
        scores[interdits] = -np.inf
        return scores, pas, suivant

    asr._decode = _decode
