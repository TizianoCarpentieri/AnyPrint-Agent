---
name: image-to-3d
description: Confrontare localmente foto, riferimenti e STL o ricostruire una scultura da una foto o da tre o quattro viste coerenti, solo geometria, fino alla verifica per stampa FDM.
---

# Da foto a scultura

Leggi `AGENTS.md`, `docs/KNOWLEDGE.md`, il profilo e [la procedura comune](../u1-pipeline/SKILL.md). Solo per generare, chiedi l'altezza finale in mm e quali dettagli sono essenziali. Un'immagine non determina le quote né il retro. Per accoppiamenti meccanici usa il CAD.

## Confronto di una replica

Per la sola ispezione usa il core dopo `u1 doctor`. Concorda se il bersaglio è la foto o la vista elaborata. Controlla prima lo scarto fra loro, poi confronta lo STL direttamente con il bersaglio scelto. Conserva gli originali anche quando il riferimento cambia.

```bash
python scripts/u1 compare-views viste.json -o artifacts/confronto.html
# Con foto smartphone EXIF ruotate (senza frame/marks manuali), limite lato massimo o interfaccia inglese:
python scripts/u1 compare-views viste.json -o artifacts/confronto.html --auto-orient --max-dim 2048 --lang en
```

Per verificare le viste elaborate, crea una mappa JSON. Ogni voce di `views` abbina uno scatto a un'immagine di confronto. Tieni mappa e immagini in una cartella privata ignorata da Git (es. `models/<nome>/`, adattando il percorso di `viste.json` nel comando), con percorsi relativi interni e senza `..`. Usa JPEG o PNG già orientati. Esempio minimo con centratura e punto facoltativi per due immagini da 1000 × 1000 px.

```json
{
  "title": "Busto",
  "views": [{
    "label": "Fronte",
    "photo": {"file": "originale.jpg", "frame": [500, 60, 930]},
    "reference": {"file": "grigio.png", "frame": [505, 55, 945]},
    "marks": [["Centro del fiore", 433, 380, 440, 377]],
    "yaw": 0
  }]
}
```

In `frame` indica in pixel la X dell'asse di centratura, la Y più alta e la Y più bassa del soggetto. Il valore predefinito usa l'intera immagine. In `marks` specifica il nome e le coordinate X/Y nella foto, poi X/Y nel riferimento, dall'angolo superiore sinistro. `yaw` imposta solo la rotazione orizzontale iniziale della vista STL in gradi, da −180 a 180.

Il rapporto HTML privato rimuove metadati EXIF, GPS, XMP, ICC, commenti e byte in coda **senza ricomprimere i JPEG** (mantenendo i pixel esatti ed evitando il gonfiamento 5× del PNG; usa PNG puliti per immagini con canale alpha o sorgenti PNG). Con `--max-dim N` (es. `2048`) ridimensiona immagini molto pesanti riscalando automaticamente `frame` e `marks`. Con `--auto-orient` applica la rotazione EXIF quando non sono presenti `frame` o `marks` manuali (mantenendo il blocco di sicurezza se hai già segnato coordinate in pixel). `--lang en|it` sceglie la lingua dell'interfaccia. Solo su richiesta esplicita, `--embed-originals` include i file esatti con nomi e metadati, anche GPS se presenti. Mantieni entrambe le versioni private, fuori da Git e dalle cartelle di `publish-pack`. Verifica prima posa e dettagli nascosti. Per una verifica successiva scegli **Apri STL** nel browser con WebGL 2 e carica un corpo binario con Z verticale (organico o meccanico piatto/largo: la camera WebGL2 si adatta automaticamente all'inviluppo mantenendo `w > 0` su tutto l'intervallo FOV 0°–65°). Le regolazioni restano nella sessione. Gli scarti in pixel sono disponibili solo fra immagini annotate. Una sovrapposizione non convalida la scala fisica, la forma delle parti nascoste o la stampabilità.

**Riferimento e STL** confronta il modello con `reference` e parte in proiezione ortografica. Usa `reference_yaw` per indicare un angolo iniziale diverso da `yaw`. **Foto e STL** usa `photo` e mantiene una camera separata. Il doppio clic ingrandisce un dettaglio su entrambi i lati senza cambiare l'allineamento. Le impostazioni del visualizzatore non cambiano la generazione.

## Generazione

