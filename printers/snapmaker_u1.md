# Scheda Stampante — Snapmaker U1

Specifiche vincolanti e failure mode noti per la **Snapmaker U1** (FDM CoreXY con SnapSwap a 4 toolhead indipendenti).

## Fonti di verità (priorità)

1. Wiki ufficiale U1: https://wiki.snapmaker.com/en/snapmaker_u1 (FAQ: https://wiki.snapmaker.com/en/FAQ/u1)
2. `Manual_Asset/Snapmaker_U1_Quick_Start_Guide_V1.2.0.md`
3. Snapmaker Orca QSG: https://wiki.snapmaker.com/en/snapmaker_orca/qsg — Download: https://www.snapmaker.com/snapmaker-orca
4. Firmware open source: https://github.com/Snapmaker/u1-klipper · https://github.com/Snapmaker/u1-moonraker · https://github.com/Snapmaker/u1-fluidd
5. Supporto / firmware: https://support.snapmaker.com

**Snapmaker Luban non è compatibile con la U1.** Non proporlo.

## Specifiche hardware

| Parametro | Valore | Nota |
| --- | --- | --- |
| Volume nominale / safe | **270 × 270 × 270 mm** / **250³ mm** | Lasciare margine per prime tower e brim |
| Area Orca effettiva | ~0.5–270.5 × 1–271 mm, Z 270.05 | Profilo `Snapmaker U1 (0.4 nozzle)` |
| Toolhead | **4** indipendenti (SnapSwap, ~5 s, offset ≤ 0.04 mm) | Max **4 filamenti per plate** |
| Ugello di serie | 0.4 mm acciaio inox (0.2 / 0.6 / 0.8 opzionali) | Deve coincidere tra slicer e touchscreen (`Settings > Maintenance > Toolhead Info`); profilo `0.2 nozzle` in Orca 2.4.3 scende a `0.04–0.06 mm` |
| Flusso max hotend | 32 mm³/s | ABS 280 °C |
| T max ugello / letto | **300 °C** / **100 °C** | Superare 300 °C → errore `0003-0523-0000-0036`; carbon-fiber plate < 80 °C |
| Layer height (0.4 mm) | 0.08–0.32 mm (default **0.20 mm**) | Profilo `0.20 Standard @Snapmaker U1 (0.4 nozzle)` |
| Materiali base (open) | PLA, PETG, TPU, PVA (PCTG) | Con top cover: ABS, ASA, PA, PC (+ hardened per CF/GF) |
| Rete | Wi-Fi **solo 2.4 GHz**, USB | Fluidd `:80`, Moonraker `:7125`, LAN Mode MQTT `1884` |

## Nomenclatura toolhead (critico)

Mai assumere `T1 = Toolhead 1`. Usare sempre entrambe le etichette:

| Touchscreen | G-code / Orca | Oggetto Klipper | Canale |
| --- | --- | --- | --- |
| Toolhead 1 | **T0** | `extruder` | 0 |
| Toolhead 2 | **T1** | `extruder1` | 1 |
| Toolhead 3 | **T2** | `extruder2` | 2 |
| Toolhead 4 | **T3** | `extruder3` | 3 |

- Installazione fisica: Toolhead 1 latch **a sinistra**, Toolhead 2/3/4 latch **a destra**; marker rosso non visibile; mai muovere lo swapper a mano.
- Stato Moonraker: leggere sempre `toolhead.extruder` + tutti e quattro (`extruder`..`extruder3`) + `print_task_config` + `filament_detect`.

## Criticità note (wiki + campo)

