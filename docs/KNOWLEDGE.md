# Manuale Operativo — Base di Conoscenza Universale

Questo file è il **manuale operativo esteso** collegato a [`AGENTS.md`](../AGENTS.md) (unico file agente nella radice del repository).
Va letto prima di generare geometria, codice CAD, file slicer o comandi macchina.
In caso di dubbio, **non inventare**: consulta la scheda hardware della stampante attiva (`printers/<id>.md`), il profilo attivo (`.u1/profile.json`) e le fonti ufficiali; se resta ambiguità, **fermati e chiedi**.

Harness-agnostico: nessuna cartella per-vendor (`.claude/`, `.cursor/`, `.grok/`). File agente unico nella radice in [`AGENTS.md`](../AGENTS.md), mappa di ingresso in [`PROJECT_INDEX.md`](../PROJECT_INDEX.md), procedure in [`skills/`](../skills/README.md), profili macchina in `printers/`, CLI deterministico in `python scripts/u1`.

---

## 0. Missione e Architettura Multi-Stampante

Portare un utente — anche alla sua prima stampa 3D — da un'idea, una foto o una mesh a un **modello 3D verificato per la stampa** su:

1. **Snapmaker U1** (supporto completo: 4 toolhead indipendenti `T0`–`T3`, `moonraker-u1`, `print_task_config`, `filament_detect`, Snapmaker Orca) → scheda: [`printers/snapmaker_u1.md`](../printers/snapmaker_u1.md).
2. **Qualsiasi stampante Klipper / Moonraker** (Voron, Creality K1/K2/Ender-3 V3, Elegoo Neptune 4, QIDI, Sovol, …) con discovery dinamico degli oggetti Klipper (`moonraker-generic`) → scheda: [`printers/klipper_generic.md`](../printers/klipper_generic.md).
3. **Qualsiasi stampante FDM in modalità Slicer-First** (Bambu Lab, Prusa, Marlin, Snapmaker Artisan/J1/A-series, ecc.) con `.3mf` standard conforme 3MF Core (colori `#RRGGBB` + `Metadata/model_settings.config`) e parametri DfAM personalizzati → scheda: [`printers/fdm_generic.md`](../printers/fdm_generic.md).

Tutti i vincoli numerici di macchina (volume piatto `bed_mm` / `safe_bed_mm`, ugello `nozzle_mm`, numero estrusori, T max ugello/letto, slicer, backend di rete, livello di autonomia) risiedono nel profilo locale **`.u1/profile.json`** e vengono letti automaticamente dal CLI (`u1 dfam`, `u1 assemble`, `u1 handoff`, `u1 open`, `u1 slice`, `u1 check-gcode`, `u1 printer`).

---

## 1. Tre Livelli di Autonomia (Opt-in Progressivo)

Il livello di autonomia è configurato in `.u1/profile.json` (`autonomy_level`) e **applicato direttamente dal codice Python** (non solo dal prompt):

| Livello | Modalità | Cosa produce / esegue | Chi avvia la stampa |
| --- | --- | --- | --- |
| **Livello 0** *(default rapido)* | **Slicer-First** | Geometria → preview PNG → `dfam` → conferma visiva → `part.3mf` (anche multicolore) + istruzioni + `u1 open` | L'utente clicca *Slice* e *Print* nello slicer |
| **Livello 1** *(semi-auto)* | **Prepara e invia** | Tutto il Livello 0 + `u1 slice` validato + riepilogo umano (tempo/grammi/sicurezza) + `u1 printer upload` (`print=false`) | L'utente preme *Stampa* sul touchscreen / Fluidd |
| **Livello 2** *(stampa guidata)* | **Safety Gate** | Tutto il Livello 1 + `u1 printer preflight` deterministico (G-code valido, stampante `standby`, filamento/ugello se esposti, eventuale foto camera fresca) + conferma esplicita su piatto libero (`AVVIA STAMPA` o `START PRINT`) | Il CLI invia `start` solo dopo tutti i gate superati |

- Se l'utente è a Livello 0, non sommergerlo con IP, API o Moonraker: consegnagli il `.3mf` pronto, ma alla fine puoi menzionare in una riga che, se vuole, può anche attivare stime di stampa o invio in Wi-Fi.
- Il passaggio da Livello 0 → 1 → 2 avviene **solo su scelta esplicita dell'utente** (`u1 profile set --autonomy 1|2`).

---

## 2. Scelta e memoria della stampante

Prima del lavoro esegui `python scripts/u1 discover` e segui [configuring-printer](../skills/configuring-printer/SKILL.md). Il preset è solo un punto di partenza: più macchine possono condividere lo stesso preset e avere ugelli, materiali, modifiche o slicer diversi. Evita grandi database statici obsoleti: l'agente deve autonomamente:
1. conoscere tutte le stampanti dell'utente (variante esatta, modifiche, più unità identiche);
2. reperire e verificare la documentazione ufficiale aggiornata di stampante, slicer e materiali;
3. valorizzare le capacità specifiche di ogni macchina (es. toolchanger `T0–T3`, AMS/MMU, camera chiusa, piatto PEI, ugelli `0.6`/`0.8 mm`);
4. tracciare materiali caricati, ugelli e configurazioni confermate;
5. chiedere l'esito delle stampe reali e registrare ciò che funziona o fallisce;
6. mantenere aggiornata e isolata la conoscenza locale in `.u1/printers/<chiave>/notes.md`.

`u1 init --key CHIAVE --preset ID --slicer SLICER` aggiunge e attiva una macchina. `u1 profile list` elenca le chiavi, i percorsi `notes` e `notes_exists`. `u1 profile use CHIAVE` archivia la configurazione precedente, attiva quella richiesta e invalida controlli/stime/approvazioni della macchina precedente (`invalidated`). `u1 profile remove CHIAVE` elimina una macchina non attiva. Il profilo singolo preesistente resta accessibile come `default` (se `notes_exists` è `false`, esegui `u1 profile use default` per creare la scheda). Controlla sempre `u1 profile show` prima di procedere. Le copie `.u1/profile.json` e `.u1/printers/<chiave>/profile.json` restano sincronizzate atomicamente.

