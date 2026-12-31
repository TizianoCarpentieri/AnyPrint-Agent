---
name: blender-mcp
description: Rifinitura chirurgica di mesh, basamenti analitici, tagli/incastri per stampa 3D e controlli visivi tramite Blender 5.1+ (consigliata 5.2 LTS) e il server ufficiale Blender Lab MCP, seguiti dal loop deterministico u1 preview + u1 dfam + .3mf.
---

# Rifinitura 3D con Blender e Blender Lab MCP (Ufficiale)

Leggi sempre `AGENTS.md`, `docs/KNOWLEDGE.md` e [u1-pipeline](../u1-pipeline/SKILL.md). Questa skill guida l'uso di **Blender** (via server ufficiale **Blender Lab MCP** o script `bpy` headless) come stadio di post-lavorazione controllata su modelli 3D destinati alla stampa FDM.

## Quando usare Blender (e quando NON usarlo)

**Usa Blender quando porta un guadagno geometrico misurabile:**
- **Geometria ibrida / basamenti analitici:** sostituire piedistalli irregolari generati dall'AI con cilindri/basi tornite perfette (smussi netti, raggio esatto, appoggio 100% piano a `Z=0`, incavi per magneti o testo inciso).
- **Ritocchi chirurgici localizzati (con maschere/vertex groups sfumati):** rimuovere un artefatto locale (es. bretella/bozzo indesiderato), trasferire/sfumare dettagli mirati da una mesh di riferimento (`Shrinkwrap` + `Vertex Weight` sfumato), oppure irrobustire localmente zone sotto `min_wall_mm` (`< 0,8 mm` su ugello `0,4 mm`) senza alterare volto o dettagli ad alta frequenza.
- **Tagli, incastri e multi-parte/multi-colore:** suddividere una scultura grande in parti con perni/incastri a gioco calibrato (`0,2–0,3 mm`) o separare corpi distinti per i 4 toolhead (`T0–T3`) della Snapmaker U1.
- **Controlli visivi / render studio:** ispezionare normali, spessori, sottosquadri e luci radenti prima dello slicing.

**NON usare Blender per:**
- **Rimodellare "a mano libera" via script volti, mani o anatomia organica fine:** senza una tavoletta interattiva, deformazioni cieche via codice su mesh da ~1M triangoli degradano fisionomia e proporzioni. Se manca fedeltà strutturale, intervieni a monte (viste, camere, pipeline `P1 → P2` o Hyper3D Rodin MCP).
- **Parti puramente meccaniche con quote parametriche:** resta su OpenSCAD / `build123d` ([compiling-cad](../compiling-cad/SKILL.md)).

## Passo 1 — Verifica installazione e stato MCP

```bash
python scripts/u1 doctor
```

Controlla i campi:
- `blender`: binario rilevato (`BLENDER_BIN`, `BLENDER_PATH`, `PATH`, `%LOCALAPPDATA%\AnyPrintAgent\apps\Blender\`, fallback `%LOCALAPPDATA%\AgentStampanteU1\apps\Blender\` o `Program Files\Blender Foundation`) — per il server ufficiale **Blender Lab MCP** serve **Blender 5.1+** (consigliata **5.2 LTS**).
- `blender_mcp`: stato configurazione client MCP e presenza dell'estensione ufficiale `mcp` in `extensions/user_default/mcp/blender_manifest.toml`.
- `capabilities.blender` e `capabilities.blender_mcp`.

## Passo 2 — Setup guidato (se manca Blender o Blender Lab MCP)

**Non scaricare mai Blender (~387 MB) o estensioni senza consenso esplicito dell'utente.**

1. **Blender 5.1+ (consigliata 5.2 LTS):**
   - Scaricare da [blender.org/download](https://www.blender.org/download/) (oppure archivio portable in `%LOCALAPPDATA%\AnyPrintAgent\apps\Blender\` — o nel vecchio `%LOCALAPPDATA%\AgentStampanteU1\apps\Blender\` — su Windows con variabile utente `BLENDER_PATH` puntata a `blender.exe`).
2. **Estensione ufficiale Blender Lab MCP (dentro Blender):**
   - Sorgente ufficiale: [blender.org/lab/mcp-server](https://www.blender.org/lab/mcp-server/) / `https://projects.blender.org/lab/blender_mcp` (**non** installare pacchetti PyPI terzi omonimi non correlati).
   - Installazione via GUI (*Preferences → Get Extensions / Install from Disk*) oppure via CLI di Blender:
     ```bash
     blender --command extension build --source-dir <path>/addon/blender_mcp_addon --output-dir <out>
     blender --command extension install-file -r user_default -e <out>/mcp-<ver>.zip
     ```
   - Abilitare **Allow Online Access** in *Edit → Preferences → System → Network* (necessario all'add-on per aprire il bridge locale; *Auto Start* è attivo di default) e tenere **Blender aperto** durante la sessione MCP.
3. **Lato client AI:**
   - **Antigravity:** installare il plugin ufficiale **Blender** dal Marketplace (`antigravity-plugins-official/plugin/blender`); gestisce il bridge automaticamente usando `BLENDER_PATH` / percorsi standard (riavviare Antigravity dopo aver impostato `BLENDER_PATH`).
   - **Altri client (Claude Code, Cursor, Codex, Claude Desktop):** installare il server ufficiale dalla sottocartella `mcp` del repo `https://projects.blender.org/lab/blender_mcp` secondo la [documentazione ufficiale](https://www.blender.org/lab/mcp-server/).

> **Sicurezza ufficiale Blender Lab:** il server MCP esegue codice Python direttamente nella sessione aperta di Blender senza sandbox. Usarlo **solo in locale**, solo su file `.blend`/mesh di fiducia e **conservando sempre una copia di backup del file originale**.

## Passo 3 — Regole operative durante l'editing MCP / `bpy`

1. **Non chiamare mai `bpy.ops.wm.read_factory_settings()`** durante una sessione MCP attiva: scarica l'add-on e interrompe la connessione.
2. **Lavora sempre su una copia:** importa `models/<nome>/part.stl` (o `ai3d/raw.glb`), conserva intatto il file originale ed esporta la versione modificata come `models/<nome>/part_blender.stl` (o sovrascrivi `part.stl` solo dopo backup e verifica).
3. **Unità in millimetri e chiusura manifold:** imposta scale coerenti (`unit_settings.length_unit = 'MILLIMETERS'`, `scale_length = 0.001` oppure mantieni 1 BU = 1 mm all'import/export STL senza riscalature accidentali) e verifica le dimensioni in mm dopo l'export.
4. **Piano con consenso:** prima di modificare la geometria descrivi esattamente quali zone toccherai e con quali modificatori/operazioni booleane.

## Passo 4 — Verifica deterministica obbligatoria (`u1`)

Ogni mesh esportata da Blender rientra nel gate deterministico standard prima di `u1 handoff`:

```bash
python scripts/u1 mesh inspect models/<nome>/part_blender.stl
python scripts/u1 preview models/<nome>/part_blender.stl -d models/<nome>/preview_blender --views iso,front,right,rear,left,top,bottom
python scripts/u1 dfam models/<nome>/part_blender.stl
```

Controlla **tutte e 7 le viste** (incluso `bottom.png` e primo piano delle zone ritoccate) insieme all'utente, verifica `watertight: true`, `bed_contact_area_mm2` e `min_wall_mm`, quindi procedi con `u1 handoff` e le **3 varianti slicer** ([slicing-orca](../slicing-orca/SKILL.md)).
