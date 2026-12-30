---
name: image-to-3d
description: Ricostruire una scultura da una foto o da tre o quattro viste coerenti, solo geometria, fino alla verifica per stampa FDM.
---

# Da foto a scultura

Leggi `AGENTS.md`, `docs/KNOWLEDGE.md`, il profilo e [la procedura comune](../u1-pipeline/SKILL.md). Chiedi l'altezza finale in mm e quali dettagli sono essenziali. Un'immagine non determina le quote né il retro. Per accoppiamenti meccanici usa il CAD.

1. Preferisci luce diffusa, soggetto intero, sfondo semplice, ottica e distanza costanti. Per l'attuale percorso locale a pose fisse usa una foto oppure **fronte, destra, retro, eventuale sinistra** a intervalli di 90°. Conserva tutti gli originali, comprese le viste oblique. Mai collage o cambi di posa del soggetto. Una maschera PNG con trasparenza reale conserva il controllo sui contorni.
2. Verifica `u1 doctor` e `u1 route photo --views N` (aggiungi `--need-slice` se l'utente vuole anche stime di tempo/grammi dallo slicer). Se `missing_actions` non è vuoto, esegui prima `u1 setup-pack ai3d-local --dry-run` (con `--multiview` per 3–4 viste), informa l'utente su hardware, prerequisiti (driver NVIDIA ≥ 580 o toolchain C++/CUDA) e download (~11,1 GB per TRELLIS.2), e **attendi conferma esplicita** prima di lanciare `u1 setup-pack ai3d-local` (vedi [requisiti](../../docs/REQUIREMENTS.md)). Verifica `ai3d_local_multiview`. Se manca, conserva tutte le viste e informa l'utente.
3. Simula prima con `--dry-run`. Per un concept segui [creating-organic](../creating-organic/SKILL.md). Per ali, dita, corde o inserti usa `--keep-parts`, poi [editing-mesh](../editing-mesh/SKILL.md). Altrimenti resta il corpo maggiore per volume e il rapporto conta le rimozioni. Rivedi sempre ciò che è stato escluso.

```bash
python scripts/u1 photo front.jpg right.jpg back.jpg -d models/busto --height-mm 140 --keep-parts --dry-run
python scripts/u1 photo front.jpg right.jpg back.jpg -d models/busto --height-mm 140 --keep-parts
```

Il motore locale scontorna con BiRefNet se manca l'alpha (usa `--dump-bg` per salvare e verificare `ai3d/cutout.png`, specie su soggetti scuri o lucidi). L'[adattatore locale](../../src/u1tools/trellis.py) assegna le viste aggiuntive in passi di 90°. Non assegnare 90° a uno scatto di tre quarti. Per pose irregolari verifica il supporto effettivo delle camere per vista e la riproiezione. [Pixal3D multivista ufficiale](https://github.com/TencentARC/Pixal3D/blob/master/inference_mv.py) è un percorso distinto, ancora da integrare qui.

Verifica la documentazione ufficiale prima di fissare motore e parametri. Usa 1024 e seed 42 come riferimento, 512 per prove, 1536 solo dopo verifica della memoria. Per un ritratto da singola vista frontale prova `--engine pixal3d` con `--fov` calibrato. Valuta `--solidify` per gusci DC cavi involontari e `--target-faces 1200000` per decimazione QEM via `post-replay`. Per rifinire una mesh multivista prova `--engine direct3d` con `--coarse-mesh` e immagine allineata. Confronta `--d3d-cfg` moderato (es. 3,5–4,0) e il risultato senza rifinitura. Per la build C++ collaudata usa `--d3d-max-tokens 56000`. Filtra eventuali righe FDM su una copia. Cambia una variabile per prova e usa cartelle distinte. Il seed aiuta a confrontare, non garantisce identità fra GPU.

**Alternative cloud opt-in (su richiesta e consenso):**
- **Hyper3D Rodin MCP (consigliato per volti, personaggi e sculture 360° o su PC senza GPU 16–24 GB):** segui [rodin-mcp](../rodin-mcp/SKILL.md) (`python scripts/u1 route photo --engine rodin-mcp`). Verifica prima se l'MCP è configurato e autenticato; se manca guida il setup; presenta sempre il piano dettagliato prima di consumare crediti.
- **fal.ai / Meshy (`--engine fal-meshy`):** spiega invio dei ritagli e costi, attendi consenso per quel lavoro, quindi usa `u1 setup-pack ai3d-cloud`, `FAL_KEY` privata e `--engine fal-meshy --allow-paid-cloud`. Lo scontorno ISNet è locale. Nessun fallback automatico. Se la richiesta si interrompe controlla prima lo storico del fornitore. Non ripetere una spesa alla cieca.

Il comando salva gli ingressi locali e `ai3d/job.json`, conserva `ai3d/raw.glb`, ripara, taglia 0,6 mm alla scala finale (`--cut-mm`), chiude la base a Z=0, scala, esegue `preview` e `dfam`. Se serve correggere il taglio riparti dal GLB con `mesh repair`. Non rigenerare a pagamento. Se fallisce la riparazione mostra il difetto, valuta un remesh esplicito o una nuova ricostruzione.

Con `--keep-parts` e più corpi, `bodies/toolmap.json` conserva le posizioni e assegna inizialmente T0 (Toolhead 1 sulla U1). DfAM verifica anche le parti minute. Se riassegni i materiali ripeti anteprima e verifica sulla mappa aggiornata. Controlla se i dettagli sospesi richiedono incastri o una stampa separata.

Confronta le sette PNG con il riferimento, anche retro, spazi negativi e base. Leggi `dfam.json`, correggi gli errori, esamina gli avvisi e ottieni l'approvazione umana prima di `u1 handoff`. Nessuna stampa automatica.

## Confronto di una replica prima della generazione

Per verificare le viste elaborate, crea una mappa JSON. Ogni voce di `views` abbina uno scatto a un'immagine di confronto. Indica i percorsi rispetto alla mappa. Usa JPEG o PNG già orientati. Esempio minimo con centratura e punto facoltativi per due immagini da 1000 × 1000 px.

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

Esegui `python scripts/u1 compare-views viste.json -o artifacts/confronto.html` con il solo ambiente di base. L'HTML contiene i file sorgente completi, inclusi eventuali metadati. Mantienilo privato. Verifica prima posa e dettagli nascosti. Per una verifica successiva scegli **Apri STL** nel browser con WebGL 2 e carica un corpo binario con Z verticale. Le regolazioni restano nella sessione. Gli scarti in pixel sono disponibili solo fra immagini annotate. Una sovrapposizione non convalida la scala fisica, la forma delle parti nascoste o la stampabilità.

**Grigio e STL** confronta il modello con `reference` e parte in proiezione ortografica. Usa `reference_yaw` per indicare un angolo iniziale diverso da `yaw`. **Foto e STL** usa `photo` e mantiene una camera separata. Il doppio clic ingrandisce un dettaglio su entrambi i lati senza cambiare l'allineamento. Le impostazioni del visualizzatore non cambiano la generazione.