1. Preferisci luce diffusa, soggetto intero, sfondo semplice, ottica e distanza costanti. Per l'attuale percorso locale a pose fisse usa una foto oppure **fronte, destra, retro, eventuale sinistra** a intervalli di 90°. Conserva tutti gli originali, comprese le viste oblique. Mai collage o cambi di posa del soggetto. Una maschera PNG con trasparenza reale conserva il controllo sui contorni.
2. Per generare usa `u1 route photo --views N --engine MOTORE`, aggiungendo `--need-slice` per le stime. Leggi `required_tier` e le azioni bloccanti. Esegui i relativi `dry_run_command` disponibili, spiega hardware e download, attendi conferma prima di installare. Per TRELLIS.2 (~11,1 GB, NVIDIA) controlla `ai3d_local_multiview` con 3–4 viste. Pixal3D singolo usa `ai3d_local_pixal3d`, il multivista nativo usa `ai3d_local_pixal3d_mv` con runtime separato. Non avviare il setup TRELLIS.2 per un confronto, per Rodin o per risolvere la mancanza di quel runtime o dei pesi specifici di Pixal3D e Direct3D. Consulta i [requisiti](../../docs/REQUIREMENTS.md).
3. Simula prima con `--dry-run`. Per un concept segui [creating-organic](../creating-organic/SKILL.md). Per ali, dita, corde o inserti usa `--keep-parts`, poi [editing-mesh](../editing-mesh/SKILL.md). Altrimenti resta il corpo maggiore per volume e il rapporto conta le rimozioni. Rivedi sempre ciò che è stato escluso.

```bash
python scripts/u1 photo front.jpg right.jpg back.jpg -d models/busto --height-mm 140 --keep-parts --dry-run
python scripts/u1 photo front.jpg right.jpg back.jpg -d models/busto --height-mm 140 --keep-parts
```

Il motore locale scontorna con BiRefNet se manca l'alpha (usa `--dump-bg` per salvare e verificare `ai3d/cutout.png`, specie su soggetti scuri o lucidi). Per TRELLIS.2, [l’adattatore](../../src/u1tools/trellis.py) assegna alle viste successive 90°, 180° e 270°. Un tre quarti non è un profilo. Con pose diverse verifica `u1 route photo --views 3 --engine pixal3d-mv` (adatta il numero di viste), usa `--cameras` o `--azimuths` documentati e controlla la riproiezione sugli originali. Segnala le incertezze. Verifica sempre la documentazione ufficiale di modelli/checkpoint correnti prima di fissare engine o parametri. Usa 1024 e seed 42 come riferimento, 512 per prove TRELLIS.2, 1536 solo dopo verifica della memoria. Per ritratti o sculture figurative da singola vista frontale, preferisci `--engine pixal3d` (con `--fov` calibrato, es. `--fov 30` su scatti teleobiettivo) e valuta `--solidify` solo per gusci cavi involontari e opzionale `--target-faces 1200000` (decimazione QEM pulita via `post-replay`). Per raffinare dettagli su una mesh multi-vista è disponibile `--engine direct3d` (`--coarse-mesh`, `--d3d-cfg` moderato verificato sulla doc ufficiale — es. `2.8–3.5` anziché `5.0`, che increspa le superfici lisce/pelle — con più `--d3d-steps`, input de-righato da eventuali layer FDM e tetto sicuro `--d3d-max-tokens 56000`). Cambia una variabile per prova e usa cartelle distinte. Il seed aiuta a confrontare, non garantisce identità fra GPU.

**Alternative cloud opt-in (su richiesta e consenso):**
- **Hyper3D Rodin MCP (consigliato per volti, personaggi e sculture 360° o su PC senza GPU 16–24 GB):** segui [rodin-mcp](../rodin-mcp/SKILL.md) (`python scripts/u1 route photo --engine rodin-mcp`). Verifica prima se l'MCP è configurato e autenticato; se manca guida il setup; presenta sempre il piano dettagliato prima di consumare crediti.
- **fal.ai / Meshy (`--engine fal-meshy`):** spiega invio dei ritagli e costi, attendi consenso per quel lavoro, quindi usa `u1 setup-pack ai3d-cloud`, `FAL_KEY` privata e `--engine fal-meshy --allow-paid-cloud`. Lo scontorno ISNet è locale. Nessun fallback automatico. Se la richiesta si interrompe controlla prima lo storico del fornitore. Non ripetere una spesa alla cieca.

Il comando salva gli ingressi locali e `ai3d/job.json`, conserva `ai3d/raw.glb`, ripara, taglia 0,6 mm alla scala finale (`--cut-mm`), chiude la base a Z=0, scala, esegue `preview` e `dfam`. Se serve correggere il taglio riparti dal GLB con `mesh repair`. Non rigenerare a pagamento. Se fallisce la riparazione mostra il difetto, valuta un remesh esplicito o una nuova ricostruzione.

Con `--keep-parts` e più corpi, `bodies/toolmap.json` conserva le posizioni e assegna inizialmente T0 (Toolhead 1 sulla U1). DfAM verifica anche le parti minute. Se riassegni i materiali ripeti anteprima e verifica sulla mappa aggiornata. Controlla se i dettagli sospesi richiedono incastri o una stampa separata.

Confronta le sette PNG con il riferimento, anche retro, spazi negativi e base. Leggi `dfam.json`, correggi gli errori, esamina gli avvisi e ottieni l'approvazione umana prima di `u1 handoff`. Nessuna stampa automatica.
