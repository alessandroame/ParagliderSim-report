# ParagliderSim – archivio delle prove di volo

Archivio versionato dei report delle prove di volo simulate di ParagliderSim, consultabile da ovunque.

- `archivio/<manovra>/<data>_<commit>/`: una cartella per ogni esecuzione di una manovra con una versione del motore.
  Contiene `manifest.json` (sempre) e, solo per le versioni recenti e le tappe, i dati ridotti delle passate.
- `web/`: la pagina unica di consultazione.
- `tools/flighttest_portal.py`: lo strumento che pubblica (riduce i dati, aggiorna l'archivio, ricostruisce la pagina).

Il piano completo è in [PIANO.md](PIANO.md).
