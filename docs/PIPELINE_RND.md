# Pipeline R&D Brief — Ricerca di Pipeline 3D d'Eccellenza (Branch `feature/artwork-pipeline`)

Questo documento è l'hub di ricerca aperto per **agenti avanzati** (es. Astra / modelli frontier) che lavorano su questo branch per progettare, sperimentare e validare **pipeline 3D stampabili di livello grandioso (`10/10`, mai solo "decenti")** prima di promuovere le soluzioni vincenti su `main`.

> **Come usare questo documento:** leggi qui il mandato, i fatti già verificati e le frontiere aperte senza farti ingabbiare dai vecchi tentativi. I risultati sperimentali verificati su RTX 3090 (con tavole grafiche complete) vivono in [ESITO_P1_P2_RTX3090.md](ESITO_P1_P2_RTX3090.md), [ESITO_BENCHMARK_VLM_3D.md](ESITO_BENCHMARK_VLM_3D.md), [ESITO_TUNING_LOCALE_RTX3090.md](ESITO_TUNING_LOCALE_RTX3090.md) e nel caso studio [models/donna_nera_oro/PIANO_DONNA_NERA_ORO.md](../models/donna_nera_oro/PIANO_DONNA_NERA_ORO.md).

> **Aggiornamento verificato (24 dicembre 2026, con giudizio visivo diretto dell'utente):** le ipotesi di Sezione 5 sono state testate sul campo su `donna_nera_oro` e `test_swing`:
> - **Progressi verificati (ma ancora parziali, ~`+0,5` voti complessivi rispetto ai test precedenti — ancora lontani da uno standard decente rispetto a Rodin):** il de-striping FFT sulla pelle + `cfg=2,8–3,0` (`18–22` step) su `Direct3D-V3 1536 --coarse-mesh` pulisce il solo **fronte** di `donna_nera_oro` (`D3`); su `test_swing`, `S2` (con maschere mani VLM v4) migliora inclinazione corde/dondolio e profilo mentre `S3` fa meglio mani/polsi ma perde il dondolio; `VLM-Blueprint` eccelle su basette CAD, corde elicoidali e `.3mf` 4-colori; `Pixal3D 1536` ROI (`S4b`) aumenta la pienezza facciale 3D ma sdoppia le corde.
> - **Limiti ancora aperti sul locale:** su `donna_nera_oro` (`D3`) **entrambi i lati destro e sinistro restano completamente sbagliati rispetto all'originale** (oltre a retro/chignon ruvido); su `test_swing` le rocce sotto l'altalena restano scadenti sia in `S2` sia in `S3` e il volto rimane lontano da Rodin.
> - **Scartate definitivamente:** warping facciale `RBF` sparso su mesh scultoree (`Strada 2`), ispessimento cieco multi-pass lungo la normale su micro-solchi concavi e `Direct3D-V3` senza `--coarse-mesh` su ritagli ROI troncati (`S4a`, collassa in lastra 2D piatta).
> - **Frontiere aperte:** integrazione opt-in Rodin Gen-2.5 MCP + rifinitura VLM/CAD/Blender (oggi unica strada già vicina a `10/10`), eventuale valutazione locale normal-bridged (`Hi3DGen` MIT) / `Crop & Graft` pulito, e stampa fisica su Snapmaker U1.

## Proposta del 23 dicembre 2026 · La fedeltà viene prima della finitura

**Decisione dell'utente.** Per una replica fanno fede gli originali. Se cambia la persona, il profilo di un dente o un elemento caratteristico, la prova fallisce anche quando la superficie è impeccabile. I voti delle tavole restano valutazioni storiche. Rodin è un candidato da verificare sulle stesse foto degli altri. Le procedure seguenti sono un progetto di ricerca. Le verifiche già eseguite sono nella [sezione 4](#4-fatti-verificati-sul-campo-benchmark-donna_nera_oro).

### Cosa conservare per ogni lavoro

1. **Riferimento.** Fissare prima le fonti originali, le unità, quale forma si vuole riprodurre, gli attributi irrinunciabili e le tolleranze. Distinguere le dimensioni dell'oggetto originale dalla scala di stampa richiesta. Se due soluzioni compatibili con gli stessi dati differiscono in una quota o in un tratto decisivo, chiedere la misura o la vista che le distingue.
2. **Modello fedele.** Conservare per parte la provenienza della forma. Segnare ciò che è misurato, vincolato da più immagini, visibile in una sola o ipotizzato. Tenere separate le geometrie alternative dove i dati sono ambigui. Il retro generato da un fronte resta una ricostruzione ipotetica anche dopo cento render coerenti.
3. **Copia per la stampa.** Salvare separatamente posa, tagli, rinforzi, compensazioni e incastri. Confrontare la copia con il modello fedele nella stessa scala e negli stessi assi. Se il processo cambia un tratto distintivo, valutare orientamento, scomposizione o scala prima di deformarlo. Ogni modifica visibile richiede approvazione.

### A · Da una descrizione

| Richiesta | Come costruire la forma | Prova decisiva |
| --- | --- | --- |
| Parte funzionale | Tradurre il testo in superfici di riferimento, quote, giochi, carichi attesi e movimenti. Generare schizzi vincolati e solidi parametrici. Conservare sorgente e STEP. | Rimisurare il solido esportato e provare l'accoppiamento agli estremi delle tolleranze. Stampare prima la sola interfaccia a scala reale. |
| Design o oggetto ibrido | Disegnare sezioni maestre, curve guida, spessori e ingombri proibiti. Usare rivoluzioni, sezioni raccordate o percorsi per i volumi controllabili. Aggiungere solo l'ornato nelle zone libere. | Verificare sezioni, continuità dei riflessi, stabilità e interferenze. Una modifica del decoro deve lasciare invariati attacchi e quote. |
| Scultura originale | Usare `u1 concept` e far scegliere il riferimento. Abbozzare volumi, posa e vuoti in 3D. Fissare il fronte e far approvare profilo e retro dai render dello **stesso** volume prima dei dettagli. | Confrontare silhouette e linee caratteristiche da prospettive diverse. Una volta approvata la forma, trattarla come riferimento per le modifiche successive. |

### B · Da foto o disegni

**Pezzi meccanici.** Recuperare prima eventuali quote o vettori. Rettificare il piano del disegno con riferimenti noti, separando le superfici a quote diverse. Per un ingranaggio stimare centro e numero di denti dalla periodicità angolare. Sovrapporre i settori per stimare il fianco comune e conservare gli scarti dente per dente. Provare il profilo ad evolvente solo se spiega i dati. Un disegno libero può richiedere la curva originale. Per un ricambio cercare conferme indipendenti di modulo, angolo di pressione, correzione di profilo, spessore, foro, cava ed eventuale elica. Un diametro esterno da solo lascia più soluzioni. Verificare anche la ruota compagna, l'interasse, il gioco e un giro completo. [Esempi di geometria e accoppiamento](https://github.com/GarryBGoode/py_gearworks) · [KHK sulla correzione di profilo](https://khkgears.net/new/gear_knowledge/gear-nomenclature/intermeshing-pitch-circle.html).

**Sculture e volti.** Scegliere il percorso in base alle informazioni disponibili.

- **Oggetto accessibile.** Dare precedenza alla scansione con riferimento metrico o a fotografie sovrapposte, radenti e dall'alto, con luce diffusa, ottica stabile e scala nota. Mascherare lo sfondo se gira il pezzo. Su nero lucido provare polarizzazione incrociata e controllare i riflessi residui. Separare scatti di verifica prima di ricostruire. [COLMAP 4.2.1](https://github.com/colmap/colmap/releases/tag/4.2.1) richiede [sovrapposizione sufficiente](https://colmap.github.io/tutorial.html) per ricostruire dai punti comuni.
- **Poche viste.** Annotare maschere, curve, punti riconoscibili e occlusioni negli originali. Stimare le camere con più inizializzazioni, per esempio da base circolare, asse e punti comuni. [MapAnything Apache](https://huggingface.co/facebook/map-anything-apache) è un candidato per inizializzare le pose. Verificare la riproiezione anche su punti esclusi dal calcolo. Scartare la calibrazione se risultati ugualmente plausibili spostano i tratti decisivi. Senza scala osservata conservare rapporti e intervalli.
- **Una sola immagine.** Bloccare la proiezione visibile. Mostrare le alternative per profondità, profilo e parti nascoste. Scegliere la prossima vista dove le alternative differiscono di più. Se manca, dichiarare quali regioni restano senza verifica.
- **Volto reale.** Richiedere espressione coerente tra gli scatti. Stimare una sola forma comune e conservare asimmetrie, profilo naso–labbra–mento, palpebre e attaccatura dei capelli. Per una scultura usare le curve effettivamente scolpite. Un modello statistico di volti umani può cancellare deviazioni intenzionali. Provare [UVFaceFusion](https://github.com/grignarder/UVFaceFusion) solo su volti umani e dopo verifica delle licenze di pesi e dipendenze, incluso [VGGT-1B](https://huggingface.co/facebook/VGGT-1B) con vincolo non commerciale.

**Come correggere una forma candidata.** Fissare una camera per scatto e una trasformazione globale per candidato. Ottimizzare prima i grandi volumi, poi le curve locali, infine i rilievi. Minimizzare separatamente, per vista e regione, le distanze fra contorni proiettati e osservati, gli errori sui punti visibili e gli scarti dalle sezioni misurate. Pesare gli scarti con l'incertezza delle annotazioni, usare una [perdita robusta](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html) per i punti anomali e limitare la deformazione nelle zone poco osservate. Tenere fuori dal calcolo alcuni punti e curve per verificarli alla fine. Una vista già usata dal generatore resta una prova di coerenza interna.

Per la **Donna nera e oro** cominciare dai quattro scatti originali. Verificare separatamente le due viste che mostrano il volto, l'occultamento del volto sul lato sinistro, le cinque farfalle con le loro inclinazioni e gli attacchi, la linea del drappo, lo chignon, i ricci e i vuoti posteriori. Una farfalla fusa alla spalla e una adiacente ai capelli possono avere centri 2D vicini e attacchi 3D diversi. Ricostruire il basamento per rivoluzione solo dopo aver verificato il profilo. Tenere distinto l'anello floreale. Le righe di stampa vanno isolate su copie di lavoro e confrontate con l'originale prima di attenuarle.

### C · Da un file 3D e una modifica descritta o disegnata

1. **Inventario su copia.** Rilevare unità, assi, corpi, istanze, materiali, trasformazioni, cavità e informazioni specifiche dello slicer. Salvare la versione intatta. Per un segno su screenshot ricostruire la camera e selezionare la prima superficie visibile. Verificare la selezione di profilo, soprattutto se la freccia attraversa più superfici.
2. **Tre zone.** Definire parte modificabile, fascia di raccordo e parte protetta. Sul CAD intervenire sulla funzione sorgente o sulle facce del solido STEP. Sulle mesh usare un operando parametrico per sedi e fori, una [deformazione locale vincolata](https://doc.cgal.org/latest/Surface_mesh_deformation/index.html) per spostare forme, un innesto per aggiungere o togliere parti. Trasferire dettagli tra mesh diverse solo dopo aver stabilito la corrispondenza tra le superfici.
3. **Verifica dopo la riesportazione.** Controllare le nuove quote e confrontare il resto nello stesso sistema di riferimento. Se la topologia è invariata, confrontare i vertici protetti. Se cambia, misurare la [distanza tra superfici](https://doc.cgal.org/latest/Polygon_mesh_processing/group__PMP__distance__grp.html) in entrambe le direzioni, riportando massimo e percentile 95 per zona, metodo e tolleranza. Distinguere il massimo campionato da un limite garantito. Verificare anche fori, intersezioni e raccordi. Per 3MF/GLB controllare gerarchie e attributi. Se la topologia cambia, rivalidare pittura, cuciture e supporti. Una conversione in STL perde queste informazioni.

### Esperimenti da fare in ordine

| Prova proposta | Variabile da isolare | Condizione per proseguire |
| --- | --- | --- |
| 1. Geometria nota | Renderizzare una ruota dentata CAD e una scultura di cui si possiede la mesh. Tenere nascosti i sorgenti al ricostruttore. Confrontare pose note e pose stimate sulle stesse immagini. | Recuperare quote, superfici e viste escluse entro le tolleranze concordate. Il test misura la procedura su forme note. |
| 2. Foto reali | Fissare le camere e confrontare Rodin da foto, Rodin da clay e Pixal3D multivista dalle foto. Confrontare gli stessi ritagli e le stesse occlusioni. | Nessun tratto essenziale respinto dall'utente. Documentare ciò che rimane indeterminato. Confrontare a parte l'effetto del cambio di modello e quello del cambio di input. |
| 3. Rifinitura selettiva | Sulla stessa base confrontare nessuna correzione, correzione geometrica locale e dettaglio da Direct3D. In prove separate variare risoluzione, immagine guida o intensità. | Il dettaglio migliora nella zona prevista senza spostare i tratti approvati o modificare le altre viste. In caso contrario conservare la base. |
| 4. Modifiche controllate | Cambiare il foro lasciando intatta la dentatura. Rinforzare un attacco lasciando intatto il viso. | Rispettare la quota richiesta, la tolleranza esterna e i dati dell'assieme anche dopo aver riaperto il file. |
| 5. Oggetto fisico | Verificare tutte le sette viste, `u1 dfam` per corpo, percorsi effettivi e supporti. Stampare, se approvato, un campione a scala finale e nello stesso orientamento, poi l'intero pezzo. | Misurare il pezzo funzionale o confrontare la scultura stampata dalle pose originali. Finché questa prova manca, il risultato fisico resta aperto. |

Conservare per ogni prova versione, pesi, parametri, input, camere, maschere, zone incerte e motivi di scarto. Presentare i confronti senza il nome del motore. Un buon punteggio medio non compensa un difetto decisivo. L'approvazione estetica, la verifica geometrica e la prova fisica sono tre esiti indipendenti.

---

## 1. Obiettivo Finale (3 Assi di Eccellenza)

Trovare e rendere replicabili (via CLI `u1`, script, software locali e/o architetture ibride opt-in) le migliori pipeline possibili per produrre modelli 3D realmente stampabili in FDM a partire da:

1. **Descrizioni & brainstorming → 3D stampabile grandioso**
   - Sfruttare la capacità dei modelli frontier di produrre ragionamenti matematici/geometrici rigorosi, codice parametrico e render 2D di altissima qualità per ottenere **oggetti fisici eccezionali** (componenti meccanici/funzionali, oggetti di design, sculture complesse, insiemi ibridi CAD + organico).
2. **Immagini (foto reali o render 2D) → 3D fedele `10/10`**
   - Superare il tetto dei generatori 3D one-shot locali (`≤ 6,5/10` su ritratti/busti hero nei test finora svolti) tramite pre-processing scientifico, multi-view geometricamente rigoroso, normal bridging, raffinazione composita multi-stadio e/o architetture ibride locale + cloud.
3. **Modifiche a file 3D esistenti (`STL`, `OBJ`, `3MF`, `GLB`, CAD) da descrizioni o immagini esplicative**
   - Andare oltre le operazioni base di `u1 mesh` (repair/scale/cut/boolean/split/solidify): edit chirurgici localizzati, sostituzione di parti con geometrie procedurali esatte, fusione/innesto (`Crop & Graft`), frequency-split blending e rifinitura scriptata con verifica visiva prima/dopo.

---

## 2. Mandato Operativo per l'Agente (Mente Libera, Metodo Rigoroso)

1. **Research-First & Docs-First (mai affidarsi solo al training set):**
   - Modelli 3D open-weights, checkpoint quantizzati, `trellis.cpp`, `Pixal3D`, `Direct3D-V3`, `Hi3DGen`, estrattori di normali/depth, ricostruzione neurale (`2DGS`/`NeuS2`), librerie CUDA/PyTorch, API Blender `bpy`, slicer e servizi cloud evolvono più velocemente di qualsiasi training cutoff.
   - **Prima di proporre, implementare o scartare una tecnologia o un parametro, consulta sempre documentazione ufficiale, repository upstream, release notes e paper aggiornati.**
   - Verifica sempre **3 vincoli reali** prima di installare o eseguire: (a) **licenza territoriale UE** *(nota: Hunyuan3D 2.0/2.1 esclude l'UE)*, (b) **VRAM e compatibilità reale sulla macchina** (`u1 doctor`), (c) **consenso esplicito dell'utente** prima di download pesanti, installazioni di nuovi software o chiamate cloud a pagamento.
2. **Math-First & Geometry-First:**
   - La matematica e la geometria sono il superpotere degli LLM avanzati — non limitarti a lanciare un generatore neurale come scatola chiusa.
   - Tratta il PC come un laboratorio completo: GPU dedicata (`RTX 3090 24 GB`, CUDA), Python, `OpenSCAD`, `build123d`, `manifold3d`, `Snapmaker Orca`, più qualsiasi strumento utile approvato dall'utente (es. `Blender` headless `bpy`, PyTorch, `nvdiffrast`, solver di ottimizzazione geometrica).
   - Dove una forma è analitica, simmetrica, tornita, meccanica o sottile (es. basamenti, filetti, incastri, cornici, ali sottili), la geometria procedurale/matematica batte qualunque rete voxel.
3. **Qualità Grandiosa prima della Velocità:**
   - Non tagliare risoluzione, step, viste o stadi di raffinazione per risparmiare minuti. Una pipeline da 30–90 minuti che arriva a `9,5–10/10` vale infinitamente più di una generazione da 3 minuti a `6/10`.
4. **Onestà Visiva e Controlli Deterministici:**
   - Mai valutare alta una mesh basandosi solo su `watertight: true` o sulla levigatezza superficiale.
   - Giudica sempre **tutte e 7 le viste** (`iso`, `front`, `right`, `rear`, `left`, `top`, `bottom`) fianco a fianco con i riferimenti, verifica `u1 dfam` (`bed_contact_area_mm2`, `min_wall_mm`, `watertight`, `fits_safe_bed`), e controlla lo slicing reale (`u1 slice` + `u1 check-gcode`).

---

## 3. Laboratorio Verificato (Base Disponibile sul PC di Test)

Esegui sempre `python scripts/u1 doctor` all'inizio sessione per leggere lo stato live della macchina corrente. Configurazione già collaudata sul nodo GPU di riferimento:

| Risorsa | Stato verificato | Note operative |
| --- | --- | --- |
| **GPU & CUDA** | `RTX 3090 24 GB VRAM` · Driver `610.88` · CUDA Toolkit `13.5` (`nvcc`) | Spazio sufficiente per `1536`, PyTorch nativo e kernel CUDA custom (`SM 86`) |
| **Motori AI 3D locali (`trellis-cli` `6b9d57fb`)** | `TRELLIS.2` (SV + MV `--view PATH:AZ:EL`), `Pixal3D` (`1024`/`1536`, `--fov`), `Direct3D-V3` (`1024`, pure & `--coarse-mesh`), `BiRefNet --bg-only` | `post-replay.exe` per QEM GPU via OBJ; tetto `ggml` `--d3d-max-tokens < 65535` (non presente in PyTorch nativo) |
| **CAD & Mesh CPU (`u1`)** | `OpenSCAD`, `build123d`, `trimesh`, `manifold3d`, `u1 mesh solidify --level-tilt`, `u1 preview`, `u1 dfam`, `u1 handoff` | Controlli deterministici e solidificazione lossless già integrati nella CLI |
| **Slicer & Verifica G-code** | `Snapmaker Orca 2.4.2` + profili flattened U1 + `u1 slice` + `u1 check-gcode` + `u1 compare-slices` | Riproducibilità `.3mf` verificata su Snapmaker U1 |
| **Strumenti espandibili (su consenso)** | `Blender` headless (`bpy`), ambiente PyTorch/CUDA (`nvdiffrast`, `StableNormal`, `Hi3DGen`, `2DGS`/`NeuS2`, ecc.), API cloud opt-in (`Rodin` / `fal-meshy` / altri) | Da installare/attivare solo dopo verifica su docs ufficiali e consenso esplicito |

---

## 4. Fatti Verificati sul Campo (Benchmark `donna_nera_oro`)

### Asset di riferimento tracciati in questo branch (subito pronti dopo `git pull`)

| Asset | Percorso | Contenuto |
| --- | --- | --- |
| **Tavola comparativa foto reali** | [`CONFRONTO_ORIG_LOCALE_VS_RODIN.png`](../models/donna_nera_oro/CONFRONTO_ORIG_LOCALE_VS_RODIN.png) | Foto originali vs `Rodin MCP (10/10)` vs `Pixal3D 1536 FLAT` vs `TRELLIS.2 MV4 1024` vs `MV4 → Direct3D-V3 1024 cfg=5` |
| **Tavola comparativa render clay** | [`CONFRONTO_LOCALE_VS_RODIN.png`](../models/donna_nera_oro/CONFRONTO_LOCALE_VS_RODIN.png) | Ref Argilla vs `TRELLIS.2 MV3` vs `GPU InvRender v4` vs `MV4→D3DV3 1024` vs `Pixal3D 1536 F30 SOLID` vs `Rodin MV (~9/10)` vs `Rodin Orig MCP (10/10)` |
| **4 foto reali originali (Nero & Oro)** | [`models/donna_nera_oro/input_orig/`](../models/donna_nera_oro/input_orig/) | `v1` (`0°`), `02_retro` (`~72–75°` destra!), `01_lato` (`180°` retro!), `03_profilo` (`~265°` sinistra), tutte `EL ≈ +12°` |
| **8 viste clay 360°** | [`input_clean/`](../models/donna_nera_oro/input_clean/) · [`input_butterflies/`](../models/donna_nera_oro/input_butterflies/) | Set pulito e set con 5 farfalle (`front`, `right`, `back`, `left`) |
| **Target cloud di riferimento** | [`rodin_orig_mcp/`](../models/donna_nera_oro/rodin_orig_mcp/) · [`rodin_mv/`](../models/donna_nera_oro/rodin_mv/) | `part.3mf` (150 mm watertight) + 7 preview PNG di riferimento (`10/10` e `~9/10`) |
| **Diario completo esperimenti** | [`PIANO_DONNA_NERA_ORO.md`](../models/donna_nera_oro/PIANO_DONNA_NERA_ORO.md) | Registro integrale Sessioni 1–3, metriche, errori passati e bug già risolti |

### Verifica locale del 23 dicembre 2026

Lettura delle due tavole, dei quattro scatti e delle elaborazioni. Nuove anteprime CPU in sette viste con `u1 preview` e controllo `u1 dfam` sui due **`part.stl` locali** da 150 mm, profilo Snapmaker U1, ugello 0,4 mm. Le misure si riferiscono a questi STL. I progetti 3MF e i percorsi dello slicer richiedono verifiche distinte.

| Ingresso Rodin | Dimensioni X × Y × Z (mm) | Appoggio (mm²) | Spessore minimo campionato (mm) | Punto segnalato XYZ (mm) |
| --- | --- | ---: | ---: | --- |
| Foto originali, `rodin_orig_mcp` | 98,455 × 71,194 × 150 | 2.073,72 | 0,590 | −42,797 / 8,589 / 77,453 |
| Immagini grigie, `rodin_mv` | 97,222 × 82,604 × 150 | 2.173,16 | 0,329 | 37,345 / −14,375 / 76,912 |

Entrambi i modelli sono chiusi, entrano nel volume sicuro e presentano sbalzi. Entrambi falliscono il controllo `thin_wall` rispetto a 0,8 mm. Verificare sezioni e percorsi nelle zone segnalate prima di proporre rinforzi. Le due profondità d'ingombro differiscono di 11,410 mm negli assi salvati. Per attribuire lo scarto alla forma occorre registrare i modelli sullo stesso riferimento. La misura del soggetto reale resta sconosciuta.

Nel [fronte grigio](../models/donna_nera_oro/input_butterflies/front.jpg) è già visibile un orecchio appuntito che lo [scatto originale](../models/donna_nera_oro/input_orig/scultura_donna_nera_oro_v1.jpg) non documenta. Sul lato sinistro i capelli nascondono il volto nella foto, mentre il grigio ne espone il profilo. Le anteprime mostrano anche ricci posteriori più corti e una fascia di tessuto più ampia nella versione da grigio. Prima di attribuire le differenze al generatore, verificare le proiezioni nelle stesse pose.

Dai [punti manuali](../models/donna_nera_oro/riferimenti.json) del fronte, la distanza fra centro delle labbra e farfalla accanto al mento divisa per l'altezza inquadrata del soggetto vale `hypot(89,125)/(1426−164) = 12,16%` nella foto e `hypot(149,153)/(984−57) = 23,04%` nel grigio. È una differenza 2D tra **due ingressi**, sensibile a posa, prospettiva e annotazione. Non quantifica l'errore dello STL. Il controllo con `u1 compare-views` conferma che i quattro originali sono 1200 × 1600 senza focale EXIF utilizzabile. Gli angoli del diario e le rotazioni iniziali del visualizzatore sono stime.

### Osservazioni delle sessioni 1–3 e cause ancora da isolare

1. **Separazione delle frequenze:** su `Rodin Orig MCP` la pelle (viso, collo, petto) è liscia come porcellana mentre nello stesso istante palpebre, labbra, ciocche e modanature tornite del basamento sono incise a lama. I test locali mostrano il compromesso opposto: `TRELLIS.2 MV4` resta morbido/gommoso su tutto, mentre `MV4 → Direct3D-V3` recupera le 5 farfalle e incide i capelli ma sporca guance/pelle con ondulazioni e irrigidisce i lineamenti.
2. **Anatomia.** Il risultato Rodin è stato preferito sul volto. Le sole tavole non isolano l'effetto di addestramento, parametri, quantizzazione, numero di viste e preparazione delle immagini.
3. **Pose.** L'attuale [costruttore dei comandi locali](../src/u1tools/trellis.py) assegna alle viste aggiuntive `index * 90`. Una posa assegnata male è una possibile causa della deriva. La [variante ufficiale Pixal3D multivista](https://github.com/TencentARC/Pixal3D#usage) accetta invece trasformazioni per scatto. La sensibilità all'errore di posa va misurata a parità di immagini.
4. **Errori di configurazione e input grezzi nei primi test:**
   - `Pixal3D` è stato provato **solo a 1 foto** (fronte molto pulito vicino a Rodin, ma chignon/retro allucinati).
   - `Direct3D-V3` è rimasto fermo a **`1024` con `cfg=5.0`** (che tende a "friggere" la pelle generando micro-rughe) senza spingere lo stadio `1536`, e sulle foto reali ha **scolpito letteralmente in 3D le righe dei layer FDM** presenti nell'originale non de-righato.
   - `TRELLIS.2` e `Pixal3D` hanno girato ai default veloci (`12` step, `blend-temp 2.0`).
5. **Risoluzione dispersa e limiti dei voxel su parti sottili/tornite:** dedicare un'unica griglia voxel a tutto il busto lascia troppi pochi voxel su palpebre/labbra e degrada sia il basamento circolare tornito sia le farfalle sottili.

---

## 5. Frontiere Aperte & Ipotesi di Ricerca *(NON prescrittive — verificare su docs ufficiali)*

> **Separazione realtà vs ipotesi (ProjectLearns):** tutte le piste qui sotto sono **ipotesi di lavoro aperte**, raccolte dal confronto tecnico dopo le Sessioni 1–3. **Nessun nome di checkpoint, versione o flag citato qui va dato per scontato:** va prima verificato su repository/documentazione ufficiale aggiornata, e l'agente è completamente libero di proporre architetture migliori.

### A. Cosa permettono oggi le fonti ufficiali · 23 dicembre 2026

**Pixal3D multivista.** Da settembre 2026 il [progetto ufficiale](https://github.com/TencentARC/Pixal3D) pubblica `inference_mv.py` e [pesi multivista separati](https://huggingface.co/TencentARC/Pixal3D/blob/main/pipeline_mv.json) indicati MIT. Verificare anche le condizioni di [DINOv3](https://github.com/facebookresearch/dinov3/blob/main/LICENSE.md) e degli altri componenti. Il [port C++](https://github.com/pwilkin/trellis.cpp/blob/main/docs/pixal3d/README.md) e `u1` qui esaminati limitano Pixal3D a una foto. Serve un'integrazione dedicata. Il supporto 1024/1536 e la modalità a memoria ridotta non garantiscono la riuscita su RTX 3090.

Per l'adattatore proposto salvare la trasformazione camera→mondo per scatto, con assi Blender/NeRF, prima vista frontale canonica e angolo orizzontale in radianti. Conservare la trasformazione inversa per tornare alla verticale fisica. Il [caricatore](https://github.com/TencentARC/Pixal3D/blob/master/inference_mv.py) ridimensiona ogni vista a un quadrato e la [proiezione](https://github.com/TencentARC/Pixal3D/blob/master/pixal3d/trainers/flow_matching/mixins/image_conditioned_proj.py) assume il centro ottico al centro. Fornire direttamente 1200 × 1600 dilaterebbe le proporzioni orizzontali di un fattore 4/3. Con pixel quadrati e centro ottico centrato, aggiungere 200 px per lato, aggiornare il campo visivo a `2 atan(1600 / (2 fx))` per focale `fx` in pixel originali e verificare la riproiezione. In generale rettificare la distorsione e registrare ritaglio, scala e traslazione con `K' = A K`. Provare questo passaggio su forme note prima del busto.

**Direct3D-V3 1.1.** Il [README](https://github.com/DreamTechAI/Direct3D-V3) e il [codice di inferenza](https://github.com/DreamTechAI/Direct3D-V3/blob/main/infer.py) documentano una mesh allineata con una singola immagine guida. Con `--coarse-mesh` si saltano VecShape e Qwen. La cascata standard parte da 512. Il codice offre `--checkpoint` per uno stadio isolato e controlli per risoluzione. Non risulta un flag `start_from=1024` in questa CLI. Provare lo stadio 1536 da solo contro la cascata solo se il checkpoint è compatibile. Partire dai valori documentati di 15 passi e CFG 4, poi variare un fattore per volta. Trattare il risultato come sorgente di dettagli da verificare sulle foto. I [pesi 1.1](https://huggingface.co/wushuang98/Direct3D-V3-1.1/tree/main) sono indicati MIT. La licenza della preparazione automatica con Qwen è distinta. [Lotus-2](https://github.com/EnVision-Research/Lotus-2) indica almeno 40 GB di memoria GPU, oltre i 24 GB del nodo di riferimento.

**CAD, mesh e slicing.** In questa sessione il PC ha build123d 0.14.0 e Manifold 4.0.0. [build123d 0.15.0](https://github.com/build123d/build123d/releases/tag/v0.15.0) cambia il collegamento a Open CASCADE. Riprovare importazione, esportazione [STEP](https://build123d.readthedocs.io/en/stable/reference/import_export.html) e tolleranze prima di migrare. [Manifold 4](https://github.com/elalish/manifold/blob/master/docs/migrating.md) richiede attenzione alla provenienza delle facce e alla precisione. [Snapmaker Orca 2.4.3](https://github.com/Snapmaker/OrcaSlicer/releases/tag/v2.4.3) corregge anche i cambi utensile. Conservare 2.4.2 per riprodurre le prove precedenti e confrontare le due versioni sullo stesso progetto prima di cambiare riferimento.

Il controllo locale del 23 dicembre rileva CAD e mesh disponibili, GPU NVIDIA e slicer non rilevati. Le due simulazioni di installazione TRELLIS.2 segnalano il blocco GPU e, per la compilazione multivista, l'assenza degli strumenti C++/CUDA necessari. Nessuna installazione o inferenza effettuata. Il nodo RTX 3090 della sezione 3 resta un ambiente di prova separato.

### B. 4 Potenziamenti Architetturali Compositi (da "One-Shot" a "Regia Multi-Stadio")

| Limite osservato | Ipotesi da isolare | Esperimento proposto |
| --- | --- | --- |
| **Pelle rugosa / zigomi sporchi** | Stesso peso di ottimizzazione/dettaglio su pelle e capelli; `cfg` troppo alto | **Separazione delle frequenze con maschere semantiche:** segmentare zone lisce (`pelle/collo/petto`) vs alta frequenza (`capelli/foglie/farfalle`), proiettare la maschera sui vertici e combinare $M_{\text{out}} = M_{\text{smooth}} + w(v)\cdot(M_{\text{detail}} - \operatorname{Smooth}(M_{\text{detail}}))$ (peso `0.1–0.2` su pelle, `1.0` su dettagli) — oppure regolarizzazione Laplaciana/Taubin spazialmente variabile per vertice dentro GPU InvRender. |
| **Profilo del naso poco definito** | Errore di posa, viste incoerenti o ricampionamento a 512 | Confrontare prima una posa corretta con una intenzionalmente errata su un soggetto noto. Poi provare una correzione locale da normali e profondità. Scartare ogni ritocco che peggiori il profilo nelle foto di controllo. |
| **Palpebre e labbra meno incise di Rodin** | Troppi pochi voxel dedicati al solo viso nel volume globale | **Crop & Graft (ROI ad alta risoluzione):** ritagliare il solo volto/testa, dedicare l'intera griglia `1024–1536³` solo a quel volume, riallineare con ICP e fondere localmente sul busto con blending morbido su collo/attaccatura. |
| **Basamento irregolare o farfalle fuse male** | Risoluzione insufficiente o attacchi nascosti | Adattare una superficie di rivoluzione alle sezioni osservate. Verificare le ali come parti separate con sagoma, posizione e attacchi propri. Misurare gli spessori e valutare eventuali rinforzi solo nella copia destinata alla stampa. |

- **Ruolo dell'Agente VLM — "Regista", non "scultore col pennello":** delegare a un VLM il movimento manuale dei pennelli in Blender su 1–4M di triangoli *(approcci stile ViSculpt)* ha senso al più per correzioni macro, ma non ha la precisione motoria per lisciare uno zigomo senza deformare una palpebra. L'agente rende al massimo come **Regista**: confronta i render contro i riferimenti, classifica ogni difetto e orchestra il modulo matematico/AI/procedurale corretto in loop chiuso.

### C. Il Ponte "Da Descrizione / Render 2D Pazzeschi → 3D Stampabile Pazzesco"

Domanda aperta centrale per Astra: **come trasformare la straordinaria capacità dei modelli frontier di generare render 2D perfetti e codice matematico rigoroso in oggetti 3D stampabili di pari livello?**
- *Pista 1 — Regia 2D controllata geometricamente:* generare viste **rigorosamente ortografiche/calibrate a passi fissi** (`4` viste a `90°` oppure `12–24` viste orbitali + anello superiore) in clay neutro opaco senza ombre dure né riflessi, accompagnate da normal/depth map coerenti → ricostruzione 3D (motori multiview, `2DGS`/`NeuS2`/`GeoNeuS` o loop `3D→2D→3D`).
- *Pista 2 — Architettura nativa CAD / Matematica + Organico:* progettare l'ossatura strutturale, le tolleranze meccaniche, le superfici analitiche e gli incastri in codice puro (`build123d` / `OpenSCAD` / `Blender bpy` / SDF / NURBS) e innestare solo dove serve moduli scultorei ad alta frequenza.
- *Pista 3 — Confronto con il cloud.* Riutilizzare i modelli già disponibili. Per nuove prove verificare [versione, modalità e limiti di Rodin](https://docs.hyper3d.ai/en/api-specification/rodin-gen2-5), prezzo e trattamento dei dati. Richiedere il consenso esplicito per le immagini da inviare e per la spesa di ogni singola generazione. Verificare gli stessi particolari sulle foto originali anche quando il risultato è gradevole.

### D. Asse "Modifiche Chirurgiche a File 3D Esistenti (da Testo o Immagini Esplicative)"

Definire e prototipare una pipeline robusta per modificare mesh o CAD esistenti:
1. **Ispezione & mappatura:** `u1 mesh inspect` + `u1 preview` (7 viste) + overlay rispetto alle immagini esplicative dell'utente.
2. **Scelta del bisturi matematico giusto:**
   - Modifica dimensionale/funzionale (fori, sedi, basi, supporti, raccordi, scritte) → operando CAD parametrico (`build123d`/`OpenSCAD`) nello stesso sistema di coordinate + booleana `manifold3d`.
   - Sostituzione/aggiunta di dettagli localizzati su mesh organiche → **Crop & Graft**, maschere semantiche, `Blender bpy` headless (modificatori booleani/remesh locale/proiezione/displacement da heightmap) o frequency-split blending.
3. **Verifica obbligatoria prima/dopo:** render comparativo allineato sulla stessa camera (*overlay diff*), controllo preservazione zone non richieste (zero degrado collaterale) e `u1 dfam` verde.

---

## 6. Protocollo di Sperimentazione & Regole di Promozione su `main`

1. **Un'ipotesi chiara per esperimento:** salva ogni prova in una directory dedicata (ignorata da Git sotto `models/<caso>/run_*`), annota i parametri esatti, il link alla doc ufficiale verificata, tempi, metriche `dfam` e giudizio visivo onesto sulle 7 viste.
2. **Aggiorna il sapere man mano (ProjectLearns):** ogni scoperta verificata o vicolo cieco confermato va registrato qui (se generale) o nel caso studio di appartenenza; solo le regole durevoli che cambiano il modo di lavorare futuro vanno promosse in forma breve in [`AGENTS.md`](../AGENTS.md) e [`docs/KNOWLEDGE.md`](KNOWLEDGE.md).
3. **Criterio di merge su `main`:** si fa merge verso `main` solo quando una nuova pipeline supera nettamente la baseline precedente su prove reali, è incapsulata in codice/skill testati (`pytest` verde) e approvata dall'utente — mantenendo esclusi dal merge pubblico i file privati/caso-studio di `models/donna_nera_oro/` salvo diversa indicazione esplicita.
