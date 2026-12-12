# Piano: archivio e pagina delle prove di volo

Deciso con l'utente il 2026-12-12.

## 1. Obiettivi

- Una sola pagina con l'elenco di tutte le manovre; scelta una manovra si vedono le sue passate (la variabile cambiata fra una passata e l'altra: % freno, % di ala chiusa, ampiezza…).
- Proiezioni ortogonali della vela (vista laterale, da sotto, da dietro) **sempre visibili** mentre si scorrono i grafici.
- Nomi che dicono prima di tutto qual è il soggetto della prova (`chiusura-asimmetrica-non-trattenuta`, `pendolo-beccheggio`, `pendolo-rollio`…).
- Ogni manovra ha una descrizione di come si esegue (per esempio: pompata in risonanza per amplificare il pendolo; freni tenuti finché la vela sale, poi rilascio brusco).
- Confronto A/B esplicito e comprensibile.
- Raggruppamento per data o per versione del motore; le stesse manovre ripetute nel tempo per vedere se si migliora.
- Archivio consultabile da ovunque, telefono compreso.

## 2. Catalogo standard delle manovre

Base: voli di prova EN 926-2 §4.4 e programma SIV (già raccolti in `ParagliderSim/docs/PLAN_Validazione_Manovre_Base.md` §5 e `L0_Baseline_Matrice_Manovre.md`), riscritti come catalogo unico nel codice dei test. Identificativi fissi, mai più cambiati.

| Gruppo | Manovre | Variabile fra le passate |
|---|---|---|
| Volo base | `polare-speedbar`, `corsa-freno` | % speedbar, % freno |
| Beccheggio | `pendolo-beccheggio`, `uscita-accelerata`, `flare` | % freno tenuto, % speedbar |
| Rollio | `pendolo-rollio`, `smorzamento-rollio`, `inversioni-rollio` | ampiezza, % peso |
| Virate | `virata-freno`, `virata-peso`, `virata-coordinata`, `ritorno-mani-alte` | % freno, % peso |
| Chiusure | `chiusura-asimmetrica-non-trattenuta`, `chiusura-asimmetrica-trattenuta`, `chiusura-frontale` | % di ala chiusa |
| Stalli e vite | `stallo-completo`, `stallo-paracadutale`, `b-stall`, `vite` | durata, velocità d'ingresso |
| Discesa rapida | `orecchie`, `orecchie-speedbar`, `spirale-ripida`, `wingover` | ampiezza, numero di giri |

Ogni voce: titolo per esteso, punto EN, descrizione dell'esecuzione, variabile e valori delle passate, misure principali, riferimento atteso (video SIV o giudizio dell'utente) quando c'è.

## 3. Formato di un'esecuzione

`archivio/<manovra>/<AAAA-MM-GG>_<commit>/manifest.json`:

- manovra (id, titolo, descrizione), variabile (nome, unità, valori);
- versione del motore: commit, data, branch e worktree, modifiche non registrate sì/no, nome di tappa facoltativo;
- configurazione: ala, massa, motore (Hybrid/MultiStrip), passo di integrazione;
- per ogni passata: valore della variabile, misure, file dei dati ridotti (se presenti).

Le prove MultiStrip restano archiviate ma marcate: non sono confrontabili con Hybrid.

## 4. Peso dei dati e cosa si conserva

Dati grezzi (CSV 125 Hz, mesh complete: circa 33 MB per una manovra di 9 passate) restano solo in locale in `out/flighttest`.

Dati pubblicati: CSV a 25 Hz compresso (~40 KB per passata), mesh a meno fotogrammi, coordinate a precisione ridotta, compressa (~300–500 KB per passata). Circa 3–5 MB per manovra.

Conservazione:
- `manifest.json` di **ogni** versione, per sempre (pochi KB): il grafico dell'andamento ha tutti i punti;
- dati pesanti solo per le ultime 2–3 versioni di ogni manovra, per le tappe con nome e per la prima prova Hybrid;
- quando una versione esce dalla finestra si tolgono i suoi file pesanti (restano nella storia git).

## 5. Consultazione

Repository git separato e privato (questo). La pagina si pubblica come pagina privata su claude.ai a ogni aggiornamento, con un link sempre uguale.

## 6. Fasi

1. **Catalogo e manifest** (in ParagliderSim, test C#): classe catalogo, scrittura di `manifest.json` accanto a CSV e mesh. Parte dopo che la sessione "Dinamica del surge della vela" è unita a main, perché tocca `FlightTestHarness.cs` e il visualizzatore.
2. **Pagina unica** (`web/`): elenco manovre, passate, proiezioni fisse in alto, grafici sotto; raggruppamento per data o per versione.
3. **Confronto A/B**: A blu linea piena, B arancio tratteggio, etichette complete; modalità "stessa versione, passate diverse" e "stessa passata, versioni diverse"; proiezioni affiancate; tabella misure A, B, differenza, ✓/✗ rispetto al riferimento.
4. **Andamento nel tempo**: per ogni manovra, misure su tutte le versioni con la fascia del riferimento.
5. **Recupero delle prove vecchie** (`surge_v1`, `h_*`, `main_*`…), con traduzione dei nomi; i file `_prima` diventano la versione precedente.
6. **Regole per gli assistenti**: sezione in `ParagliderSim/CLAUDE.md`; ogni prova passa dal catalogo e finisce con `flighttest_portal.py publish`.

## 7. Strumento

`tools/flighttest_portal.py` (Python, solo libreria standard):
- `publish <cartella out/flighttest/...>`: riduce i dati, scrive in `archivio/`, applica la conservazione, ricostruisce la pagina, fa il commit;
- `serve`: pagina in locale su 127.0.0.1;
- `import`: recupero delle prove vecchie;
- `tappa <manovra> <commit> <nome>`: dà un nome a una versione.
