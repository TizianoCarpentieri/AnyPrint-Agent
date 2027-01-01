---
name: slicing-orca
description: Use when the user asks to slice, flatten slicer profiles, estimate print time/filament, validate G-code safety, or prepare files for Level 1/2 automated printing. Never write G-code by hand. Slash: /slicing-orca
---

# Slicing CLI & G-code Validation (Livello 1 / 2)

Default di progetto (Livello 0): **apri `part.3mf` nello slicer GUI**. Questa skill entra in gioco quando l’utente vuole stime di tempo/materiale o preparare un file `.gcode` pronto per l'upload (Livello 1/2). Verifica prima con `python scripts/u1 route <caso> --need-slice`: se manca lo slicer (~200 MB) o mancano i profili appiattiti, informa l'utente e attendi conferma prima di installare o eseguire `u1 profiles sync`.

## Passo 1 — Profili flattened automatici (per la stampante attiva)

Prima di sincronizzare o affettare, conferma la stampante attiva con `python scripts/u1 profile show` (chiave, ugello, slicer, materiale). I JSON di Orca / Snapmaker Orca / Bambu Studio con `"inherits"` falliscono silenziosamente in CLI. `u1 profiles sync` applica **identità macchina e diametro ugello (verificati anche dopo risoluzione dell'ereditarietà `inherits` e incrociando nome profilo vs JSON `nozzle_diameter`) come vincoli fisici obbligatori** — anche quando si passano `--machine`, `--process` o `--filament`, che servono solo a risolvere ambiguità tra candidati compatibili (se hai cambiato ugello fisico, aggiorna prima il profilo con `u1 profile set --nozzle <mm>`). La sincronizzazione è **transazionale**: in caso di errore su uno qualunque dei tre profili o in fase di salvataggio, l'intera configurazione valida precedente (`machine.json`, `process.json`, `filament_default.json`, `manifest.json` e `.u1/profile.json`) resta intatta. In caso di ambiguità il CLI restituisce `needs_confirmation: true` con la lista dei candidati:

```bash
python scripts/u1 profiles list
python scripts/u1 profiles sync
# Se ci sono più candidati o profili personalizzati, conferma con l'utente e passa i nomi esatti:
python scripts/u1 profiles sync --machine "<macchina>" --process "<processo>" --filament "<filamento>"
# Oppure appiattisci manualmente un singolo JSON:
python scripts/u1 profiles flatten path/to/profile.json -o profiles/local/out.json
```

I profili delle stampanti nominate vengono salvati in cartelle isolate (`profiles/local/printers/<key>/`). `u1 slice` **rifiuta via codice** qualsiasi profilo JSON che contiene ancora `"inherits"`. `u1 profiles flatten` e `u1 profiles sync` normalizzano automaticamente anche eventuali valori `"from"` vendor non standard (es. `"Snapmaker"` nei profili filamento speciali) a `"system"` per compatibilità con i CLI slicer.

## Passo 2 — Slice + Validazione automatica + Override per varianti

```bash
# Usa automaticamente i profili salvati in .u1/profile.json:
python scripts/u1 slice models/<nome>/part.3mf -d models/<nome>/slice

# Con override puliti per una variante (non modifica i profili in profiles/local/):
python scripts/u1 slice models/<nome>/part.3mf -d models/<nome>/slice_safe \
  --set layer_height=0.16 --set wall_loops=3 --set sparse_infill_density=10% \
  --set enable_support=1 --set support_type=tree(auto) --set support_style=organic

# Progetto .3mf autosufficiente (AMS/MMU/Color Mixing/VLH già incorporati in project_settings.config):
python scripts/u1 slice models/<nome>/progetto.3mf -d models/<nome>/slice --use-project-settings

# Oppure multi-filamento esplicito:
python scripts/u1 slice models/<nome>/part.3mf -d models/<nome>/slice \
  --machine profiles/local/.../machine.json \
  --process profiles/local/.../process.json \
  --filament profiles/local/.../pla_black.json \
  --filament profiles/local/.../pla_white.json
```

Cosa fa `u1 slice` in automatico:
1. Verifica che tutti i profili JSON siano flattened (no `inherits`).
2. Esegue lo slicer CLI (`--slice 0`, `--export-3mf`).
3. Estrae il file `.gcode` eseguibile in `models/<nome>/slice/<stem>.gcode` (pronto per `u1 printer upload`).
4. Esegue `u1 check-gcode` verificando: temperature ≤ limiti profilo, assenza `NaN`/`inf`, numero estrusori, bounding box nel piatto, `filament_density > 0`, flavor e macro di avvio richieste (es. `PRINT_START` su U1).
5. Restituisce `summary_it` pronto da mostrare all'utente:
   > *"Tempo stimato: 48 min · Filamento: ~22.4 g PLA · Layer: 0.20 mm · Controlli sicurezza: OK"*

Per validare manualmente un `.gcode` o `.gcode.3mf` esistente:

```bash
python scripts/u1 check-gcode models/<nome>/slice/part.gcode
```

Se la validazione fallisce (`ok: false`): **non modificare mai il G-code a mano**. Correggi i profili/modello e riesegui `u1 slice`, oppure usa la GUI dello slicer.

## Ottimizzazione Slicer-Aware (Docs-first) e Proposta di 3 Varianti

Dopo l'approvazione visiva del modello `.3mf` / `.stl`, **prima di chiudere la consegna**:

1. **Identifica lo slicer e la macchina reali dell'utente** leggendo `.u1/profile.json`, la scheda macchina (`printers/<id>.md`) e le note locali `.u1/printers/<chiave>/notes.md` create da [configuring-printer](../configuring-printer/SKILL.md) (oppure chiedendo con una domanda diretta se mancano).
2. **Consulta sempre la documentazione ufficiale** (e i profili reali del sistema) per quella specifica coppia stampante/slicer prima di citare nomi di parametri, tipi di supporto, cuciture, multi-colore/AMS/MMU/Color Mixing o flag CLI. Non inventare mai nomi di impostazioni e non copiare parametri di uno slicer su un altro.
3. **Proponi sempre 3 versioni concrete a confronto** (più eventuale preset *Al Limite Meccanico* se l'utente chiede la massima qualità estetica) su **tempi**, **sicurezza/affidabilità del risultato** e **grammi di materiale**:
   - **Variante 1 — Massima Sicurezza & Dettaglio:** layer fine (es. `0,08–0,12 mm` o variabile sulle curve, scalato sul `nozzle_mm` attivo), `3` pareti, chiusura cupole pulita (disattivando il singolo perimetro sul top, usando pattern superiore concentrico ed evitando `Gap infill` frammentato sul top secondo la sintassi dello slicer attivo), supporti completi conservativi, brim se l'appoggio è ridotto, cucitura sul retro. Se l'utente punta alla qualità da esposizione, aggiungere le leve "studio" verificate dallo slicer (parete esterna di precisione, velocità/accelerazione pareti esterne ridotte, evita attraversamenti parete, rallentamento perimetri sporgenti).
   - **Variante 2 — Bilanciata *(Consigliata)*:** layer intermedio (o altezza strato variabile fine sulle sole curve/cupole e più rapida sulle pareti verticali), `2–3` pareti, riempimento efficiente (`8–10%` gyroid/lightning su pezzi decorativi), supporti puliti. Miglior equilibrio tra tempo, grammi e qualità.
   - **Variante 3 — Rapida & Risparmio Materiale:** layer più veloce (es. `0,16–0,20 mm`), `2` pareti, riempimento ridotto solo dopo verifica di tenuta dei tetti/sbalzi, supporti essenziali sicuri.
4. **Con CLI disponibile (`tiers.slicing = true`):** genera davvero tutte le varianti in cartelle distinte tramite `u1 slice ... --set KEY=VALUE` (o `--use-project-settings` sui progetti `.3mf` nativi), eseguine l'audit completo con **`u1 audit-gcode`** e confronta tempi e grammi reali con `u1 compare-slices`:
   ```bash
   python scripts/u1 slice models/<nome>/part.3mf -d models/<nome>/v1_sicura --set layer_height=0.16 --set wall_loops=3 --set sparse_infill_density=10%
   python scripts/u1 slice models/<nome>/part.3mf -d models/<nome>/v2_bilanciata --set layer_height=0.16 --set wall_loops=2 --set sparse_infill_density=8%
   python scripts/u1 slice models/<nome>/part.3mf -d models/<nome>/v3_rapida --set layer_height=0.20 --set wall_loops=2 --set sparse_infill_density=5%
   python scripts/u1 compare-slices models/<nome>/v1_sicura/*.gcode models/<nome>/v2_bilanciata/*.gcode models/<nome>/v3_rapida/*.gcode
   ```
5. **Solo GUI (Livello 0 o slicer senza CLI, es. Cura):** consegna `part.3mf` + una tabella chiara con le **3 varianti** usando i nomi esatti dei parametri della documentazione ufficiale dello slicer scelto dall'utente, così possa scegliere in 10 secondi in base a priorità di tempo, sicurezza o grammi.

## Statuine multi-pezzo: Multi-Piatto per ruolo, orientamento e supporti

Quando la stampa riguarda una statuina o scultura suddivisa in più pezzi calibrati (es. **Testa Hero**, **Corpo**, **Basamento CAD** — vedi [docs/KNOWLEDGE.md](../../docs/KNOWLEDGE.md#statuine-e-modelli-multi-pezzo-fdm-standard-cad--blender--multi-piatto)):

1. **Multi-Piatto per ruolo (non un solo piatto monolitico):** affetta ogni gruppo sul proprio piatto con profilo mirato — **Testa Hero** a layer fine (`~0,2–0,3 × nozzle_mm`) + *Scarf Joint Seam* sui colli/forme arrotondate + parete esterna di precisione, **Corpo** a layer bilanciato (`~0,4 × nozzle_mm`, `3` pareti, `10–12%` gyroid/adaptive cubic), **Base CAD** a layer rapido (`~0,5 × nozzle_mm`, `4` pareti, `25%` infill zavorrato, `0` supporti, ironing opzionale). Isola i guasti, abbatte i grammi di supporto e mantiene il volto alla massima definizione senza rallentare l'intero busto.
2. **Orientamento `0°` dritto sulla faccia piana (evitare il tilt SLA cieco):** se il pezzo poggia su una faccia di taglio piana, stampalo **verticale a `0°`**; inclinarlo di `20°–45°` (pratica da resina SLA) su FDM peggiora drasticamente l'adesione e moltiplica i contatti di supporto sul lato frontale visibile. L'inclinazione resta utile solo per miniature intere indivise senza faccia piana.
3. **Supporti ad albero e generatore pareti a layer ultra-fini:** confronta `tree_slim` e `organic` tramite `u1 slice --set` + `u1 audit-gcode` verificando `0` rami persi (`Potentially lost branch`), `0` isole sospese e la quota minima di interfacce sul lato frontale. A layer ultra-fini (`~0,2 × nozzle_mm`, es. `0,08 mm` su ugello `0,4 mm`), verifica la compatibilità del generatore pareti (`arachne` vs `classic` + thin walls) nella scheda ufficiale dello slicer/stampante attiva (`printers/<id>.md`).
4. **Interfacce di supporto in materiale dissimile (es. PLA + PETG Zero-Z):** su stampanti multi-estrusore/toolchanger, misura sempre con `u1 slice` + `u1 compare-slices` il peso effettivo della **torre di spurgo** rispetto al supporto risparmiato: su parti verticali alte (`> 100 mm`) la torre a piena altezza può sprecare molta più plastica dell'interfaccia stessa; riservale a sbalzi orizzontali critici o parti basse/compatte.

## Confrontare le varianti dopo lo slicing

Per una sfera decorativa verifica la superficie visibile, l'appoggio e la chiusura della calotta. A parità di diametro, stampante, materiale e finitura, confronta il 5% e il 10% di riempimento. Valuta il guscio allo 0% solo se ogni nuovo strato può appoggiarsi a quello precedente o formare un ponte affidabile. Un'altra prova possibile usa due semisfere cave appoggiate sul bordo. Verifica la giunzione e includi entrambe le metà nel confronto.

Salva le alternative in cartelle distinte. Usa esportazioni complete di un solo piatto per variante. `compare-slices` legge soltanto file già generati dallo slicer, anche `.gcode.3mf`. Esegue i controlli di `check-gcode` sul profilo attivo. Non cambia livelli di autonomia e non invia file.

```bash
python scripts/u1 compare-slices prova5/part.gcode prova10/part.gcode guscio/part.gcode
```

Il primo confronto mostra le stime dello slicer in secondi e grammi. Metti per prima la variante di riferimento. Se i dati sono completi e i controlli superati, `delta_vs_first` indica le differenze rispetto a quella variante. Valori negativi indicano un risparmio. Esamina i percorsi strato per strato, le cicatrici dei supporti e i cambi di colore. Chiedi quali versioni rispettano la qualità desiderata. Se l'utente approva visivamente le prime due, ripeti il confronto indicando quei due file con `--approved`.

```bash
python scripts/u1 compare-slices prova5/part.gcode prova10/part.gcode guscio/part.gcode --approved prova5/part.gcode --approved prova10/part.gcode
```

In `candidates`, leggi le cause di esclusione in `excluded`. Un file con controlli falliti, senza estrusione rilevata o senza entrambe le stime positive è escluso anche se approvato. Se un controllo fallisce, il comando restituisce un codice di errore. Correggi la variante prima di riutilizzarla.

Tra le opzioni ammesse, `frontier` scarta una variante se un'altra è più veloce senza consumare di più oppure più leggera senza impiegare più tempo. Se resta una sola opzione, `recommendation` ne riporta il percorso. In caso di parità o compromesso mostra all'utente le differenze in minuti e grammi senza scegliere al suo posto. Le stime valgono per i file esaminati. Il consenso alla qualità non autorizza l'avvio di una stampa.

## Audit forense obbligatorio (`u1 audit-gcode`) + Consegna pulita

**Non considerare mai un `.3mf` pronto alla consegna o alla pubblicazione basandoti solo su `u1 check-gcode: ok` o sulla sola anteprima mesh.** Prima di chiudere:

1. **Slicing diretto del `.3mf` finale senza override esterni:** per progetti `.3mf` che incorporano `project_settings.config`, verifica con `python scripts/u1 slice finale.3mf -d audit_dir --use-project-settings`.
2. **Audit forense deterministico strato per strato:**
   ```bash
   python scripts/u1 audit-gcode audit_dir/plate_1.gcode \
     --project-3mf finale.3mf --log audit_dir/orca.log \
     --max-volumetric-flow 12 \
     --board audit_dir/forensic_board.png \
     --macro-box 138,172,99,112,0,6 --macro-out audit_dir/macro_detail.png
   ```
   Controlla sempre:
   - **`0` oggetti duplicati/sovrapposti** nel `.3mf` (`build_items == 1` per singolo pezzo — prima verifica da fare se tempi/grammi sembrano raddoppiati);
   - **`0` isole sospese** (`floating_islands_count == 0`) e **`0` isole pendenti ad alto effetto leva senza vera `Support interface`** (`pendant_island_missing_interface` smaschera rami cavi con `0 mm²` d'interfaccia sotto punte lunghe — in quel caso passare a supporti `organic` a 2 pareti su layer fisso o `normal(auto) snug` su VLH, con Z-hop verticale `Normal Lift`);
   - **`first_layer_audit` e `volumetric_flow_audit` puliti:** 1° layer `~0,5 × nozzle_mm` lento su pezzi alti con poca area d'appoggio, ventole spente sui primi `2–3` layer, ventola ausiliaria laterale moderata (`M106 P2`), e picco reale di portata volumetrica (`mm³/s`, incluso ramming sulla torre) compatibile con le bobine fisiche reali (Matte/standard vs High-Speed);
   - **`0` layer vuoti**, **`0` collisioni con la torre** (`min_tower_clearance_mm >= 1 mm`), **`0` avvisi critici nel log** (`lost branch`, conflitti percorso) e **`0` blocchi `< 0,2 × nozzle_mm`** (`sub_min_layer_blocks == 0`);
   - **Rapporto supporti/modello** equilibrato, **Layer 1** coerente per utensile e **verifica visiva dei percorsi reali** (`--board` con `Support interface` in giallo brillante e `--macro-box` su dettagli fini `< 3 × nozzle_mm` e cupole superiori).
3. **Pulizia finale & screenshot reale dello slicer:** rimuovi i `.3mf` intermedi dalla cartella di consegna lasciando solo le varianti definitive nominate chiaramente (aggiungendo un breve report con tempi/grammi attesi ±2% e mappa bobine se destinato a un altro operatore/agente). Per pubblicazioni, cattura uno screenshot reale dello slicer GUI in vista **Anteprima** (con modello, supporti e riquadro stime visibile; ricorda di spegnere i marcatori UI *Cuciture* quando confondono la lettura del colore).
4. **Specificità di stampante e slicer:** consulta sempre la scheda dedicata della macchina attiva (es. [`printers/snapmaker_u1.md`](../../printers/snapmaker_u1.md) per Snapmaker U1 / Snapmaker Orca `2.4.2–2.4.3`) e le note locali `.u1/printers/<chiave>/notes.md`.
