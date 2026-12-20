# Enquête à Sète : inventaires des Archives municipales

Objectif : réunir les inventaires des Archives municipales de Sète en un seul coffre Obsidian structuré et indexé.

## Sources (dossier Dropbox `0_archives-municipales`)
- Répertoire des archives communales antérieures à 1790 (séries AA à II)
- Répertoire des archives communales, séries modernes 1789-1982 (séries A à K)
- Série J, entrées extraordinaires, archives privées (1J à 34J)
- Série Fi, documents figurés
- Inventaire des cartes postales (1 Fi)

## Étapes
1. Extraire et normaliser chaque inventaire en fiches (`scripts/extract.py` → `donnees/fiches.csv`, `donnees/fiches.json`)
2. Fusionner et contrôler (doublons, lacunes de cotes, dates incohérentes)
3. Indexer : personnes, lieux, matières, chronologie, institutions et collectifs, annotations personnelles
4. Produire le coffre Obsidian (une note par cote, notes de séries, index)

## Reproduire l'extraction
```
for f in *.pdf; do pdftotext -layout "$f" "txt/${f%.pdf}.txt"; done
pdftotext -bbox-layout "Inventaire Cartes Postales.pdf" txt/cp_bbox.html
python3 scripts/extract.py txt donnees
python3 scripts/notes.py donnees/fiches.json coffre/Fiches
```
