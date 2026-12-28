# La suite

1. **Sauvegarde** (100 à 200 Go) : Kopia vers Backblaze B2 avec verrouillage des objets. À faire avant de ranger de vrais dossiers.
2. **Android** (« A15 », modèle à confirmer) : une application avec accès aux fichiers, qui lit le même `src/compagnon/dossiers/regles.json` et reprend les mêmes garde-fous. Les tests de `tests/test_dossiers.py` décrivent le comportement attendu.
3. **Photos** : recherche en français, photos floues et ressemblantes proposées, jamais écartées toutes seules.
4. **Carte de l'appareil photo** : copier, comparer, attendre la sauvegarde, et seulement alors proposer de la vider dans l'appareil.
5. **Opensky adapté** : pause plus longue, « Oui » pour autoriser, réponses parlées.
