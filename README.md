# ParagliderSim – archivio delle prove di volo

Archivio versionato dei report delle prove di volo simulate di ParagliderSim.

**Pagina:** https://alessandroame.github.io/ParagliderSim-report/ (GitHub Pages, ramo `main`, cartella radice).

- `catalogo.json`: il catalogo standard delle manovre (id fissi, descrizione dell'esecuzione, variabile, misure, riferimenti).
- `archivio/<manovra>/<data>_<commit>/`: una cartella per ogni esecuzione di una manovra con una versione del motore.
  `manifest.json` resta per sempre; `passate/` (dati a 25 Hz e mesh compresse) solo per le ultime 3 versioni, le tappe e la prima prova Hybrid.
  In più c'è un limite di dimensione per tutto l'archivio (`MAX_DATA_MB` nello strumento, 400 MB; per un solo comando `FLIGHTTEST_ARCHIVIO_MAX_MB=<MB>`): sopra il limite le esecuzioni più vecchie vengono eliminate per intero, misure comprese, a partire dalla più vecchia. Non si eliminano mai le tappe e la versione più recente di ogni manovra. «Ultime 3 versioni» vuol dire versioni del motore: tutti i lotti di una stessa versione restano insieme.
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
