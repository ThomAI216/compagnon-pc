"""Les moteurs de reconnaissance. Chacun reçoit un WAV et rend du texte."""
import io
import json
import re
import threading
import urllib.request
import uuid
import wave

import numpy as np

from . import alphabet


def lire_wav(octets: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(octets)) as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise ValueError("WAV mono 16 bits attendu")
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
        return pcm.astype(np.float32) / 32768, w.getframerate()


def corriger(texte: str, corrections: dict[str, str]) -> str:
    """Remplace des mots entiers connus. Rien d'approximatif : on ne devine jamais un nom."""
    for faux in sorted(corrections, key=len, reverse=True):
        motif = r"(?<!\w)" + re.escape(faux).replace("'", "['’]") + r"(?!\w)"
        texte = re.sub(motif, lambda _: corrections[faux], texte, flags=re.IGNORECASE)
    return texte


class Parakeet:
    nom = "parakeet"

    def __init__(self, dossier):
        import onnx_asr

        self.modele = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v3", dossier, quantization="int8")
        alphabet.imposer(self.modele.asr)
        self.verrou = threading.Lock()
        self.modele.recognize(np.zeros(16000, np.float32), sample_rate=16000)  # chauffe

    def transcrire(self, wav: bytes, langue: str) -> str:
        son, frequence = lire_wav(wav)
        if len(son) < frequence // 10:
            return ""
        with self.verrou:
            return self.modele.recognize(son, sample_rate=frequence).strip()


class ElevenLabs:
    """Envoie la voix à ElevenLabs. Choisi seulement par un réglage explicite."""

    nom = "elevenlabs"
    adresse = "https://api.elevenlabs.io/v1/speech-to-text"

    def __init__(self, cle: str, noms: list[str], secours, adresse: str | None = None):
        self.cle, self.noms, self.secours = cle, noms[:100], secours
        self.adresse = adresse or self.adresse

    def transcrire(self, wav: bytes, langue: str) -> str:
        champs = [("model_id", "scribe_v3"), ("tag_audio_events", "false")]
        if langue and langue != "auto":
            champs.append(("language_code", langue))
        champs += [("keyterms", nom) for nom in self.noms]
        limite = uuid.uuid4().hex
        corps = b"".join(
            f'--{limite}\r\nContent-Disposition: form-data; name="{c}"\r\n\r\n{v}\r\n'.encode()
            for c, v in champs
        )
        corps += (
            f'--{limite}\r\nContent-Disposition: form-data; name="file"; filename="voix.wav"\r\n'
            "Content-Type: audio/wav\r\n\r\n"
        ).encode() + wav + f"\r\n--{limite}--\r\n".encode()
        requete = urllib.request.Request(
            self.adresse,
            data=corps,
            headers={
                "xi-api-key": self.cle,
                "Content-Type": f"multipart/form-data; boundary={limite}",
            },
        )
        try:
            with urllib.request.urlopen(requete, timeout=12) as reponse:
                return json.load(reponse)["text"].strip()
        except (OSError, KeyError, ValueError):
            # Hors ligne ou crédit épuisé : le PC prend le relais, la voix reste ici.
            return self.secours.transcrire(wav, langue)
