# Compagnon

Aide une personne qui parle doucement à se servir de son PC Windows. Deux parties fonctionnent :

- **La voix** remplace le moteur de reconnaissance d'[Opensky](https://github.com/saadkamal/opensky) par un meilleur en français (Parakeet, de NVIDIA). La voix reste sur le PC.
- **Mes dossiers** range les fichiers en vrac de Téléchargements et du Bureau, avec un bouton « Remettre comme avant ».

## Installer

1. Installer [Opensky](https://github.com/saadkamal/opensky/releases/latest), langue réglée sur français.
2. Copier ce dossier sur le PC, à un endroit qui ne bougera plus.
3. Dans PowerShell, depuis ce dossier :

```powershell
powershell -ExecutionPolicy Bypass -File windows\installer.ps1
.venv\Scripts\compagnon code      # le code demandé avant un grand rangement
```

4. Quitter Opensky depuis la zone de notification, puis le rouvrir.

`windows\desinstaller.ps1` rend à Opensky sa propre voix. Le modèle demande 660 Mo.

## Tester sa voix

Enregistrer des phrases en WAV mono 16 bits, puis :

```powershell
.venv\Scripts\compagnon essai phrase1.wav phrase2.wav
```

Les mots mal compris s'ajoutent dans `%LOCALAPPDATA%\Compagnon\reglages.json`, sous `corrections`. Seuls des mots entiers sont remplacés.

## Garde-fous du rangement

- Le programme n'a **aucune fonction de suppression** : un test échoue si on en ajoute une.
- Il ne déplace que les fichiers en vrac de Téléchargements et du Bureau. Ce que la personne a rangé elle-même ne bouge pas.
- Les copies identiques au bit près et les vieux programmes d'installation vont dans « À vérifier ».
- Chaque geste est écrit avant d'être fait. « Remettre comme avant » marche aussi après une coupure.
- Un fichier modifié depuis la proposition n'est pas touché. Rien n'est jamais écrasé.
- Au-delà de 50 fichiers, il faut le code du proche.
- Sont ignorés : liens, fichiers cachés, fichiers OneDrive absents du disque, dossiers de programmes.

**Ce n'est pas une sauvegarde.** Si le disque casse, tout est perdu.

## Ce qui a été mesuré

| Phrases en français | Moteur d'Opensky sous Windows | Compagnon |
| --- | --- | --- |
| 40 phrases lues par de vraies personnes, mots faux | 35 % | 4 % |

Les ordres courts sont moins sûrs. Avec trois voix de synthèse : « Arrête » 6 fois sur 6, « Stop » 4 sur 6, « Allow » et « Ouvre Duolingo » 0 sur 6. Donc dire **« Arrête »**, et cliquer pour autoriser. Rien n'a encore été mesuré avec une voix touchée par la maladie.

## ElevenLabs, en option

Mettre `"moteur": "elevenlabs"` dans les réglages et la clé dans la variable `ELEVENLABS_API_KEY`. La voix est alors envoyée à ElevenLabs, payant. Si le service ne répond pas, le PC prend le relais. Pas encore essayé avec une vraie clé.

## Développer

```sh
uv sync && uv run pytest
```

La suite est dans [docs/suite.md](docs/suite.md). Modèle Parakeet : NVIDIA, CC BY 4.0. `tests/calculatrice.wav` : voix de synthèse Piper « siwis », corpus SIWIS, CC BY 4.0.
