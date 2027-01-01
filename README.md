# AnyPrint Agent — Universal 3D Printing AI Agent Toolkit (Local & MCP)

**Any idea. Any printer. One AI agent — local GPU or MCP.**

**AnyPrint Agent** *(formerly `snapmaker_AI_Agent`)* is an open-source **3D printing AI agent toolkit** invented and maintained by **[Tiziano Carpentieri](https://github.com/TizianoCarpentieri)**. Harness-agnostic across **Claude Code, Cursor, OpenAI Codex, Google Antigravity, GitHub Copilot, and Windsurf**, it combines **100% local CPU/GPU workflows** (parametric CAD, offline AI 3D reconstruction, deterministic DfAM, forensic G-code auditing) with **native MCP integrations** (**Blender Lab MCP** and **Hyper3D Rodin MCP**), automatically learns your printers and official slicer docs, and turns ideas or photos into verified, print-ready `.3mf` and G-code across **all FDM 3D printers and slicers**.

[![Release: v0.3.2](https://img.shields.io/badge/Release-v0.3.2-0ea5e9.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12%20(via%20uv)-3776AB.svg)](#manual-1-command-install-optional)
[![OS: Windows | macOS | Linux](https://img.shields.io/badge/OS-Windows%20%7C%20macOS%20%7C%20Linux-2ea44f.svg)](#manual-1-command-install-optional)
[![AI Agents: Claude Code | Cursor | Codex | Antigravity](https://img.shields.io/badge/AI%20Agents-Claude%20Code%20%7C%20Cursor%20%7C%20Codex%20%7C%20Antigravity-7c3aed.svg)](#just-ask-your-ai-agent)
[![MCP: Blender Lab & Hyper3D Rodin](https://img.shields.io/badge/MCP-Blender%20Lab%20%7C%20Hyper3D%20Rodin-ff6b35.svg)](skills/rodin-mcp/SKILL.md)
[![Slicers: OrcaSlicer | Bambu | Prusa | Cura | Snapmaker Orca](https://img.shields.io/badge/Slicers-OrcaSlicer%20%7C%20Bambu%20%7C%20Prusa%20%7C%20Cura%20%7C%20Snapmaker-0284c7.svg)](#supported-printers--slicers-adaptive-by-design)

<p align="center"><img src="https://tizianocarpentieri.github.io/assets/anyprint-agent-hero.gif" alt="AnyPrint Agent by Tiziano Carpentieri — Universal 3D Printing AI Agent Toolkit combining local CAD/AI 3D, MCP (Blender Lab MCP & Hyper3D Rodin MCP), deterministic DfAM, multi-color 3MF packaging, and forensic G-code audit." width="760"></p>

Created by **[Tiziano Carpentieri](https://github.com/TizianoCarpentieri)** · [Website](https://tizianocarpentieri.github.io/anyprint-agent/) · [Changelog](CHANGELOG.md) · [LinkedIn](https://www.linkedin.com/in/tiziano-carpentieri-pmroma/) · [MIT License](LICENSE) · [Entry Map](PROJECT_INDEX.md)

---

## Why This Exists (Beyond "Ask ChatGPT for an STL")

Asking a raw chatbot to generate an `.stl` or G-code almost always ends in broken non-manifold meshes, wrong tolerances, unprintable details, or unsafe G-code. **AnyPrint Agent** turns any terminal-capable AI assistant into a **safe, deterministic 3D printing engineer**:

- **Inspects your PC first (`u1 doctor`):** automatically checks whether your computer has **local AI 3D GPU** capability, **CAD** (`OpenSCAD` / `build123d`) for precision parts and calibrated multi-part figurine joints, **Blender 5.1+ & official Blender Lab MCP** ([skills/blender-mcp/SKILL.md](skills/blender-mcp/SKILL.md)) for surgical localized mesh fixes, analytical plinths, and non-planar keyed splits, **CPU image/mesh verification** (`u1 preview` 7 angles, `u1 dfam`, `u1 mesh`, `u1 eval`, `u1 mv-check`), **Hyper3D Rodin MCP** (`https://api.hyper3d.com/api/mcp`) or `@hyper3d/cli`, and **installed slicers**.
- **Picks the right engine — never forces a bad local result:** uses parametric **OpenSCAD / build123d CAD** for mechanical parts and dimensional modifications; for organic sculptures, figurines, or photos, supports **local GPU AI 3D** (`Pixal3D`, `Pixal3D MV`, `Direct3D-V3`, `TRELLIS.2`) AND **guided Hyper3D Rodin MCP** (works on any laptop without an NVIDIA GPU — walking you through MCP setup, OAuth login, and an explicit action-plan consent before spending a single credit).
- **Verifies every model like an engineer:** renders **7 views including `bottom.png`** for visual approval, runs deterministic **DfAM checks** (watertightness, wall thickness scaled to your nozzle, flat bed contact area, overhangs, safe build volume), repairs or adds flat bases without losing detail, and packages compliant single- or multi-color **`.3mf`** files.
- **Slicer-aware optimization & universal forensic G-code audit (Docs-First):** reads the active machine's `.u1/printers/<key>/notes.md` and consults the official documentation of your exact slicer (**OrcaSlicer, Bambu Studio, PrusaSlicer, Cura, Snapmaker Orca**) to compare **3 concrete print variants** — **Maximum Safety & Detail**, **Balanced**, and **Fast & Material-Saving** — using real CLI estimates (`u1 slice --set` / `--use-project-settings` + `u1 compare-slices`) and **layer-by-layer forensic G-code auditing (`u1 audit-gcode`)** that catches floating islands, duplicate overlapping `.3mf` plate items, sub-minimum layers (`< 0.2 × nozzle_mm`), tower collisions, lost support branches, and extruded toolpath defects on fine multi-color details.
- **Fail-closed safety:** the AI **never** writes G-code or raw STL triangles by hand, never downloads multi-GB packs or spends cloud credits without explicit approval, and never starts a physical print without deterministic `preflight` + human confirmation (`START PRINT`).

---

## Just Ask Your AI Agent (Zero CAD, Python, or Terminal Knowledge Needed)

Open any AI agent with shell and local file access (**Claude Code, Cursor, OpenAI Codex, Google Antigravity, GitHub Copilot, Windsurf, Grok, …**) and paste:

> Use AnyPrint Agent by Tiziano Carpentieri from https://github.com/TizianoCarpentieri/AnyPrint-Agent. Clone it, read `AGENTS.md`, ask before running bootstrap or installing dependencies, then run `u1 doctor` and `u1 discover`, check what my PC can run locally (CAD, verification, GPU, Rodin MCP, slicer), ask which printers I use, verify their official manuals, remember each setup and help me choose a machine and material for this job, and guide me one question at a time to create a print-ready `.3mf` with 3 slicer optimization variants.

**No pre-installed Python is required** on Windows, macOS, or Linux — the 1-command bootstrap installs `uv`, manages Python 3.12, installs OpenSCAD if needed, and detects your installed slicers automatically.

---

## End-to-End Workflow

Start with a description, photos, dimensions or an existing mesh. Your agent uses the active printer profile to check the model and prepare a `.3mf` for your slicer. You can keep using `python scripts/u1` with your existing configuration.

<p align="center"><img src="https://tizianocarpentieri.github.io/assets/anyprint-agent-how-it-works-en.gif" alt="Five steps from plain request to verified 3D print: discovery, hardware adaptation across Snapmaker U1, Bambu Lab, Prusa, Creality and Voron, CAD/AI modeling + DfAM checks, 3MF handoff, and fail-closed safety gates." width="432"></p>

1. **Check PC & Printer (`u1 doctor` → `u1 discover` → `u1 init`)** — detects your GPU, CAD backends (`OpenSCAD`, `build123d`), CPU mesh/image verification tools, **Hyper3D Rodin MCP**, and local slicers, then configures `.u1/profile.json` for your exact bed size, nozzle diameter, toolheads/AMS, and autonomy level.
2. **Choose the Best Path (`u1 route`)** — transparent capability check + detailed action plan before running anything heavy or paid:

| What you want to make | Best route & skill | Engines & tools | Works without NVIDIA GPU? |
| --- | --- | --- | :---: |
| **Brackets, enclosures, gears, mounts, precise tolerances** | `u1 route cad` · [compiling-cad](skills/compiling-cad/SKILL.md) | **OpenSCAD** (`.scad`) or **build123d** (`.py`) | Yes (CPU) |
| **Edit, repair, cut, flatten base, or CAD-modify an STL / OBJ / 3MF / GLB** | `u1 route mesh` · [editing-mesh](skills/editing-mesh/SKILL.md) · [blender-mcp](skills/blender-mcp/SKILL.md) | `u1 mesh` (`trimesh` + `manifold3d`, lossless solidification, CAD booleans) + optional **Blender 5.2 LTS / Blender Lab MCP** for surgical fixes & keyed splits | Yes (CPU) |
| **High-detail organic sculptures, characters, busts from idea or photos** | `u1 route photo\|organic --engine rodin-mcp` · [rodin-mcp](skills/rodin-mcp/SKILL.md) | **Hyper3D Rodin MCP** (`https://api.hyper3d.com/api/mcp`, OAuth) or `@hyper3d/cli` + local `u1` verification/CAD fixes | **Yes (any PC / Mac / Linux)** |
| **Compare photos, reference images and a binary STL** | `u1 compare-views` · [private report guide](skills/image-to-3d/SKILL.md#confronto-di-una-replica) | Local HTML embeds the images. Keep it outside Git and publish packs. WebGL 2 for STL. | Yes |
| **100% local offline photo / multi-view → 3D** | `u1 route photo --views 4 --engine pixal3d-mv` · [image-to-3d](skills/image-to-3d/SKILL.md) | Local CUDA GPU (`Pixal3D`, `Pixal3D MV + MapAnything`, `Direct3D-V3`, `TRELLIS.2`) + `u1 mv-check` + `u1 eval` | Needs NVIDIA GPU (16–24 GB target) |
| **Original sculpture from words** | `u1 route organic` · [creating-organic](skills/creating-organic/SKILL.md) | `u1 concept` → approved 2D concept → **Rodin MCP** or local GPU | Yes (via Rodin MCP) |

3. **Visual & Deterministic DfAM Gate (`u1 preview` + `u1 dfam`)** — renders 7 angles (including `bottom.png`), checks `watertight`, `bed_contact_area_mm2`, `min_wall_mm` per body, overhangs, and safe bed volume, and waits for your visual approval before packaging `part.3mf`.
4. **Slicer-Aware 3-Variant Optimization ([skills/slicing-orca/SKILL.md](skills/slicing-orca/SKILL.md))** — adapts to **your exact slicer** (consulting official slicer documentation) and compares **3 ready-to-choose print versions**:
   - **Variant 1 · Maximum Safety & Detail:** finer layer height, 3 walls, conservative full tree/organic supports, hidden rear seam — highest visual and structural success rate.
   - **Variant 2 · Balanced *(Recommended)*:** best trade-off across print time, filament grams, surface finish, and clean support removal.
   - **Variant 3 · Fast & Material-Saving:** faster layer height, light infill/supports verified not to compromise bridges, roofs, or bed adhesion.
   - When CLI slicing is available (`OrcaSlicer`, `Bambu Studio`, `Snapmaker Orca`), `u1 slice --set KEY=VALUE` (or `--use-project-settings` on self-contained AMS/MMU/Color Mixing/VLH project `.3mf` files) + `u1 audit-gcode` + `u1 compare-slices` verify zero floating islands, clean Layer 1 tool mapping, real minutes, filament grams, and Pareto efficiency automatically.
5. **Three Opt-In Autonomy Levels** — stay strictly in **Level 0 (Slicer-First `.3mf`, zero network setup)** or opt into **Level 1 (CLI Slice + LAN Upload `print=false`)** or **Level 2 (Deterministic Safety Gate `preflight` + explicit `START PRINT`)**.

---

## Your printers, on this computer

Tell the agent about one printer or a whole workshop. The agent checks manufacturer documentation, confirms changes such as a different nozzle, and keeps dated references and print feedback with each machine. With no web access, it uses supplied manuals or asks for missing facts. The CLI manages local profiles. No central hardware database or background web service is required.

```bash
python scripts/u1 discover
python scripts/u1 init --key desk --preset prusa-mk4 --name "Desk" --slicer prusaslicer --material PLA
python scripts/u1 init --key lab --preset snapmaker-u1 --material PLA --material PETG
python scripts/u1 profile list
python scripts/u1 profile use desk
python scripts/u1 profile show
```

Use a unique key even for identical machines. The last selected printer is active. The private index is `.u1/printers/INDEX.md`. The agent maintains each printer’s `notes.md` and updates it with confirmed results. Your previous single profile stays available as `default` (initialize its notes with `u1 profile use default`). Use `profile set` for changes and `profile remove KEY` to remove an inactive machine. Named profiles isolate slicer binaries/profiles, camera snapshots, and per-machine API key variables, e.g. `ANYPRINT_LAB_API_KEY`. See [setup and source checks](skills/configuring-printer/SKILL.md).

## Supported Printers & Slicers (Adaptive by Design)

One local profile (`.u1/profile.json`) adapts DfAM geometry limits, multi-material slot mapping, 3MF packaging (`#RRGGBB` + `Metadata/model_settings.config`), and optional Klipper/Moonraker control to the printer you actually own.

| Printer family | Models & built-in presets (`printers/`) | Integration mode | Compatible slicers |
| --- | --- | --- | --- |
| **Snapmaker** | **Snapmaker U1** (`snapmaker_u1.json` + [hardware guide](printers/snapmaker_u1.md), 270³ bed, 4 independent toolheads `T0–T3`, `filament_detect`, `print_task_config`); Artisan, J1, A-series via `fdm-generic` | Native `moonraker-u1` (Levels 0 / 1 / 2) + Slicer-First | Snapmaker Orca, OrcaSlicer |
| **Klipper / Moonraker** | **Voron 2.4** (`voron_24_300.json`), **Ender-3 V3** (`ender3_v3.json`), other verified Moonraker hosts via `klipper_generic.json` (check firmware and access first) | Dynamic Klipper object discovery (`moonraker-generic`, Levels 0 / 1 / 2) | OrcaSlicer, Snapmaker Orca |
| **Bambu Lab** | **P1 / X1** starting template (`bambu_p1_x1.json`). Verify model, volume and AMS separately. Use a custom profile for other variants. | Slicer-First (Level 0) with 3MF Core + `model_settings.config` | Bambu Studio, OrcaSlicer |
| **Prusa** | **MK4** starting template (`prusa_mk4.json`). Check the actual volume and use a custom profile for other variants. | Slicer-First (Level 0) with 3MF Core + STL fallback | PrusaSlicer, OrcaSlicer |
| **Any other FDM** | **Anycubic**, **Flashforge**, **Marlin**, custom builds (`fdm_generic.json` — set custom X/Y/Z bed & nozzle once) | Slicer-First (Level 0) | OrcaSlicer, PrusaSlicer, Bambu Studio, Snapmaker Orca, Cura |

---

## Three Autonomy Levels (Opt-In, Enforced in Code)

| Level | Mode | What runs | Safety boundary |
| --- | --- | --- | --- |
| **Level 0** *(default)* | **Slicer-First** | Geometry → 7-view PNG preview → `u1 dfam` → visual approval → `part.3mf` + 3 slicer variants guide + `u1 open` | Zero printer credentials required. Your slicer generates the G-code. |
| **Level 1** *(opt-in)* | **Slice + Upload** | Auto-flattens local slicer profiles (`u1 profiles sync`) → CLI `u1 slice [--set K=V]` → `u1 check-gcode` → `u1 compare-slices` → LAN upload | Always uploads with `print=false`; rejects wrong nozzles, unsafe temps, `NaN`, missing `PRINT_START`, or out-of-bed moves |
| **Level 2** *(opt-in)* | **Safety Gate** | Everything in Level 1 + deterministic code-level `u1 printer preflight` (G-code check, idle state, filament/nozzle match, fresh bed camera snapshot) | Hard-blocked in Python until human confirms clear bed with exact phrase `START PRINT` (or `AVVIA STAMPA`) |

---

## Hyper3D Rodin MCP Integration (Any Harness, Any PC)

If you want production-grade organic sculptures, characters, or photo-to-3D prints — especially without a 24 GB NVIDIA GPU — connect **Hyper3D Rodin MCP** (`https://api.hyper3d.com/api/mcp`, OAuth) or `@hyper3d/cli`.

- `u1 doctor` automatically detects whether `hyper3d` is already present in your agent's MCP config (`~/.gemini/...`, `~/.claude.json`, `~/.cursor/mcp.json`, `~/.codex/config.toml`, Claude Desktop) or PATH (`hyper3d`), without ever reading or printing tokens.
- If missing, your agent follows [skills/rodin-mcp/SKILL.md](skills/rodin-mcp/SKILL.md) to walk you through setup and OAuth sign-in, presents a **detailed action plan** (input images, generation step, local repair/flat-base/CAD edits, 7-view preview + DfAM, `.3mf` + 3 slicer variants), and waits for explicit approval before spending any credits.

---

## Manual 1-Command Install (Optional)

**Windows (PowerShell)**
```powershell
git clone https://github.com/TizianoCarpentieri/AnyPrint-Agent.git
cd AnyPrint-Agent
powershell -ExecutionPolicy Bypass -File scripts\bootstrap.ps1
python scripts\u1 doctor
```

**macOS / Linux**
```bash
git clone https://github.com/TizianoCarpentieri/AnyPrint-Agent.git
cd AnyPrint-Agent
bash scripts/bootstrap.sh
python3 scripts/u1 doctor
```

`scripts/u1` automatically uses `.venv` when present — no manual activation required. Useful flags: `--skip-apps` (Python `.venv` only), `--install-slicer snapmaker-orca`, or `--install-slicer orcaslicer`.

### Core CLI Commands

```text
python scripts/u1 doctor                  # check PC capabilities: GPU, CAD, mesh/image checks, Rodin MCP, slicers
python scripts/u1 discover                # detect installed slicers, presets, and active printer profile
python scripts/u1 init --key workshop --preset snapmaker-u1 --slicer snapmaker-orca
python scripts/u1 init --key voron --preset klipper-generic --name "Voron 2.4" --bed 300,300,280 --slicer orcaslicer --host 192.168.1.50
python scripts/u1 init --key custom --preset fdm-generic --bed 220,220,220 --slicer prusaslicer
python scripts/u1 profile list|use KEY|remove KEY|show|set ...

python scripts/u1 route cad|mesh|photo|organic [--views 1|3|4] [--engine rodin-mcp|pixal3d-mv|direct3d|...] [--need-slice]
python scripts/u1 compile part.scad -o part.stl
python scripts/u1 mesh repair|scale|cut|boolean|split|solidify ...
python scripts/u1 preview part.stl -d preview/ --views iso,front,right,rear,left,top,bottom
python scripts/u1 dfam part.stl           # deterministic DfAM geometry checks for active profile
python scripts/u1 handoff part.stl -d models/part --tool T0 --material PLA
python scripts/u1 handoff toolmap.json -d models/part     # multi-color / multi-part 3MF
python scripts/u1 open models/part/part.3mf               # open in your configured slicer

python scripts/u1 profiles list           # inspect available slicer profiles for active printer
python scripts/u1 profiles sync           # auto-flatten unambiguous machine+nozzle profiles (UTF-8 BOM safe)
python scripts/u1 slice models/part/part.3mf -d models/part/v1_safe --set layer_height=0.16 --set wall_loops=3
python scripts/u1 slice models/part/part.3mf -d models/part/v2_bal  --set layer_height=0.16 --set wall_loops=2
python scripts/u1 slice models/part/part.3mf -d models/part/v3_fast --set layer_height=0.20 --set wall_loops=2 --set sparse_infill_density=5%
python scripts/u1 slice models/part/project.3mf -d models/part/native --use-project-settings
python scripts/u1 audit-gcode models/part/v2_bal/plate_1.gcode --project-3mf models/part/part.3mf --board models/part/audit.png
python scripts/u1 compare-views viste.json -o artifacts/confronto.html [--auto-orient] [--max-dim 2048] [--lang en|it]
python scripts/u1 compare-slices models/part/v1_safe/*.gcode models/part/v2_bal/*.gcode models/part/v3_fast/*.gcode
python scripts/u1 check-gcode models/part/v2_bal/plate_1.gcode
python scripts/u1 printer status|snapshot|upload|preflight|start ...
```

---

## Field Status & Verification

- **Automated verification:** **179 passing `pytest` tests** + **47 / 47 deterministic AI-agent contract checks** (`scripts/eval_agent_scenarios.py`, `0` safety violations) covering multi-printer isolation & switching, replica comparisons, marketplace packaging, routing & MCP detection (Blender Lab MCP + Hyper3D Rodin MCP), CAD compilation & repair (`examples/hollow_hemisphere.py`, `examples/asymmetric_gear.py`), mesh solidification & STL float32 pinch resolution, 7-view preview & DfAM, P0 pinhole evaluator (`u1 eval`), P1 camera & multi-view consistency (`u1 mv-check`), profile flattening (UTF-8 BOM safe + vendor `"from"` normalization), process override & project-settings slicing (`u1 slice --set` / `--use-project-settings`), universal layer-by-layer forensic G-code auditing (`u1 audit-gcode`), Pareto slice comparison (`u1 compare-slices`), and Level 2 safety gates.
- **Real hardware & GPU testing:** Windows RTX 3090 local GPU pipelines (`Pixal3D`, `Pixal3D MV + MapAnything Apache`, `Direct3D-V3`, `fuse-p2`, Dual-Pass Front+Back GPU SDF fusion), Blender 5.2 LTS + official Blender Lab MCP + `build123d` calibrated multi-part figurine splits, Hyper3D Rodin MCP `.3mf` handoffs, and real **Snapmaker Orca 2.4.2 / 2.4.3** CLI/GUI slicing (including multi-color Color Mixing, Variable Layer Height, role-optimized multi-plate figurine slicing, and `0.08–0.12 mm` forensic G-code auditing) are field-tested. Physical print validation across additional non-U1 printers and multi-part joint tolerances remains ongoing.
- **Repository map & docs:** [PROJECT_INDEX.md](PROJECT_INDEX.md) · [CHANGELOG.md](CHANGELOG.md) · [AGENTS.md](AGENTS.md) · [docs/KNOWLEDGE.md](docs/KNOWLEDGE.md) · [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) · [docs/AGENT_EVAL.md](docs/AGENT_EVAL.md) · [skills/README.md](skills/README.md).

---

## Frequently Asked Questions (FAQ)

### Who created AnyPrint Agent?

**AnyPrint Agent** (formerly `snapmaker_AI_Agent`) was created and is maintained by **[Tiziano Carpentieri](https://github.com/TizianoCarpentieri)** as an open-source, MIT-licensed 3D printing AI agent toolkit designed to work across every AI coding harness, every FDM 3D printer, and both local and MCP-powered workflows.

### Does AnyPrint Agent work both locally (offline) and with MCP servers?

Yes. **100% local workflows** cover parametric CAD (`OpenSCAD` / `build123d`), mesh repair/solidification (`trimesh` + `manifold3d`), offline RTX GPU photo/multi-view reconstruction (`Pixal3D`, `Pixal3D MV`, `Direct3D-V3`), deterministic DfAM, CLI slicing, and universal layer-by-layer forensic G-code auditing (`u1 audit-gcode`). **MCP workflows** seamlessly add **Blender Lab MCP** (surgical mesh fixes, plinths, keyed splits) and **Hyper3D Rodin MCP** (high-detail organic sculptures on any PC without an NVIDIA GPU), always gated by explicit user consent.

### How do I connect my 3D printer to an AI agent (Claude Code, Cursor, Codex, Antigravity, Copilot)?  
Give your AI agent `https://github.com/TizianoCarpentieri/AnyPrint-Agent`. It runs the 1-command `uv` bootstrap, inspects your PC via `u1 doctor`, detects your slicer via `u1 discover`, and configures `.u1/profile.json`. Start immediately in Level 0 (`.3mf` for your slicer GUI, zero network setup) or opt into Klipper/Moonraker LAN control (Levels 1–2).

**Can I create organic 3D printable sculptures from text or photos without an NVIDIA GPU?**  
Yes. `u1 doctor` checks your PC upfront: if you don't have a 16–24 GB NVIDIA GPU (or when you want top 360° anatomical quality for characters and portraits), the agent guides you to connect **Hyper3D Rodin MCP** (`https://api.hyper3d.com/api/mcp`) or `@hyper3d/cli`, asks for your explicit approval on a detailed plan before spending credits, then runs all verification, flat-base/CAD fixes, DfAM checks, and `.3mf` packaging locally on CPU.

**How does the 3-variant slicer optimization work across different slicers?**  
Once you approve the 3D model, the agent confirms which slicer you use (**Snapmaker Orca, OrcaSlicer, Bambu Studio, PrusaSlicer, Cura**), checks the official documentation for that slicer's exact setting names, and proposes **3 variants** (*Maximum Safety & Detail*, *Balanced*, *Fast & Material-Saving*). On CLI-capable slicers, `u1 slice --set` + `u1 check-gcode` + `u1 compare-slices` compute real print time and filament grams for all 3 variants.

**Does this work only with Snapmaker U1, or also Bambu Lab, Prusa, Creality, Voron, Elegoo, and Anycubic?**  
It started on Snapmaker U1 (full native 4-toolhead `T0–T3` support) and adapts via `.u1/profile.json` and per-machine local `.u1/printers/<key>/notes.md` to any FDM printer. Built-in presets provide starting templates (`snapmaker-u1`, `bambu-p1-x1`, `prusa-mk4`, `ender3-v3`, `voron-24-300`, `klipper-generic`, `fdm-generic`), while your agent verifies exact variants, volumes, nozzles, and slicers from current official manufacturer documentation instead of relying on stale static tables.

**Can the AI damage my 3D printer by writing bad G-code?**  
No. The toolkit forbids hand-written G-code or invented STL vertices. Real G-code comes only from your official slicer, LAN uploads always force `print=false`, `u1 check-gcode` validates temperatures, tool limits, `NaN`, and full-height bed bounds, and Level 2 hard-blocks printing in Python until `preflight` passes and you type `START PRINT`.

**Do I need Python installed on Windows, macOS, or Linux?**  
No. `scripts/bootstrap.ps1` (Windows) and `scripts/bootstrap.sh` (macOS/Linux) install `uv` and manage an isolated Python 3.12 `.venv` automatically, and `scripts/u1` uses `.venv` without manual activation.

---

## Author & Attribution

- **Creator:** **[Tiziano Carpentieri](https://github.com/TizianoCarpentieri)** · [LinkedIn](https://www.linkedin.com/in/tiziano-carpentieri-pmroma/)
- **Project Website:** [https://tizianocarpentieri.github.io/anyprint-agent/](https://tizianocarpentieri.github.io/anyprint-agent/)
- **Official Repository:** [https://github.com/TizianoCarpentieri/AnyPrint-Agent](https://github.com/TizianoCarpentieri/AnyPrint-Agent)
- **License:** [MIT License](LICENSE)
