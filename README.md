# ParagliderSim – archivio delle prove di volo

Archivio versionato dei report delle prove di volo simulate di ParagliderSim.

**Pagina:** https://alessandroame.github.io/ParagliderSim-report/ (GitHub Pages, ramo `main`, cartella radice).

- `catalogo.json`: il catalogo standard delle manovre (id fissi, descrizione dell'esecuzione, variabile, misure, riferimenti).
- `archivio/<manovra>/<data>_<commit>/`: una cartella per ogni esecuzione di una manovra con una versione del motore.
  `manifest.json` resta per sempre; `passate/` (dati a 25 Hz e mesh compresse) solo per le ultime 3 versioni, le tappe e la prima prova Hybrid.
- `archivio/indice.json`: indice letto dalla pagina, rigenerato da `build`.
- `import/`: le descrizioni delle prove importate (cartella sorgente, versione del motore, come leggere i nomi dei file).
- `index.html`: la pagina unica.
- `tools/flighttest_portal.py`: lo strumento.

## Comandi

```
python tools/flighttest_portal.py import import/<file>.json   # aggiunge le prove all'archivio
python tools/flighttest_portal.py tappa <manovra> <versione> "<nome>"   # versione da conservare per sempre
python tools/flighttest_portal.py build                        # conservazione e indice
python tools/flighttest_portal.py serve                        # pagina su http://127.0.0.1:8780/
```

Il piano completo è in [PIANO.md](PIANO.md).