| Criticità | Sintomo / Codice | Regola |
| --- | --- | --- |
| G-code non-Orca o T > 300 °C | `0003-0523-0000-0006` / `0036` | Solo Snapmaker Orca (o OrcaSlicer profilo U1); macro `PRINT_START` obbligatoria |
| > 4 filamenti / mapping errato | `G1 X-nan Y-nan` (`0003-0529-0000-0014`) | Clamp a 4 filamenti; `u1 check-gcode` blocca i `NaN` |
| Prime tower fuori piatto | `XY movement exceeded travel limit` | Usare safe bed 250³ mm o verificare tower in Orca |
| 3MF di altri ecosistemi o OrcaSlicer upstream (`2.3.x`) | Preset/tempi/grammi diversi, `nozzle_type: hardened_steel`, popup *Trasferisci* parziale | Per scambiare `.3mf` tra PC con cifre identiche salvare/esportare nativamente con la stessa versione di **Snapmaker Orca (`2.4.2` / `2.4.3`)** (`Snapmaker U1 (0.4 nozzle)`, `stainless_steel`, preset ufficiali `@Snapmaker U1`, 4 slot filamento, senza `compatible_prints` né `filament_id` espanso in array); in `2.4.3` l'installer Windows usa `C:\Program Files\Snapmaker_Orca\snapmaker-orca.exe` (underscore). *"Trasferisci"* copia solo `different_settings_to_system`. Per 3MF esterni usare [U1 Converter](https://u1convert.com/#); togliere `.zip` se aggiunto da chat/browser |
| Color Mixing & VLH in **Snapmaker Orca 2.4.3** (`bbs_3mf.cpp` / `MixedFilament.cpp`) | Micro-blocchi `< 0,08 mm`, torre gigante, dettagli `< 1 mm` tratteggiati o cunei interni | Usare `Snapmaker PLA Full Spectrum @U1 0.4 nozzle`, **`dithering_local_z_mode = 0`** (*Subdivide Mix Layer OFF*, evita blocchi `< 0,08 mm` su ricette `35%/65%` e abbatte cambi/torre), **`mixed_filament_region_collapse = 0`** (preserva micro-dettagli e riduce cambi), **`top_color_penetration_layers ≤ 6`** (evita cunei interni su occhi `T3`), `prime_volume = 15 mm³` / `prime_tower_width = 25` / `wipe_tower_no_sparse_layers = 1`, e **`Metadata/layer_heights_profile.txt`** (v2 `object_id=2|z0;h0;...`) per VLH `0,08–0,16 mm` compatibile con Color Mixing. Affettare da CLI con `u1 slice --use-project-settings` |
| Supporti ad albero su sculture organiche (`0,4 mm`) | `tree_slim` / `tree_strong` / `tree_hybrid` / `default` (stile Cura) lasciano **`0,00 mg` di `Support interface`** sotto punte pendenti curve/strette (es. code, orecchie lunghe), generando tubi cavi a rischio distacco; `organic` non è compatibile con VLH (`Variable layer height is not supported with Organic supports`) | Su pezzi con **isole pendenti ad alto effetto leva** (`≥ 5–8 mm` staccati dal corpo): usare **`support_style = organic`** + `tree_support_wall_count = 2` + `tree_support_branch_diameter = 2,2` + `support_threshold_angle = 25°` + `support_interface_top_layers = 3` (`concentric`, `spacing = 0,2`, `top_z = 0,16`) + **`z_hop_types = Normal Lift` (`0,5 mm`)** sui layer fissi; quando si usa **VLH** (`Metadata/layer_heights_profile.txt`), passare a **`support_type = normal(auto)` + `support_style = snug`** (l'unico compatibile VLH che genera vera `Support interface` solida sotto punte strette). Riservare `tree_slim` (`wall_count = 1`) ai soli pezzi senza punte pendenti lunghe |
| Ventola ausiliaria sinistra (`M106 P2`) e ramming Full Spectrum su PLA Matte/Standard | La ventola ausiliaria è sulla **parete sinistra** della U1 e nel preset PLA parte al `70%` (`S178`) già al Layer 1–2 raffreddando asimmetricamente torre a sinistra (`X = 35`) e zampe; `Snapmaker PLA Full Spectrum @U1` usa `220 °C`, `15 mm³/s` e ramming `25 mm³/s (5 mm³)` troppo aggressivi per PLA Matte o PLA standard su 1.000+ cambi | Su stampe alte con piccolo appoggio su PEI testurizzato: 1° layer `0,20 mm` lento (`25/35 mm/s`), `close_fan_the_first_x_layers = 3`, `additional_cooling_fan_speed = 30%`, `textured_plate_temp = 65 → 60 °C`. Con bobine **PLA Matte / standard** in Color Mixing mantenere l'ID base `Snapmaker PLA Full Spectrum @U1 0.4 nozzle` (0 warning sulle miscele virtuali) ma calibrare per-slot temperatura (`210–215 °C`), portata max (`11–12 mm³/s`) e `filament_multitool_ramming_flow / volume` (`13–15 mm³/s`, `2 mm³`, in linea con `Generic PLA @U1` che usa `12 / 20 / 0,5`) |
| Layer `0,08 mm` + `Arachne` su mesh organiche (`2.4.3`) | Errore CLI/slicer `Reversing even wall line causes it to be printed CCW instead of CW!` | A `0,08 mm` su ugello `0,4 mm` passare a `wall_generator = classic` + `detect_thin_wall = 1` (`0` rami persi, slicing pulito); a `0,12–0,16 mm` mantenere `arachne` (migliore su punte sottili e ciocche) |
| Statuine multi-pezzo, *Scarf Seam* e interfaccia Zero-Z PETG (`T0` / `T1`) in `2.4.3` | Supporti frontali sul volto, cucitura visibile o torre enorme con PETG su corpi alti | Su pezzi con faccia piana preferire appoggio `0°` + `tree_slim` (`wall_count = 1`, `25°`: fino a `-35%` supporti rispetto a `organic` e `< 1%` interfaccia frontale su testa Hero) + *Scarf Joint Seam* nativo (`seam_slope_type = contour`, `seam_slope_conditional = 1`, `seam_slope_steps = 10`). Per interfaccia Zero-Z (`T0` = Toolhead 1 PLA + `T1` = Toolhead 2 PETG, `support_top_z_distance = 0`, `support_interface_spacing = 0`): su corpi verticali alti (`> 150 mm`) la torre a piena altezza consuma `~35 g` extra e `140+` cambi utensile → riservarla a sbalzi orizzontali critici o pezzi bassi; in CLI `2.4.3`, `0,12 mm` + PETG può interrompersi su `PartPlate::calc_exclude_triangles`, mentre `0,16 mm` + PETG completa regolarmente |
| Profili filamento vendor con `"from": "Snapmaker"` (es. PETG) | CLI `2.4.3` rifiuta il JSON (`from Snapmaker unsupported`) | Usare `u1 profiles flatten` / `u1 profiles sync`: `profiles_flatten.py` normalizza automaticamente i valori `"from"` vendor non standard a `"system"` con avviso diagnostico |
| Pallini bianchi in Anteprima GUI | L'utente scambia i marcatori delle cuciture per spruzzi del filamento bianco | In Anteprima GUI deselezionare **Cuciture** nel riquadro destro; i pallini bianchi sono solo indicatori UI delle cuciture, non filamento `T3` |
| Avviso `1000C001` in PLA (`bed_temperature_too_high_than_filament`) | Warning informativo su PEI `65 °C > 45 °C` vitrificazione | Comportamento normale dei profili PLA `@U1 0.4 nozzle` in Snapmaker Orca 2.4.2/2.4.3; per stampe lunghe in PLA (6–17 h) tenere **porta e/o top cover aperti** contro *heat creep* |
| Densità filamento = 0 | `Unrecognized Gcode type` | Verificare `filament_density > 0` (PLA tipico 1.24 g/cm³) |
| Ugello slicer ≠ stampante | Job rifiutato / warning calibrazione | Allineare diametro e tipo (`stainless_steel` di serie su 0.4 mm, `hardened_steel` solo con hotend indurito) tra touchscreen e profilo slicer; in caso di cache stantia su touchscreen tenere premuto il file per *rescan* metadati |
| Profili CLI con `inherits` o BOM UTF-8 | Fallback silenzioso a PLA / `0.20` o profilo stampante errato (`@M1`) | Usare sempre `u1 profiles sync` (`profiles_flatten.py` legge `utf-8-sig` per i JSON ufficiali 2.4.2 con BOM) |
| G-code 2.4.2 con `M83` + `G90` + `E.xxxx` / `G2-G3` | Parser naive perdono estrusioni sopra `Z = 1,5 mm` | `u1 check-gcode` gestisce `E.xxxx`, archi `G2/G3` e mantiene `M83` invariato dopo `G90` |
| Viewport 3D bianco su Snapmaker Orca 2.4.2 (Windows 11) | `wxGLCanvas` bianco dopo doppia istanza / cache corrotta | Chiudere tutte le istanze, ripulire `%APPDATA%\Snapmaker_Orca` e `%LOCALAPPDATA%\Snapmaker_Orca\EBWebView`, riavviare una singola istanza |
| Camera `monitor.jpg` stantia | Falso "piatto libero" | Verificare timestamp fresco prima di Livello 2 |
| Lingua DE/FR su Orca ≤ 2.1.1 | Decimali con virgola / bug LAN | Usare Snapmaker Orca ≥ 2.1.2 (consigliato **`2.4.3`**, stessa build tra PC che condividono `.3mf`) |