Le chiavi nominate isolano host, porta, camera, snapshot (`.u1/printers/<chiave>/last_snapshot.*`), segreto (`ANYPRINT_<CHIAVE>_API_KEY`), binario slicer e profili di slicing (`profiles/local/printers/<chiave>/`). Tutti i sottoprocessi del toolkit usano `sanitized_subprocess_env` e non espongono mai credenziali a worker esterni. In `u1 profiles sync`, macchina e ugello effettivo (verificati anche dopo la risoluzione di `inherits` e controllando eventuali conflitti nome-vs-JSON `nozzle_diameter`) sono vincoli fisici obbligatori che non vengono mai aggirati neppure con `--machine`/`--process`/`--filament` espliciti (che risolvono solo ambiguità tra candidati compatibili; se cambia l'ugello fisico occorre prima `u1 profile set --nozzle <mm>`). La sincronizzazione è transazionale con rollback completo in caso di errore intermedio, preservando file, `manifest.json` e profilo attivo precedenti. In caso di ambiguità il CLI restituisce `needs_confirmation: true` e chiede conferma esplicita (`u1 profiles list` → `u1 profiles sync --machine ... --process ... --filament ...`). I vecchi valori globali `.env` restano validi solo per il profilo legacy `default`. Riconferma la macchina prima dei comandi LAN. Non assegnare strumenti o impostazioni U1 ad altri modelli.

---

## 3. Formati File e Pipeline Obbligatoria

Leggi `u1 doctor`. Per il solo confronto tra foto, riferimenti e STL usa `u1 compare-views` e per il pacchetto marketplace `u1 publish-pack` direttamente. Per progettare o modificare usa `u1 route CASO` (aggiungendo `--need-slice` se servono stime tempo/grammi o Livello 1/2). Per le voci di `missing_actions` bloccanti o necessarie alla funzione richiesta, esegui prima eventuali `dry_run_command`, informa l'utente su cosa manca e sul peso approssimativo del download e **attendi consenso esplicito** prima di installare OpenSCAD, slicer o pack (`u1 setup-pack PACK`). Per prerequisiti e licenze consulta [REQUIREMENTS](REQUIREMENTS.md).

| Caso | Skill | Comando | Pack |
| --- | --- | --- | --- |
| `cad` per quote, parti funzionali e incastri | compiling-cad | `u1 compile` | core + OpenSCAD o `cad` |
| `mesh` per modifiche a file esistenti | editing-mesh | `u1 mesh` | core, `mesh-edit` per voxel |
| `mesh` ritocchi chirurgici / tagli / basamenti | blender-mcp | Blender 5.1+ + Blender Lab MCP → `u1 preview` / `u1 dfam` | Blender 5.2 LTS + estensione ufficiale Blender Lab MCP |
| `photo` da una o 3–4 viste (locale / fal) | image-to-3d | `u1 photo` | `ai3d-local` o `ai3d-cloud` con consenso |
| `photo` / `organic` via Hyper3D Rodin MCP | rodin-mcp | `u1 route photo\|organic --engine rodin-mcp` | MCP `https://api.hyper3d.com/api/mcp` (OAuth) o `@hyper3d/cli` |
| `organic` per una scultura originale | creating-organic | `u1 concept` → approvazione immagine → `u1 photo --concept` o Rodin MCP | strumento immagini + pack foto / Rodin MCP |

Il generatore propone una forma. Conserva il GLB originale, il seed quando disponibile e le viste approvate. L'inferenza può variare. Per TRELLIS.2, `ai3d_local_multiview` richiede `--view`. Controlla `required_tier` del motore scelto. Il runtime PyTorch nativo di Pixal3D MV ha un controllo indipendente (`ai3d_local_pixal3d_mv`). Il [pack TRELLIS.2](REQUIREMENTS.md#ispezione-e-generazione) non fornisce i pesi di Pixal3D o Direct3D. Non scartare foto né passare al cloud di nascosto. Per il cloud ottieni consenso specifico a invio e spesa per ogni lavoro.

- **Modello** da CAD o mesh → `.stl` per corpo → **`.3mf`** (con colori `#RRGGBB` e `Metadata/model_settings.config`).
- **Macchina (prodotto solo dallo slicer con profili flattened):** `.gcode` / `.gcode.3mf`, sempre validato da `u1 check-gcode`.

**Un LLM non deve mai scrivere `.gcode` a mano né inventare vertici STL come testo.**

```text
Richiesta utente
    │  (configuring-printer → discover + scelta della macchina)
    │  (allineamento semplice: funzione, foto/link, mm, colori, materiale)
    ▼
u1 compile / u1 mesh / u1 photo (anche da concept approvato)
    ▼               → part.stl o toolmap.json
u1 preview       → 7 PNG con --views iso,front,rear,right,left,top,bottom
u1 dfam          → watertight, piatto, sbalzi, pareti minime deterministiche
    │  se fallisce o la forma è errata, correggi CAD o mesh (max 3)
    │  altrimenti attendi approvazione visiva del modello
    ▼
u1 handoff       → part.3mf + card personalizzata per lo slicer attivo (+ .stl backup)
    │
    ├─ Livello 0 → u1 open part.3mf (oppure consegna file + guida semplice)
    ├─ Livello 1 → u1 slice → u1 check-gcode → riepilogo umano → u1 printer upload (print=false)
    └─ Livello 2 → u1 printer preflight → conferma umana "AVVIA STAMPA" / "START PRINT" → u1 printer start
```

---

## 4. Regole DfAM Universali (scalate sul profilo attivo)

Usa i valori del profilo attivo (`nozzle_mm`, `bed_mm`, `safe_bed_mm`, `extruders`). Default tipici per ugello **0.4 mm** (se `nozzle_mm` cambia, scala proporzionalmente):

| Feature | Regola | Esempio a ugello 0.4 mm |
| --- | --- | --- |
| Inviluppo | ≤ `safe_bed_mm` di default (`--allow-full-bed` solo su richiesta esplicita) | U1: 250³ safe / 270³ max |
| Parete sottile | ≥ **2 × `nozzle_mm`** (2 perimetri) | ≥ **0.8 mm** |
| Dettaglio in XY | ≥ 1–2 × `nozzle_mm` | ≥ 0.4–0.8 mm |
| Pavimento / tetto | ≥ 4 layer (≥ 0.8 mm a layer 0.20) | ≥ 0.8 mm |
| Foro passante libero | nominale + 0.3 mm | Vite M4 → Ø 4.3–4.4 mm |
| Parete attorno a vite / inserto | ≥ 3 × `nozzle_mm` | ≥ 1.2 mm |
| Sbalzi senza supporti | ≤ `overhang_deg` (default **45°**) | Riorienta, aggiungi smussi o prevedi supporti |
| Appoggio sul piatto | Faccia piatta ampia (`bed_contact_area_mm2 ≥ 16 mm²`) | Mai "sfera appoggiata su un punto" |
| Snap-fit / incastri | Gioco 0.2–0.3 mm, raccordi interni | Evita spigoli vivi sollecitati |
| Testo in rilievo | Altezza ≥ 6 mm, tratto ≥ 2 × `nozzle_mm` | Tratto ≥ 0.8 mm |
| Multi-colore / multi-materiale | Un solo slot fisico per corpo in handoff, anche condiviso. Max `profile.extruders` filamenti fisici per plate | U1: max 4 (`T0`–`T3`) |

---

### Qualità e risparmio per sculture

- Confronta silhouette, espressione, piani di luce e vuoti con il concept. Ispeziona anche il retro, la base e il lato che riceverà supporti. Una mesh chiusa può comunque perdere un'ala o un dito. Usa `--keep-parts` e `mesh split` prima di scartare corpi. Controlla `dfam toolmap.json` per campionare ogni parte indipendentemente. Il campionamento delle pareti non certifica ogni dettaglio.
- Una superficie curva vicina al piatto può sembrare un appoggio se si misurano solo i centri dei triangoli. `dfam` conta come piano le facce inferiori con tutti i vertici alla quota di base, anche su mesh fitte. Leggi `bed_contact_area_mm2`. La preview CPU permette di vedere il fondo anche senza OpenSCAD.
- Uno STL chiuso descrive il volume esterno. Il materiale effettivo dipende da pareti, riempimento, supporti e spurgo. Non svuotare automaticamente pezzi funzionali. Per una sfera decorativa valuta [due calotte](../examples/hollow_hemisphere.py) con il bordo sul piatto, la giunzione all'equatore e la chiusura della cupola verificata strato per strato. Lo 0% di riempimento è un'opzione solo se il tetto regge. Evita `voxel` sulle cavità intenzionali.
- Nel test con build123d 0.14 la calotta da 80 mm ha prodotto due triangoli degeneri ai poli. `mesh repair` li ha rimossi conservando la cavità e la parete minima campionata di 1,599 mm. Controlla sempre il file riesportato in preview e DfAM. Al contrario, su una mesh densa già `watertight` (es. scultura `1536` da 1,69M facce), la rimozione cieca di 1 triangolo sliver può aprire un foro: `mesh.py:_bodies` ora preserva la chiusura se la rimozione romperebbe `is_watertight`.
- **Regole operative AI 3D locale (`trellis.cpp` / RTX GPU, verificate sul campo):**
  1. *Remesh obbligatorio in `--no-texture`:* senza texture PBR (`pbr6` vuoto), `trellis-cli` salta il post-processing C++ ed esporta il raw FlexiDualGrid grezzo (milioni di facce e >100k micro-frammenti non-watertight). Usare `--dump-post` attiva invece il remesh watertight C++ `remesh_narrow_band_dc`.
  2. *Pinch-edge DC, micro-bolle interne e STL float32:* `remesh_narrow_band_dc` chiude i fori ma può lasciare spigoli pinch a 4 facce e micro-bolle interne a volume negativo (`volume <= 0`). `manifold3d.Manifold` li risolve in C++, mentre la separazione micrometrica dei soli pinch-vertex (`trellis.py` + fallback in `mesh.py:_export`) e lo scarto delle bolle `volume <= 0` preservano `watertight: true` anche dopo export STL float32.
  3. *Incisione rilievi (`--band 1`) e decimazione QEM:* `--band` auto (`res/512`) allarga l'offset DC a `1024`/`1536` per sopprimere speckle PBR (inutili in shape-only) e smussa i micro-rilievi → forzare **`--band 1`**. Evitare `manifold3d.simplify()` a tolleranza larga (crea faccette piatte su superfici organiche): usare la **decimazione GPU/C++ QEM** tramite `post-replay --geometry-res 1024 --no-remesh --no-bake --keep-components --faces N --dump-geometry` passando OBJ puri `v`/`f` (senza record `o`, aggirando il bug MSVC `/O2` di `post_replay.cpp:206` sui `.post`), seguita da un micro-taglio piano a `Z=0` per conservare l'area di appoggio; se QEM lascia uno spigolo aperto, restituire la mesh watertight integra anziché ricadere su semplificazioni greedy che sfaccettano le superfici lisce.
  4. *Scelta motore locale, cutout, prospettiva reale, solidificazione e limiti CUDA:*
     - **Audit cutout (`--bg-only` / `--dump-bg`, flag booleani senza argomento path):** su foto reali con sfondi complessi o superfici scure lucide, verificare sempre i ritagli BiRefNet prima dell'inferenza 3D e verificare l'angolo effettivo di ogni immagine dai pixel (mai fidarsi dei nomi file).
     - **Il binario TRELLIS.2** (condizionamento semantico DINOv3) supporta multi-vista reale con azimuth ed elevazione (`--view PATH:AZ:EL`, es. `:12` per foto smartphone riprese leggermente dall'alto, e `--refine-mesh` solo con `--model trellis`), ma su soggetti figurativi e ritratti ammorbidisce fisionomia e dettagli fini ai parametri veloci di default (`12` step, `blend-temp 2.0`, `1024`).
     - **`--engine pixal3d`** (proiezione pixel view-aligned, single-view, open-weights) migliora la fedeltà frontale senza copiare righe/micro-texture della foto; i suoi `.post` sono **già in frame glTF Y-up** (`post_to_glb(..., y_up=True)` evita la rotazione di 90° sul dorso), `--fov` va adattato all'ottica reale (es. `~30°` su render teleobiettivo studio vs `~49°` su smartphone) e le foto riprese dall'alto richiedono livellamento del piedistallo (`u1 mesh solidify --level-tilt`, piano SVD su 36 settori azimutali del bordo inferiore). Restando single-view, fianchi e retro sono dedotti e possono divergere dal soggetto reale.
     - **`--engine pixal3d-mv` / `u1 mv-reconstruct`** (runtime PyTorch isolato `venv-ai3d-mv`, `SDPA` + `FlexGEMM` + `CuMesh` + `o-voxel` + `NATTEN 0.21.6` compilati SM 86, shape-only senza texture/RMBG-2.0): usa camere calibrate in convenzione Blender/NeRF, padding quadrato senza stiramento 4/3, matting `BiRefNet` locale a framing 1:1 esatto, `u1 mv-check` (4 livelli di coerenza multi-vista con `report_only`, `mask_or_exclude` e `propose_2d_fix`), proiezione sparsa diretta sui soli `coords` attivi (riduce il picco VRAM a `1536` da `23,2 GiB` a `5,9–9,1 GiB` su RTX 3090) e carving visual-hull conservativo confidence-aware sullo Stage 1 (elimina lastre di fondo e appendici simmetriche allucinate). `MapAnything Apache` stima FoV (`±0,5°` su foto reali, `~1,2 s`, `~7,6 GiB` VRAM) e `depth_z`, ma su turntable con sfondo statico o 4 viste rade a 90° schiaccia le estrinseche verso `0°` → combinare `--estimate-cameras --azimuths` (modalità ibrida turntable) oppure fornire `--cameras` e verificare sempre `ESTIMATED_POSES_COLLAPSED` e `u1 mv-check`.
     - **`--engine direct3d`** (`Direct3D-V3`, MIT, anche via `--coarse-mesh` sopra una mesh multi-vista solida e chiusa o integrato in `u1 mv-reconstruct --refine direct3d`) preserva micro-dettagli ad altissima frequenza (e può recuperare dettagli di volti piccoli dove `Pixal3D MV` sfoca per `5×5` patch DINOv3 + fusione `average`), **al punto da scolpire in 3D anche le righe di layer FDM o difetti fotografici presenti nell'input** → su foto di oggetti già stampati applicare prima un **filtro notch FFT mascherato sulla sola pelle** (proteggendo palpebre/labbra/capelli/dettagli) e normalizzare il framing delle foto a mano libera prima di `P1`; crasha `ggml_cuda_kernel_launch` se `--d3d-max-tokens > 65535` (limite hardware `gridDim.y/z` CUDA) e restringe la scala al default `20000` → usare `50000–56000` e **`--d3d-cfg` moderato (`2,8–3,5`) con `18–22` step** (un `cfg` basso su fronte de-righato FFT riduce drasticamente ruvidità e righe FDM sul volto frontale). **Attenzione a 3 accortezze verificate sul campo:** (a) scartare sempre prima le micro-sacche interne a volume negativo dello sparse Marching Cubes di Direct3D-V3, proteggere le superfici frontali con z-buffer ortografico (`w_rear = 0`), fondere solo il retro occluso (`-n_z > 0,35`) sulla base P1 via `cuBVH` e decimare con GPU QEM (`CuMesh.simplify`) direttamente da `1536³`; quando anche il retro richiede micro-dettagli `1536³` alla pari del fronte (es. ciocche affilate o panneggi di statuine), eseguire un **Dual-Pass Front + Back `Direct3D-V3 1536`** (ruotando la base coarse di `180°` attorno a Y per il pass posteriore) e fondere i due pass su griglia `1536³` tramite blending SDF `C²` quintico (`cuBVH.signed_distance`) + narrow-band Dual Contouring con **`band=1,0`** (evitando bande troppo sottili `< 0,8` che collassano i gusci in cavità interne) e pull-back del guscio esterno; (b) risolvere eventuali pinch-edge STL float32 via `manifold3d` alla scala target (`150–200 mm`) + livellamento piedistallo SVD prima dell'export finale; (c) **mai** lanciare `Direct3D-V3` *senza* `--coarse-mesh` su ritagli ROI troncati (invoca `TRELLIS.2` Stage-1 `ss_flow.gguf` e collassa in una piastrella 2D piatta — per ROI testa/busto usare `Pixal3D 1536` con `--fov` stretto o passare un `--coarse-mesh` ritagliato da `P1`). Evitare inoltre deformazioni `RBF` sparse cieche su volti scultorei ad alta densità e ispessimenti ciechi multi-pass lungo la normale su solchi concavi (degradano l'anatomia 3D anche se le metriche 2D migliorano).
     - **Solidificazione lossless di gusci cavi:** il narrow-band DC a `1536` (`--band 1`) può produrre gusci sottili a fondo aperto (pochi cm³ e pochi mm² sul piatto). Prima di riempire un guscio controlla fondo, continuità dell’anello, spessori, appoggio e chiusura strato per strato nello slicer. Conserva le cavità volute che superano questi controlli. Per gusci involontari `u1 mesh solidify` (e `u1 photo --solidify`) riempie le fette 2D lungo Z, erode un nucleo interno sicuro (con chiusura per-fetta alla base) e lo unisce in booleana `manifold3d` lasciando intatto il 100% dei triangoli esterni e ripristinando appoggio piano a `Z=0`.
     - **Qualità prima della velocità e onestà visiva:** non sacrificare mai la qualità per ridurre i minuti di inferenza e non auto-valutare mai alta la somiglianza guardando una sola vista o la sola levigatezza; ispeziona sempre tutte le 7 viste (inclusi profili, retro e `bottom.png`) fianco a fianco con l'utente e verifica i vincoli di licenza territoriale (es. Hunyuan3D 2.0/2.1 esclude l'UE). I log specifici dei singoli test/benchmark vivono nei rispettivi documenti di caso studio sul branch di ricerca, non nelle regole generali.
  5. *Docs-first, matematica e pipeline composite multi-stadio (oltre il one-shot):* prima di scegliere o scartare modelli, checkpoint, parametri o librerie, consultare sempre la documentazione ufficiale aggiornata (il settore evolve più in fretta del training set). Quando un generatore one-shot non raggiunge la qualità richiesta, l'agente deve operare come **regista di pipeline composita** sfruttando matematica, geometria e moduli dedicati:
     - **Pose delle fotografie.** L’[adattatore TRELLIS.2](../src/u1tools/trellis.py) di `u1 photo` imposta gli azimut successivi a passi di 90°. `PATH:AZ:EL` è una sintassi del binario sottostante. Non assegnare 90° a uno scatto obliquo e non sostituirlo in silenzio. Per pose irregolari usa camere calibrate con `--engine pixal3d-mv` o `u1 mv-reconstruct` e verifica le proiezioni.
     - **Separazione delle frequenze:** quando una sola passata globale deve gestire insieme superfici lisce (es. pelle) e dettagli affilati (es. capelli, modanature, ali), separare le frequenze per zone (maschere semantiche / blending di dettaglio ad alta frequenza o regolarizzazione Laplaciana/Taubin spazialmente variabile) oppure raffinare in spazio 2D su normal map coerenti (`3D → 2D → 3D`).
     - **Scomposizione ibrida e ROI:** sostituire geometrie analitiche, simmetriche o tornite (basamenti, filetti, cornici) e dettagli sottili/staccati con codice CAD / Blender procedurale (`Screw`, rivoluzioni, heightmap), e riservare l'alta risoluzione voxel (`Crop & Graft` o stadi superiori) alle sole regioni organiche hero.
- Leggi `decorative_strategy` come ipotesi per prove nello slicer. Modifica un parametro alla volta e confronta superfici, linee di giunzione, segni dei supporti e cambi di testina. Valuta tempi e grammi con `u1 compare-slices` solo fra varianti approvate. I risparmi restano stime fino a stampa misurata.
- **Audit forense G-code universale (`u1 audit-gcode`), isole pendenti, 1° layer/filamenti reali, dettagli fini e cupole organiche (qualsiasi stampante/slicer):**
  1. *Controllo anti-duplicati e audit strato per strato:* quando un `.3mf` o uno screenshot mostra tempi/grammi anomali o conflitti di percorso, controlla per primo il numero di `<object>` / `<item>` sul piatto con `u1 audit-gcode`. Prima della consegna verifica sempre strato per strato: `0` isole sospese (`floating_islands_count`), **`0` isole pendenti ad alto effetto leva prive di vera `Support interface` solida** (`pendant_island_missing_interface`), `0` layer vuoti, luce torre-modello (`min_tower_clearance_mm >= 1 mm`), `0` blocchi sotto il minimo fisico dell'ugello (`< 0,2 × nozzle_mm`), `0` warning critici di log (`lost branch`, conflitti) e mappa colori del Layer 1. Per affettare progetti `.3mf` autosufficienti (AMS/MMU/Color Mixing/VLH) senza sovrascrivere le impostazioni incorporate usa `u1 slice --use-project-settings`.
  2. *Isole pendenti ad alto braccio di leva e trappola dei rami cavi (`0 mg` `Support interface`):* un'isola che nasce a `Z > 0` e resta staccata dal corpo per `≥ 5–8 mm` (es. code pendenti, orecchie lunghe, braccia/mantelli) può passare il controllo `floating_islands` se un tubo `tree_slim` / `tree_strong` / `tree_hybrid` a 1 parete la sfiora di lato, pur lasciando **`0,00 mm²` di `Support interface` sotto la punta** — con altissimo rischio di distacco o vibrazione durante stampe lunghe o cambi utensile. Verifica sempre `pendant_islands` in `u1 audit-gcode` (`has_solid_support_interface: true`): quando rileva punte cave, passa a supporti ad albero **`organic` a 2 pareti** con `2–3` layer d'interfaccia concentrica (su layer fisso) oppure **`normal(auto) snug`** (quando si usa altezza strato variabile VLH incompatibile con `organic`), accompagnati da Z-hop verticale (`Normal Lift`) anziché diagonale, `reduce_crossing_wall` e `slowdown_for_curled_perimeters`.
  3. *Adesione 1° layer, ventole anticipate e portata reale delle bobine fisiche (`first_layer_audit` + `volumetric_flow_audit`):* su stampe alte con appoggio ridotto (`< 500 mm²`), evita 1° layer troppo sottili (`< 0,35 × nozzle_mm`, es. `0,12 mm` su ugello `0,4 mm` su PEI testurizzato → usa `~0,5 × nozzle_mm` lento, brim `5–6 mm` con gap calibrato `0,05 mm` se ci sono micro-dettagli al piano), spegni la ventola pezzo sui primi `2–3` layer e riduci/ritarda eventuali ventole ausiliarie laterali (`M106 P2`) per non raffreddare asimmetricamente torre o zampe. Calibra sempre temperatura, portata massima e picco di **ramming sulla torre** sulle **bobine reali caricate** (es. PLA Matte con cariche minerali o PLA standard `11–12 mm³/s` e ramming moderato, non profili High-Speed da `15–25 mm³/s` ripetuti 1.000+ volte); verifica con `u1 audit-gcode --max-volumetric-flow <limite>`.
  4. *Dettagli multicolore sottili (`< 3 × nozzle_mm`, es. occhi, unghie, intarsi):* **mai fermarsi alla sola anteprima mesh (Blender/CAD)**. Un dettaglio convesso largo `< 1 mm` verniciato solo sulla faccia frontale viene mangiato dal colore adiacente durante la segmentazione MMU dello slicer (effetto tratteggiato) oppure, con penetrazione colore troppo profonda, può generare cunei interni su `Inner wall` / infill. Avvolgi la pittura fino al fondo del solco concavo (sezione piena `≥ 2,5–3 × nozzle_mm`), limita la penetrazione colore su micro-punti e ispeziona sempre i **percorsi estrusi reali** con `u1 audit-gcode --macro-box`.
  5. *Cupole organiche lisce a layer fini (`~0,2 × nozzle_mm`) e qualità "studio":* consulta sempre la **documentazione ufficiale dello slicer attivo** (reperita tramite `configuring-printer` e annotata in `.u1/printers/<chiave>/notes.md`) per i nomi esatti dei parametri. In generale, sulle curve organiche quasi orizzontali disattivare il singolo perimetro superiore (`only_one_wall_top = 0`), preferire pattern superiori concentrici ed evitare `Gap infill` frammentato sul top elimina i "crateri" seghettati in cima a dorsi e teste; ridurre velocità/accelerazione delle pareti esterne, attivare parete esterna di precisione, evitare attraversamenti di parete e rallentare sui perimetri sporgenti uniforma lucentezza e dettagli (a fronte di ~`+8–10%` di tempo e `~0 g` extra).
  6. *Igiene di consegna:* prima di chiudere, rimuovi i `.3mf` intermedi lasciando solo le varianti definitive ben nominate; quando il pacchetto è destinato a un altro operatore/agente, includi un breve report con tempi/grammi attesi (±2%), mappa bobine fisica e checklist pre-stampa.
- **Slicing docs-first, cuciture e profili specifici per stampante:** i nomi esatti dei parametri, le compatibilità fra versioni dello slicer e i quirk di macchina/slicer (es. Snapmaker Orca `2.4.2 / 2.4.3`, Bambu Studio, PrusaSlicer, Cura) si leggono dalla documentazione ufficiale della stampante/slicer attivi (`configuring-printer` → `.u1/printers/<chiave>/notes.md` e scheda `printers/<id>.md`, es. [`printers/snapmaker_u1.md`](../printers/snapmaker_u1.md)). Verifica sempre `paint_seam` dentro `3D/Objects/*.model` oltre a `seam_position`, confronta 3 varianti concrete (*Massima Sicurezza & Dettaglio*, *Bilanciata*, *Rapida*) con `u1 slice --set` + `u1 audit-gcode` + `u1 compare-slices` quando CLI è disponibile, e includi uno screenshot reale dell'anteprima slicer nelle pubblicazioni.
- **Strumenti opzionali (Rodin MCP e Blender Lab MCP):**
  - *Hyper3D Rodin MCP (`skills/rodin-mcp/SKILL.md`):* verifica `capabilities` in `u1 doctor`, guida il setup OAuth (`https://api.hyper3d.com/api/mcp` o `@hyper3d/cli`) se manca GPU o serve un salto organico, e **chiedi sempre consenso su un piano dettagliato prima di consumare crediti**, chiudendo poi nel loop `u1 mesh` + `u1 preview` (7 viste) + `u1 dfam` + `.3mf`.
  - *Blender 5.1+ & Blender Lab MCP ufficiale (`skills/blender-mcp/SKILL.md`):* utile per **ritocchi chirurgici localizzati**, **basamenti analitici torniti** e **tagli con perni/incastri** (`0,15–0,25 mm`/lato), evitando rimodellazioni organiche cieche su volti ad alta densità. Usa sempre l'estensione ufficiale [Blender Lab MCP](https://www.blender.org/lab/mcp-server/) (mai `read_factory_settings()` con MCP attivo, lavoro solo locale su copie di backup) e richiudi nel loop `u1 preview` + `u1 dfam`.

### Statuine e modelli multi-pezzo FDM (Standard CAD + Blender + Multi-Piatto)

Quando una statuina o scultura supera `~120–150 mm`, combina zone a diversa densità di dettaglio (volto/capelli vs corpo vs basamento) o richiede grandi gabbie di supporti se stampata monolitica, applicare lo standard multi-pezzo verificato:

1. **Taglio non-planare (`build123d` + Blender `MANIFOLD`) vs taglio piano nello slicer:**
   - Usare il taglio piano dello slicer solo per sezioni semplici prive di interferenze.
   - Quando ciocche di capelli, mani, dita, mantelli o accessori attraversano il piano di taglio naturale (es. collo/mento o vita), costruire una **maschera di partizione CAD non-planare** e applicare booleane esatte (`MANIFOLD`) in Blender così da preservare al 100% i dettagli sottili senza troncarli, ottenendo comunque facce di giunzione piane pronte per l'appoggio sul piatto.
2. **Ingegneria dei giunti CAD parametrici (`build123d`):**

| Elemento del giunto | Regola universale verificata | Note operative |
| --- | --- | --- |
| **Profilo perno** | Anti-rotazione (**stadio / oblungo**, **D-shape** o **doppio perno**) | Evita perni cilindrici singoli che ruotano durante l'incollaggio |
| **Gioco radiale XY (per lato)** | **`0,15–0,20 mm`** (CoreXY calibrata) · **`0,25 mm`** (universale / marketplace) | Misurato per lato (`0,30–0,50 mm` diametrale); non scendere sotto `0,15 mm` su FDM `0,4 mm` |
| **Gioco assiale Z (*headroom*)** | **`+0,40–0,50 mm`** di tasca più profonda del perno | Evita che residui di colla o sbavature di bridging impediscano la chiusura a filo |
| **Smussi di invito (*lead-in*)** | **`0,50–0,60 mm × 45°`** sia in testa al perno sia sull'**imbocco della tasca** | Compensano il piede d'elefante (`Z=0`) e guidano l'innesto senza forzare |
| **Tetto interno della tasca** | **Cono/cupola `≥ 45°`** auto-portante | Elimina al 100% i supporti dentro le cavità chiuse |
| **Scarico colla e sfogo aria** | Tasca di scarico circolare (`0,25–0,30 mm`, tenendo `≥ 1,3 mm` dal bordo estetico) + **scanalature verticali** (`~1,2–1,5 × 0,5 mm`) sui lati del perno | Impedisce l'effetto pistone idraulico e la fuoriuscita di cianoacrilato sulla linea di giunzione |
| **Orientamento maschio / femmina** | **Perni maschi rivolti verso `+Z`** (su base e sommità busto); **tasche femmine aperte a `Z=0`** | Garantisce appoggio piano sul piatto per ogni pezzo e zero supporti sotto i perni |
| **Ancoraggio piedi / caviglie** | Centrare i perni sotto le **colonne solide delle caviglie** (non sull'avampiede sottile), con profondità inferiore allo spessore locale della caviglia | Verificare sempre `bottom.png` e gli spessori residui: un perno sul dorso del piede fora il collo del piede |

   - Dopo la risoluzione di eventuali pinch-edge STL float32, verificare sempre `bed_contact_area_mm2` su ogni singolo STL; se un micro-nudge solleva una suola piana di `0,01 mm`, ripristinare il piano `Z=0` con `u1 mesh repair --cut-mm 0.05`.
3. **Orientamento, Multi-Piatto per ruolo e verifica G-code (`u1 audit-gcode`):**
   - **Dritto a `0°` sulla faccia piana (non inclinazione SLA):** su pezzi dotati di faccia di taglio piana, l'appoggio **verticale `0°`** minimizza i segni dei supporti sul fronte (fino a `< 1%` di interfaccia frontale su teste con capelli a caschetto), massimizza l'adesione al piatto e riduce i grammi di supporto rispetto al tilt `20°–45°` importato dalla stampa a resina SLA (che resta sensato solo su miniature monolitiche senza faccia piana).
   - **Multi-Piatto per ruolo (superiore a monolitico e piatto unico):** separare i piatti per funzione consente di differenziare layer, pareti e riempimento senza compromessi e isola eventuali guasti al singolo pezzo:
     - *Piatto Testa Hero:* layer fine (`~0,2–0,3 × nozzle_mm`, es. `0,08–0,12 mm` su `0,4 mm`), parete esterna di precisione, **Scarf Joint Seam** sui colli/forme arrotondate, supporti ad albero snelli/organici verificati senza contatti sul volto.
     - *Piatto Corpo:* layer bilanciato (`~0,4 × nozzle_mm`, es. `0,16 mm`), `3` pareti, infill `10–12%` gyroid/adaptive cubic, supporti ad albero verificati (`0` rami persi).
     - *Piatto Base CAD:* layer rapido (`~0,5 × nozzle_mm`, es. `0,20 mm`), `4` pareti, `25%` infill (zavorra antiribaltamento), **`0` supporti**, ironing opzionale sulla faccia superiore piana.
   - **Interfacce di supporto in materiale dissimile (es. PLA + PETG su toolchanger/MMU):** prima di consigliarle su parti verticali alte (`> 100 mm`), verificare con `u1 slice` + `u1 compare-slices` il peso reale della **torre di spurgo a piena altezza** e il numero di cambi utensile: su corpi alti e snelli la torre può consumare molta più plastica del supporto stesso; riservare l'interfaccia Zero-Z a sbalzi orizzontali critici o parti basse/compatte.
   - **Audit obbligatorio:** verificare **ogni piatto** con `u1 audit-gcode` (`0` isole sospese, `0` blocchi `< 0,2 × nozzle_mm`, `0` warning di rami persi) e confrontare le 3 varianti (Collezionista / Bilanciata / Rapida) prima della consegna.

### Repliche e confronto delle prove

- Concorda se replicare lo scatto o il riferimento elaborato. Conserva gli originali e verifica prima foto contro riferimento, poi lo STL contro il bersaglio approvato con [`u1 compare-views`](../skills/image-to-3d/SKILL.md#confronto-di-una-replica). Tieni immagini, mappa e HTML in locale. Usa `artifacts/` per il rapporto, fuori dalla cartella di pubblicazione perché `publish-pack --bundle-zip` la include ricorsivamente. Anche senza metadati il soggetto resta riconoscibile.
- Verifica la posa dai contenuti, conserva proporzioni e campo visivo nei ritagli e controlla la riproiezione sugli originali. Una vista sintetica non aggiunge una misura indipendente. Per attestare quote servono misure o sorgenti con tolleranze note. Le distanze tra punti in pixel risentono di posa, scala e prospettiva.
- Nei test RTX 3090 il controllo delle viste incoerenti ha recuperato dettagli locali. La rifinitura P2 e il filtro delle righe hanno migliorato il fronte senza garantire profili fedeli. Un minor errore sui punti annotati ha persino accompagnato deformazioni del volto. Confronta a parità di camera e scala le sette viste, i dettagli a 1:1 e le zone che dovevano restare invariate. Mostra anche le perdite e le regioni senza dati.
- Per confrontare due varianti fissa prima il criterio di scarto, modifica una variabile e registra in cartelle locali separate versione, parametri, seed, viste usate e viste di controllo. Distingui il giudizio visivo dell’utente dai risultati di `dfam` per corpo, dello slicing e della prova fisica. Indica quali verifiche mancano.

### 3MF dipinti e Color Mixing

1. **Ispeziona il 3MF.** Cerca `paint_color` in tutti i file `.model` sotto `3D/`, compreso `3D/3dmodel.model`. Una ricetta in `Metadata/toolmap.json` documenta la miscela desiderata, ma da sola non la configura in Orca. Controlla anche `Metadata/project_settings.config`, se presente.
2. **Verifica le miscele.** Salva e riapri il progetto nello slicer di destinazione. Confronta gli ID dipinti con gli slot fisici, le coppie di filamenti e le percentuali delle miscele virtuali. Il rispetto di una soglia di avviso sui rapporti non esclude altri avvisi né certifica la resa ottica.
3. **Controlla i percorsi.** Le facce a Z = 0 possono avere un solo colore mentre i fianchi cambiano colore già entro l'altezza del primo strato. Verifica in Preview i filamenti effettivamente usati sul modello. In assenza di slicing, indica nella consegna quali controlli restano aperti.

Il conteggio `paint_color_triangles` di `publish-pack` segnala la presenza di pittura. Non ricostruisce le ricette e non verifica i percorsi: esegui sempre `u1 audit-gcode` (con `--macro-box` sulle zone fini `< 3 × nozzle_mm`) e consulta la documentazione ufficiale dello slicer attivo (per Snapmaker Orca 2.4.3 vedi [`printers/snapmaker_u1.md`](../printers/snapmaker_u1.md)). Verifica un campione fisico quando la resa cromatica è critica.

## 5. Sicurezza e Fail-Closed (Non Negoziabile)

### Vietato sempre

1. Scrivere `.gcode` / `.gco` a mano o "di ispirazione".
2. Inventare vertici STL come testo.
3. Inviare `print=true` durante l'upload (`u1 printer upload` rifiuta sempre `print=true`).
4. Inviare comandi di movimento, riscaldamento, toolchange, avvio o annullamento stampa senza conferma esplicita dell'operatore.
5. Superare `profile.max_nozzle_temp` o `profile.max_bed_temp` o `profile.extruders`.
6. Usare profili CLI con `"inherits"` non appiattiti (`u1 slice` li blocca; usare `u1 profiles sync`).
7. Assumere `T1 = Toolhead 1` su sistemi multi-estrusore (`T0` = Toolhead 1 / Estrusore 1 = `extruder`).
8. Ignorare errori di `u1 check-gcode` (temperature fuori limite, `X-nan`, densità filamento 0, macro start mancanti) o di `u1 printer preflight`.

### Regole di avvio stampa (Livello 2)

Il comando `u1 printer start <file> --confirm "AVVIA STAMPA"` (accetta anche `"START PRINT"`) **rifiuta via codice** l'avvio se:
- `autonomy_level < 2`;
- la frase di conferma non è esatta (un "ok" o "vai" non basta);
- `preflight` fallisce su qualunque gate hard (stampante non in `standby`/idle, file remoto assente, G-code non valido, filamento/ugello incoerenti quando esposti dal firmware).

La conferma che **il piatto è fisicamente libero** richiede sempre verifica umana esplicita (eventuale foto camera fresca via `u1 printer snapshot` è un ausilio, mai un sostituto del via libera umano).

---

## 6. Come Parlare con l'Utente (Obbligatorio)

L'utente potrebbe non essere un maker esperto. Parla chiaro, frasi corte, **una domanda alla volta**. Evita gergo tecnico (niente "manifold", "Moonraker", "Klipper", "G-code", "inherits") finché non serve davvero.

### Discovery del pezzo (prima di scrivere CAD)

1. **A cosa serve?** Una frase semplice.
2. **Hai una foto, uno screenshot o un link** di riferimento? Se no, procedi a parole.
3. **Misure in millimetri?** Se non le sa, proponi un default concreto e chiedi conferma ("Propongo 80 × 40 × 12 mm, va bene?").
4. **Uno o più colori/materiali?** Default 1 materiale su `T0` (se `profile.extruders > 1`, indica il massimo).
5. **Materiale?** Default **PLA** (avvisa se TPU/ABS richiedono attenzioni extra).

Riassumi il pezzo in **3 bullet** e attendi un "sì" prima di generare. Dopo `preview` + `dfam`, mostra almeno l'immagine isometrica e chiedi **"Ti sembra giusto? Manca qualcosa?"** prima di chiudere con `u1 handoff` (e eventuale Livello 1/2).

### Output minimo di un pezzo riuscito

```text
models/<nome>/part.scad            # oppure part.py, sorgente mesh o ai3d/raw.glb + job.json
models/<nome>/part.stl             # mesh compilata (o STL per corpo)
models/<nome>/preview/*.png        # anteprime verificate con vision
models/<nome>/part.3mf             # file pronto per lo slicer
models/<nome>/APRI_IN_*.md         # guida passo-passo personalizzata
models/<nome>/README.md            # quote, materiale, note
```

---

## 7. Mappa Architetturale del Repository

| Componente | Percorso | Ruolo |
| --- | --- | --- |
| File agente unico (radice) | `AGENTS.md` | Contratto universale, gate prontezza/conferma e regole non negoziabili |
| Mappa di ingresso | `PROJECT_INDEX.md` | Albero decisionale pronto/mancante e riferimenti ai flussi |
| Manuale operativo | `docs/KNOWLEDGE.md` | Regole DfAM, dialogo, qualità sculture, livelli 0/1/2, safety |
| Schede & preset stampanti | `printers/*.json`, `printers/*.md` | Snapmaker U1, Klipper generica, FDM generica, Bambu, Prusa, Ender-3 V3, Voron |
| Profilo e libreria locale | `.u1/profile.json`, `.u1/printers/` *(gitignored)* | Profilo attivo, copie per-macchina, `INDEX.md`, `notes.md` e snapshot isolati |
| Valutazione AI Agent | `docs/AGENT_EVAL.md`, `scripts/eval_agent_scenarios.py` | Procedura ripetibile 6 scenari / 5 metriche (confronto prima/dopo su git ref) |
| Procedure | `skills/<nome>/SKILL.md` | [Mappa delle skill](../skills/README.md), incluse `rodin-mcp`, `blender-mcp` e `publishing-marketplace` |
| Ingressi e ottimizzazione | `src/u1tools/` | `route`, `setup-pack`, `mesh`, `concept`, `photo`, `compare-views`, `compare-slices`, `publish-pack` |
| CLI deterministico | `python scripts/u1` → `src/u1tools/` | `doctor`, `discover`, `init`, `profile`, `profiles`, `compile`, `preview`, `dfam`, `assemble`, `handoff`, `open`, `slice`, `check-gcode`, `printer` |
| Backend di rete | `src/u1tools/backends/` | `none`, `moonraker-generic`, `moonraker-u1` |
| Bootstrap | `scripts/bootstrap.ps1` / `.sh` / `.py` | Installazione 1-comando via `uv` (Python 3.12 + OpenSCAD + rilevamento slicer) |

---

## 8. Registro Aggiornamenti

| Data | Cosa è cambiato | Fonte |
| --- | --- | --- |
| 2026-09-02 | Prima stesura robusta: specs, formati, T0–T3, pipeline code-to-CAD, safety, criticità wiki | wiki.snapmaker.com/en/snapmaker_u1, FAQ/u1, Orca QSG, QSG PDF V1.2.0, profili `Snapmaker U1`, repo Snapmaker u1-klipper / u1-moonraker |
| 2026-09-02 | Skill universali in `skills/`, CLI `u1`, requirements/bootstrap, QSG PDF → Markdown, pipeline allineata ai tool | Agent Skills spec, Orca CLI 2.3/2.4 (`--slice 0`), OpenSCAD CLI, Moonraker upload `print=false` |
| 2026-09-02 | Default = 3MF da aprire in Orca (`u1 handoff`). Interview per utenti non esperti. Bootstrap Mac+Windows | Snapmaker Orca QSG formati `.3mf` |
| 2026-12-07 | Evoluzione a toolchain universale multi-stampante: profili in `printers/` + `.u1/profile.json`, `u1 discover`/`u1 init`, auto-flattener profili slicer (`u1 profiles`), `u1 check-gcode`, backend modulari (`none`, `moonraker-generic` con discovery dinamico Klipper, `moonraker-u1`), livelli di autonomia 0/1/2 con Safety Gate deterministico (`preflight`, `AVVIA STAMPA` / `START PRINT`), fix 9 bug audit (B1–B9). Specifiche U1 spostate in `printers/snapmaker_u1.md` | Audit completo repository + scelte architetturali Fase 1 |
| 2026-12-17 | Ingressi CAD, mesh e scultura, ambienti isolati, controllo CPU di appoggio e dettagli, confronto delle varianti. Collaudo GPU, cloud reale e stampa fisica ancora aperti. | Test offline e [requisiti](REQUIREMENTS.md) |
| 2026-12-17 | Unificato il file agente nella radice (`AGENTS.md` unico; manuale spostato in `docs/KNOWLEDGE.md`), aggiunti `missing_actions` + `--need-slice` in `u1 route` e gate esplicito "verifica → informa → conferma → installa" prima dei download pesanti. | Refactoring UX agentica + `pytest` |
| 2026-12-17 | Primo collaudo reale su RTX 3090 (Windows, CUDA 13.5, `trellis-cli` `6b9d57fb`, Snapmaker Orca v2.4.2): aggiunti rilevamento `snapmaker-orca.exe`, iniezione CUDA PATH Windows, remesh `--dump-post` + `--band 1`, separazione pinch-edge float32 STL, filtro bolle interne DC, guard sliver in `mesh.py` e tolleranza stretta `0.0001` (con nota sul bug MSVC `post_replay.cpp:206`). Documentate le regole generali sui limiti di fedeltà figurativa di TRELLIS.2/DINOv3 e sul controllo di basi cave; metriche e verdetti dei singoli benchmark mantenuti nei documenti di caso studio dedicati. | Collaudo GPU RTX 3090 + `pytest` |
| 2026-12-20 | Collaudo completo slicing CLI/GUI su Snapmaker Orca 2.4.2 (Windows): audit `.3mf` cross-slicer (OrcaSlicer `2.3.6` vs Snapmaker Orca `2.4.2`, `nozzle_type`, trappola *Trasferisci*, `paint_seam` nella mesh, ablazione supporti `organic` vs `tree_slim` e `wall_count=1` / `25°` / `critici=OFF`, warning PLA `1000C001`). Corretti 2 bug reali del toolkit: lettura BOM `utf-8-sig` in `profiles_flatten.py` (evita fallback su `@M1`) e parsing `M83`/`G90`/`E.xxxx`/`G2-G3` in `gcode_check.py` (copertura `extrusion_bbox` a piena altezza Z). | Collaudo Snapmaker Orca 2.4.2 + `pytest` |
| 2026-12-23 | Consolidate le lezioni dal confronto locale vs cloud (`AGENTS.md`, `docs/KNOWLEDGE.md`, `skills/image-to-3d`): principio *Docs-first & Math-first*, regia VLM multi-stadio, separazione delle frequenze, ortogonalità rigorosa a `90°`, `cfg` moderato su superfici lisce, scomposizione ibrida procedurale + organica e copertura di tutti e 3 i flussi (descrizioni, immagini, modifiche file esistenti). | Analisi comparativa + revisione architetturale |
| 2026-12-23 | Validati sul campo `P0` (`eval3d`), `P1` (`cameras`, `mv-check` con maschere regionali per banda e protezione `front`, `Pixal3D MV` nativo + `MapAnything Apache` su RTX 3090 con proiezione sparsa e carving Stage 1) e la pipeline composita `P1 → P2` (`u1 mv-reconstruct --refine direct3d` + `fuse-p2`: filtro sacche negative Marching Cubes, fusione direzionale del retro occluso sulla base MV via `cuBVH`, QEM GPU diretta da `1536³` + chiusura `manifold3d`). | Collaudo GPU RTX 3090 (`asymmetric_gear`, `synthetic_sculpture`, turnaround) + `pytest` |
| 2026-12-24 | Promosse su `main` le capacità verificate: rilevamento capacità PC + **Hyper3D Rodin MCP** in `u1 doctor`/`u1 route` + skill guidata `skills/rodin-mcp/SKILL.md` (setup, OAuth, piano dettagliato con consenso), ottimizzazione **slicer-aware docs-first con 3 varianti** (`u1 slice --set KEY=VALUE` + `u1 compare-slices`), fix crash CLI `--export-3mf` su Snapmaker Orca 2.4.2 e regole AI 3D distillate dai benchmark RTX 3090 (report completi conservati sul branch `feature/artwork-pipeline`). | Collaudo RTX 3090 + Snapmaker Orca 2.4.2 + `pytest` (122 test) |
| 2026-12-26 | Integrati **Blender 5.2 LTS + Blender Lab MCP ufficiale (`v1.0.3`)**: rilevamento `BLENDER_PATH` / `AgentStampanteU1/apps/Blender` e sonda `blender_mcp` in `u1 doctor`, nuova skill `skills/blender-mcp/SKILL.md`, documentazione aggiornata e fix del richiamo `trellis.binary`/`trellis.command` nello stadio `--refine direct3d` di `pixal3d_mv.py` (con nota empirica su `--no-rear-blend` quando `Direct3D-V3 --coarse-mesh` eredita già un retro pulito da `Pixal3D MV`). | Collaudo Windows Blender 5.2.6 LTS + Blender Lab MCP v1.0.3 + RTX 3090 + `pytest` |
| 2026-12-31 | Distinti confronto offline, ricostruzione e pubblicazione. Corrette le indicazioni sui pesi e sui passi di 90°. Aggiunti i controlli Color Mixing dopo la riapertura e sul primo strato. | [Prove CLI](../tests/test_agent_workflows.py), [report](../tests/test_compare_views.py) e fonti Snapmaker sopra. Verifica fisica aperta. |
| 2026-12-31 | Rebrand in **AnyPrint Agent**, libreria multi-stampante con `.u1/printers/`, hardening P0/P1/P2/P3: sanitizzazione credenziali (`ANYPRINT_*_API_KEY`, `FAL_KEY`, `PRINTER_*`) su tutti i sottoprocessi incluso `trellis.runtime_env()` in `pixal3d_mv.py:639`, vincoli fisici obbligatori macchina+ugello (risolti dopo `inherits` e con controllo nome-vs-JSON `nozzle_diameter`, mai aggirati da query esplicite) + sincronizzazione transazionale con rollback completo in `u1 profiles sync`, isolamento completo per stampante (snapshot, `SLICER_BIN`, doppia scrittura sincronizzata, `inventory()` resiliente, `profile remove`), `compare-views` con stripping lossless metadati JPEG + camera WebGL2 sicura + `--auto-orient`/`--max-dim`/`--lang`, allineamento skill/doc e valutazione AI agent a due livelli (Livello A deterministico automatico + protocollo Livello B comportamentale su LLM reali post-rilascio). | `pytest`, [test_agent_eval.py](../tests/test_agent_eval.py), [AGENT_EVAL.md](AGENT_EVAL.md) e verifica browser dal vivo (foto 12 MP + STL organico + ingranaggio piatto 200×200×12 mm a FOV 65°). Valutazione comportamentale LLM (Livello B) e stampa fisica multi-macchina aperte post-rilascio. |
| 2027-01-01 | Aggiunti strumenti universali (agnostici rispetto a stampante/slicer) nati da collaudo reale su stampe organiche multicolore: nuovo comando **`u1 audit-gcode`** (`src/u1tools/gcode_audit.py`: isole sospese strato per strato, layer vuoti/salti Z, luce torre-modello, blocchi `< 0,2 × nozzle_mm`, oggetti duplicati nel `.3mf`, log critici, Layer 1 per utensile e macro 3D dei percorsi estrusi), flag universale **`u1 slice --use-project-settings`** + `cwd=out_dir` con pulizia `SVG/` e coercizione array multi-profilo in `slice.py`, rilevamento Windows `Snapmaker_Orca` in `paths.py`. Consolidate le regole universali (verifica percorsi reali su dettagli `< 3 × nozzle_mm`, chiusura cupole organiche senza `Gap infill` frammentato, consegna pulita con soli `.3mf` definitivi) separando le specificità Snapmaker Orca 2.4.3 nella scheda [`printers/snapmaker_u1.md`](../printers/snapmaker_u1.md). | Collaudo reale Color Mixing + VLH + `0,08 mm` su Snapmaker Orca 2.4.3 + `pytest` + `eval_agent_scenarios.py`. Verifica stampa fisica ancora aperta. |
| 2027-01-01 | **`v0.3.2` — Standard statuine FDM multi-pezzo (CAD + Blender + Multi-Piatto) e fix profili vendor CLI:** promosso lo standard universale nato da ricerca documentale + 15 slicing forensi reali (`u1 audit-gcode`) e Dual-Pass Front+Back `Direct3D-V3 1536` + fusione GPU SDF (`band=1,0`): tagli non-planari CAD+Blender, giunti anti-rotazione calibrati (`0,15–0,20 mm`/lato CoreXY o `0,25 mm` universale, `0,45 mm` Z headroom, smussi `45°` perno e imbocco tasca, tetti `45°` auto-portanti, scarico colla + scanalature verticali, perni piedi sotto caviglie), orientamento `0°` dritto vs tilt SLA, Multi-Piatto per ruolo (Testa Hero / Corpo / Base CAD) e verifica costo torre su interfacce multi-materiale. Corretto in `src/u1tools/profiles_flatten.py` il campo `"from"` non standard dei profili vendor (es. `"Snapmaker"` nei JSON PETG → normalizzato a `"system"` con test di regressione). Annotati i quirk specifici Snapmaker Orca 2.4.3 (`0,08 mm` Arachne CCW → `classic + detect_thin_wall=1`, `tree_slim` + Scarf Seam, Zero-Z PETG `T0`/`T1`) in [`printers/snapmaker_u1.md`](../printers/snapmaker_u1.md). | Ricerca multi-pezzo FDM + collaudo Dual-Pass RTX 3090 + 15 slicing Snapmaker Orca 2.4.3 + `u1 audit-gcode` + `pytest` + `eval_agent_scenarios.py`. Verifica tolleranze su stampa fisica reale ancora aperta. |
| 2027-01-01 | **`v0.3.3` — Upgrade forense universale `u1 audit-gcode` (isole pendenti cave, punte sospese 1–2 px, 1° layer/ventole, portata volumetrica reale):** aggiunti in `src/u1tools/gcode_audit.py` il tracciamento delle isole pendenti ad alto effetto leva con controllo della reale `Support interface` sotto la punta (`pendant_island_missing_interface`, soglia `≥ 0,5 mm²`, che smaschera i rami albero cavi a 1 parete con `0 mm²` d'interfaccia), il rilevamento di coni/punte sospese nel vuoto anche a partire da `1–2 px` (`pointed_tip_unsupported`), `first_layer_audit` (1° layer sottile su appoggio ridotto + ventola pezzo/ausiliaria `M106 P2` anticipate), `volumetric_flow_audit` reale (`--max-volumetric-flow`, inclusi picchi di ramming sulla torre), rasterizzazione NumPy vettorializzata e board `--board` a piena altezza Z con `Support interface` in giallo. Annotate in [`printers/snapmaker_u1.md`](../printers/snapmaker_u1.md) le specificità verificate su Snapmaker Orca 2.4.3 (`tree_slim`/`tree_strong`/`tree_hybrid` → `0 mg` interfaccia su punte curve strette vs `organic` 2 pareti su layer fisso e `normal(auto) snug` su VLH; ventola ausiliaria sinistra U1; calibrazione PLA Matte/standard mantenendo ID Full Spectrum). | Audit forense reale su 4 `.3mf` Color Mixing 10 toni (Snapmaker Orca 2.4.3) + test di regressione `tests/test_gcode_audit.py` + `pytest` + `eval_agent_scenarios.py`. Verifica su stampa fisica ancora aperta. |

Quando aggiorni: aggiungi una riga, non riscrivere la storia.
