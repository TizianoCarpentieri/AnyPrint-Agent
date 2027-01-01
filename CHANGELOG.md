# Changelog

All notable changes to **AnyPrint Agent** are documented in this file.

AnyPrint Agent, formerly known as snapmaker_AI_Agent, is an open-source AI toolkit for 3D printing created by Tiziano Carpentieri.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [0.3.3] — 2027-01-01

Bulletproof universal island & support-interface forensics in `u1 audit-gcode` (catching hollow 1-wall tree tips with `0 mm²` `Support interface`, pointed mid-air cones starting from 1–2 px tips, thin Layer 1 + premature part/auxiliary cooling fans, and real peak volumetric flow / ramming spikes).

### Added
- **Universal high-leverage pendant island & `Support interface` verification in `u1 audit-gcode` (`src/u1tools/gcode_audit.py`):**
  - Tracks every model component born at `Z > 0` across layers (`pendant_islands`) reporting birth Z, merge Z, isolated height/layers, lateral cantilever drift, and actual `Support interface` contact area (`mm²`) directly underneath its birth zone (`has_solid_support_interface`, requiring `≥ 0.5 mm²` solid interface).
  - Emits `pendant_island_missing_interface` (`error` for `≥ 8 mm` detached height with `< 0.5 mm²` interface) to catch hollow 1-wall tree-support tips (`tree_slim` / `tree_strong` / `tree_hybrid`) that pass proximity-only floating-island checks yet risk mid-print knock-off.
  - Also catches pointed unsupported cones born in mid-air from tiny 1–2 px tips (`pointed_tip_unsupported` in `floating_islands`) even when supports are completely absent.
- **Universal Layer 1 adhesion, premature cooling & real volumetric flow audits (`u1 audit-gcode`):**
  - `first_layer_audit` checks Layer 1 height vs active `nozzle_mm` and bed footprint (`thin_first_layer`), premature part fan on Layers 1–2 (`premature_part_fan`), and premature chamber/side auxiliary fan `M106 P2` on Layers 1–3 (`premature_aux_fan`).
  - `volumetric_flow_audit` computes real XY extrusion flow (`mm³/s`) per feature category and tool—including prime-tower ramming spikes—against `; filament_max_volumetric_speed` or `--max-volumetric-flow` (`volumetric_flow_exceeded`).
  - `inspect_project_3mf` now also counts `paint_supports` triangles.
- **Regression tests (`tests/test_gcode_audit.py`):** added `test_audit_gcode_catches_hollow_pendant_island_without_support_interface`, `test_audit_gcode_catches_thin_first_layer_premature_fans_and_volumetric_spike`, and `test_audit_gcode_catches_pointed_floating_cone_starting_with_tiny_tip`.

### Changed
- **Vectorized rasterizer & full-height diagnostic `--board` (`src/u1tools/gcode_audit.py`):** vectorized `_rasterize` with NumPy + bbox-cropped `scipy.ndimage.maximum_filter`/`find_objects` for fast 1,000+ layer audits, and strided `--board` XZ projection across full 0–100% Z height with bright yellow `Support interface` overlay.
- **Universal docs & Snapmaker U1 sheet (`AGENTS.md`, `docs/KNOWLEDGE.md`, `skills/slicing-orca/SKILL.md`, `printers/snapmaker_u1.md`):** documented the universal pendant-island interface, Layer 1/cooling, and physical-spool volumetric flow rules while isolating Snapmaker Orca 2.4.3 findings (`tree_slim`/`tree_strong`/`tree_hybrid` `0 mg` interface on narrow curved tips vs `organic` 2-wall on fixed layers and `normal(auto) snug` on VLH; left-wall auxiliary fan; Matte/standard PLA calibration keeping Full Spectrum ID).
- **Release metadata:** bumped to `v0.3.3` across `pyproject.toml`, `src/u1tools/__init__.py`, `PROJECT_INDEX.md`, `README.md`, and `CHANGELOG.md`.

### Verified
- **182 passed, 1 skipped** in `pytest`.
- **47 / 47 (`100%`, `0` safety violations, `0` broken Markdown links)** in `scripts/eval_agent_scenarios.py`.
- Live verification on 4 multi-color Color Mixing / VLH `0.08–0.16 mm` G-codes (3,578 total layers in Snapmaker Orca 2.4.3): rejects hollow `tree_slim` 1-wall baseline (`ok: false` on tail + both ears + belly + thin L1 + premature fans + 25 mm³/s ramming) and passes all 4 upgraded `organic` 2-wall / `normal(auto) snug` `.3mf` files with `ok: true`, `0` errors, and `0` warnings.

---

## [0.3.2] — 2027-01-01

Universal multi-part FDM figurine engineering standard (parametric CAD joints + non-planar Blender splits + role-optimized multi-plate slicing) and automatic vendor `"from"` normalization for CLI slicer profiles.

### Added
- **Universal Multi-Part FDM Figurine Standard (`AGENTS.md`, `docs/KNOWLEDGE.md`, `skills/blender-mcp/SKILL.md`, `skills/slicing-orca/SKILL.md`):**
  - **Non-planar CAD + Blender `MANIFOLD` splits:** prefer non-planar partition masks over flat slicer cuts whenever hair, hands, fingers, or limbs cross the cut plane, while preserving flat mating faces for bed adhesion.
  - **Calibrated parametric CAD (`build123d`) joint engineering:** anti-rotation profiles (stadium/oblong, D-shape, or multi-pin), calibrated XY clearance (`0.15–0.20 mm`/side tuned CoreXY; `0.25 mm` universal/marketplace), `+0.40–0.50 mm` Z headroom, `0.50–0.60 mm × 45°` peg-tip and socket-mouth lead-in chamfers, `≥ 45°` self-supporting internal socket roofs (`0` internal supports), recessed circular glue-relief pockets (`≥ 1.3 mm` inside outer skin) + vertical air/glue vent flutes, male pegs oriented `+Z` / female sockets opening at `Z=0`, foot pegs anchored strictly under solid ankle columns (verified via `bottom.png`), and sole re-flattening (`u1 mesh repair --cut-mm 0.05`) if float32 pinch resolution lifts `Z=0`.
  - **Orientation & Role-Optimized Multi-Plate slicing:** print flat-cut multi-part pieces upright at `0°` (avoiding blind SLA-style `20°–45°` tilt on FDM, which increases front support contacts and shrinks bed contact area); separate plates by role (Hero Head at fine layer + Scarf Joint Seam, Body at balanced layer, heavy CAD Base at coarse layer with `4` walls / `25%` infill / `0` supports); verify prime-tower mass via `u1 compare-slices` + `u1 audit-gcode` before enabling dissimilar-material breakaway interfaces on tall vertical bodies.
  - **Dual-Pass Front + Back `Direct3D-V3 1536` + GPU SDF fusion note:** documented `1536³` GPU SDF `C²` quintic blending + narrow-band DC (`band=1.0`, avoiding `< 0.8` hollow collapses) for 360° high-frequency local GPU figurines.
- **Regression test (`tests/test_profiles_flatten.py`):** added `test_flatten_normalizes_unsupported_vendor_from_field` covering non-standard vendor `"from"` values (e.g. `"Snapmaker"`) while verifying standard `"system"`/`"User"` values remain untouched.

### Fixed
- **CLI profile flattening compatibility (`src/u1tools/profiles_flatten.py`):** `u1 profiles flatten` and `u1 profiles sync` now normalize unsupported vendor `"from"` values (such as `"Snapmaker"` in official PETG filament JSON profiles) to `"system"` with a diagnostic warning so CLI slicers no longer reject flattened vendor profiles.

### Changed
- **Snapmaker U1 printer sheet (`printers/snapmaker_u1.md`):** isolated field-tested **Snapmaker Orca 2.4.3** findings (`0.08 mm` + `Arachne` CCW crash → `wall_generator = classic` + `detect_thin_wall = 1`; `tree_slim` + native Scarf Joint Seam `seam_slope_type = contour`, `seam_slope_conditional = 1`; `T0` Toolhead 1 PLA + `T1` Toolhead 2 PETG Zero-Z interface prime-tower trade-off and `0.16 mm` vs `0.12 mm` CLI behavior; vendor `"from": "Snapmaker"` auto-normalization).
- **Release metadata:** bumped to `v0.3.2` across `pyproject.toml`, `src/u1tools/__init__.py`, `PROJECT_INDEX.md`, `README.md`, and `CHANGELOG.md`.

### Verified
- **179 passed, 1 skipped** in `pytest`.
- **47 / 47 (`100%`, `0` safety violations, `0` broken Markdown links)** in `scripts/eval_agent_scenarios.py`.
- 15 live **Snapmaker Orca 2.4.3** forensic slicing runs + `u1 audit-gcode` verification across Hero Head (`0.08` / `0.12 mm`), Body (`0.12` / `0.16` / `0.20 mm` + `T0` PLA / `T1` PETG), CAD Base (`0.20 mm`), Monolithic, and Single-Plate baselines (`ok: true`, `0` floating islands, `0` sub-minimum blocks, `0` lost branches on all 3 plates of the winning Multi-Plate V2 Balanced configuration; physical print tolerance verification remains open).

---

## [0.3.1] — 2027-01-01

Universal forensic G-code auditing, self-contained project `.3mf` CLI slicing, and field-hardened multi-color / fine-layer quality guardrails across all FDM printers and slicers.

### Added
- **Universal forensic layer-by-layer G-code & `.3mf` auditor (`u1 audit-gcode`, `src/u1tools/gcode_audit.py`):**
  - Printer- and slicer-agnostic audit scaling automatically to the active profile's `nozzle_mm` and `bed_mm` (OrcaSlicer, Bambu Studio, PrusaSlicer, Cura, Snapmaker Orca).
  - Detects unsupported floating islands across every layer via 2D raster connectivity, empty model layers, unusual Z steps, prime-tower collisions (`min_tower_clearance_mm`), sub-minimum layer blocks (`< 0.2 × nozzle_mm`), critical slicer log warnings (`Potentially lost branch`, path conflicts), and duplicate/overlapping build items inside `.3mf` archives.
  - Reports per-tool Layer 1 breakdown (`model`, `brim`, `support`, `tower`), `gap_infill_pct`, `support_to_model_ratio_pct`, and per-tool feature extrusions, plus optional `--board` and `--macro-box` 3D orthographic renders of real extruded G-code toolpaths.
- **Self-contained project `.3mf` slicing (`u1 slice --use-project-settings`):**
  - Slices OrcaSlicer / Bambu Studio / Snapmaker Orca project `.3mf` files directly from their embedded `Metadata/project_settings.config` (preserving AMS/MMU/Color Mixing configs and Variable Layer Height `Metadata/layer_heights_profile.txt` without `--load-settings` conflicts).
- **Regression test suite (`tests/test_gcode_audit.py` + `tests/test_gcode_and_slice.py`):**
  - Covers generic non-Snapmaker printers, dynamic nozzle scaling (`0.4 mm` vs `0.6 mm`), floating islands, tower collisions, duplicate `.3mf` items, start-gcode purge lines with long headers and sparse prime-tower Z lag, `--use-project-settings`, debug `SVG/` cleanup, multi-arity array overrides, and Windows `Snapmaker_Orca` detection.

### Changed
- **Clean slicer subprocess isolation (`src/u1tools/slice.py`):** executes CLI slicers with `cwd=out_dir` and removes stray debug `SVG/` directories so the repository root stays clean; `_coerce_override_value` preserves N-element `[standard, high_flow]` process list arity.
- **Windows slicer auto-detection (`src/u1tools/paths.py`):** adds official `Program Files\Snapmaker_Orca\` (underscore) path alongside space-separated and other slicer paths.
- **Universal docs & strict printer-sheet separation:** updated `AGENTS.md`, `docs/KNOWLEDGE.md`, `PROJECT_INDEX.md`, `skills/slicing-orca/SKILL.md`, and `skills/assembling-3mf/SKILL.md` with universal forensic G-code audit, fine multi-color detail (`< 3 × nozzle_mm`), smooth organic dome closure, and clean handoff rules linked to per-machine official docs via `configuring-printer`; isolated Snapmaker Orca `2.4.2 / 2.4.3` specifics cleanly in `printers/snapmaker_u1.md`.
- **Discoverability & packaging metadata (`README.md`, `pyproject.toml`):** refreshed author attribution (**Tiziano Carpentieri**), local + MCP (`Blender Lab MCP`, `Hyper3D Rodin MCP`) positioning, CLI examples, FAQs, and `pyproject.toml` keywords/URLs.

### Verified
- **178 passed, 1 skipped** in `pytest`.
- **47 / 47 (`100%`, `0` safety violations, `0` broken Markdown links)** in `scripts/eval_agent_scenarios.py`.
- Live smoke verification of `u1 audit-gcode` on a 1,051-layer multi-color `0.08 mm` G-code (`ok: true`, `0` floating islands, `0` sub-`0.08 mm` blocks, `0.0%` gap infill).

---

## [0.3.0] — 2026-12-31

Consolidation release for the universal multi-printer architecture of **AnyPrint Agent** — unifying the rebrand, per-machine local printer library, private offline replica comparison, AI 3D & Blender MCP pipelines, marketplace packaging, security hardening, and repeatable AI agent verification while preserving full CLI (`scripts/u1`) and existing installation backward compatibility.

### Added
- **Multi-printer local library & autonomous printer mastery (`u1 discover`, `u1 init --key`, `u1 profile list|use|remove|show|set`):**
  - Store and switch between multiple physical printers under gitignored `.u1/printers/<key>/` with an auto-maintained `.u1/printers/INDEX.md` and per-machine `notes.md` (official manufacturer/slicer/material documentation with dates, hardware/nozzle mods, loaded materials, print outcomes, and open questions).
  - Isolated per-printer credentials (`ANYPRINT_<KEY>_API_KEY`), slicer binaries, flattened slicer profiles (`profiles/local/printers/<key>/`), and bed camera snapshots (`.u1/printers/<key>/last_snapshot.*`).
  - `u1 profile use KEY` emits `switched_from` and `invalidated` (`dfam`, `preview`, `slice`, `gcode`, `preflight`, `print_approval`) so checks and print approvals from one machine are never reused on another.
  - `u1 profile remove KEY` removes inactive printers while protecting the active profile; `u1 profile show` surfaces `key`, `notes`, `notes_exists`, `effective.api_key_env`, and `effective.api_key_configured` without ever echoing secret values.
- **Private offline replica comparison (`u1 compare-views`):**
  - Self-contained offline HTML comparison view (`src/u1tools/compare_views.py`, `src/u1tools/compare_views.html`) for photos, reference renders, and binary STL models in WebGL2 (`--auto-orient`, `--max-dim`, `--lang it|en`, `--embed-originals`).
  - Lossless JPEG segment stripping removes EXIF/GPS/XMP/ICC/COM metadata and post-EOI trailing bytes while keeping multi-photo 12 MP reports compact (~5.8 MB instead of 60–90 MB PNG inflation).
  - Bounding-sphere and aspect-aware WebGL2 projection supports organic sculptures and flat wide mechanical STLs (e.g., `200×200×12 mm` gears) across `FOV 0°–65°` without near/far clipping.
- **Hyper3D Rodin MCP & Blender Lab MCP integrations:**
  - Guided opt-in **Hyper3D Rodin MCP** workflow (`skills/rodin-mcp/SKILL.md`) and automatic MCP/CLI detection in `u1 doctor` and `u1 route`, enabling high-detail organic and photo-to-3D workflows on any PC without an NVIDIA GPU.
  - **Blender 5.1+ / 5.2 LTS & official Blender Lab MCP** detection (`skills/blender-mcp/SKILL.md`) for surgical localized mesh fixes, analytical plinths, and keyed splits.
- **Local GPU multi-view & composite refinement pipelines:**
  - Native camera-aware **Pixal3D MV + MapAnything (Apache-2.0)** (`u1 mv-reconstruct`), P0 objective pinhole evaluator (`u1 eval`), P1 multi-view consistency checker (`u1 mv-check`), and composite **Direct3D-V3** P2 refinement + GPU `fuse-p2`.
  - Lossless hollow solidification (`u1 mesh solidify`), float32 STL pinch-edge resolution, and 7-angle visual inspection (`iso,front,rear,right,left,top,bottom`).
- **Slicer-aware 3-variant optimization & marketplace publish packs:**
  - Process override slicing (`u1 slice --set KEY=VALUE`), Pareto multi-slice comparison (`u1 compare-slices`), and forensic G-code validation (`M83`, `E.xxxx`, `G2/G3` full-height `extrusion_bbox`, floating-island & support-ratio auditing).
  - Standardized marketplace packager `u1 publish-pack` (`skills/publishing-marketplace/SKILL.md`) exporting verified universal STL, 3MF, Etsy-compliant `<= 20 MB` archives, `PRINT_GUIDE.txt`, multi-angle renders, portal readiness checks, and `publish_manifest.json` (`1.0`) while excluding private reports and `.u1/printers/`.
- **Repeatable two-tier AI agent evaluation (`docs/AGENT_EVAL.md`, `scripts/eval_agent_scenarios.py`, `tests/test_agent_eval.py`):**
  - **Level A (Automated deterministic suite):** 6 scenarios × 5 metrics (`47/47`, `0` safety violations, with `--compare-ref <git-ref>` before/after benchmarking).
  - **Level B (Live LLM behavioral protocol):** standardized multi-harness evaluation prompts, rubrics, and JSON scorecard template for post-release field validation across Claude Code, Codex, Antigravity, Cursor, Copilot, and Grok.

### Changed
- **Rebrand to AnyPrint Agent:** updated repository identity, public documentation (`README.md`, `AGENTS.md`, `PROJECT_INDEX.md`, `docs/`, `skills/`), website links (`https://tizianocarpentieri.github.io/anyprint-agent/`), and 3MF `<metadata name="Application">AnyPrint Agent</metadata>`.
- **Backward compatibility preserved:** kept `scripts/u1`, Python package name `agent-stampante-u1`, legacy `.u1/profile.json` (`default` key with `notes_exists` migration hint), and dual-path app discovery (`%LOCALAPPDATA%\AnyPrintAgent\apps` with fallback to `%LOCALAPPDATA%\AgentStampanteU1\apps`).
- **Routing & discovery alignment:** `u1 route` sets `pack: null` for `pixal3d`, `pixal3d-mv`, and `direct3d` (never recommending `setup-pack ai3d-local` for their separate weights), marks `printer_profile` as `blocking: true` when `--need-slice` is requested on an unconfigured workspace, and `u1 doctor` checks all 15 required skills (including `publishing-marketplace`).
- **Snapmaker Orca 2.4.2 compatibility:** UTF-8 BOM profile parsing, automatic Windows CLI retry without crashing `--export-3mf` (`0xC0000005`), and Color Mixing `paint_color` verification notes.

### Security & Reliability Fixes
- **Complete subprocess credential scrubbing:** introduced `sanitized_subprocess_env` in `src/u1tools/paths.py` and enforced it across every subprocess launcher (including `trellis.runtime_env()` and `pixal3d_mv.py`), stripping `PRINTER_API_KEY`, `SNAPMAKER_U1_API_KEY`, `ANYPRINT_*_API_KEY`, `FAL_KEY`, and generic `*_API_KEY`/`*_SECRET`/`*_TOKEN` keys unless explicitly allowlisted for an opt-in cloud worker.
- **Mandatory physical machine & nozzle constraints in `u1 profiles sync`:** resolves full `inherits` chains before selection and validates flattened outputs before commit; rejects explicit wrong-nozzle overrides (e.g., `0.4 mm` on a `0.6 mm` printer), name-vs-JSON `nozzle_diameter` contradictions (direct or inherited), and cross-printer profiles (`@Printer`, `printer_model`, `compatible_printers`, `compatible_printers_condition`), while halting cleanly with `needs_confirmation: true` on genuine ambiguity among compatible candidates.
- **Transactional `u1 profiles sync` with full rollback:** stages and validates all three flattened profiles and `manifest.json` in an isolated temporary directory and snapshots live files + active/archived printer profiles before atomic replacement, restoring the exact previous valid configuration byte-for-byte on any intermediate or commit error.
- **Resilient multi-printer state & strict input validation:** atomic profile writes with temp cleanup, synchronized active/archived `.u1/printers/<key>/profile.json`, non-crashing `inventory()` reporting corrupt sibling directories in `invalid_entries`, isolation of named printers from legacy `SLICER_BIN`/`PRINTER_HOST`, and rejection of empty names, invalid ports, zero extruders, or empty material lists.

### Verified
- **172 / 172** automated `pytest` tests passing (up from 33 in `v0.2.0`).
- **47 / 47** automated Level A AI-agent contract checks passing with **0** safety violations (`12/47` and `10` violations on pre-hardening `2bea9dc`).
- Live browser verification of `u1 compare-views` on 12 MP JPEG photos, EXIF-6 auto-oriented English report, `organic_sculpture.stl`, and flat `200×200×12 mm` `mechanical_gear_200x12.stl` at `FOV 0°` and `65°` (`0` console errors, `0` clipping).

---

## [0.2.0] — 2026-12-07

*(Originally published under `snapmaker_AI_Agent`.)*

### Added
- Multi-printer and multi-slicer architecture (`printers/`): native Snapmaker U1 (`moonraker-u1`, 4 independent toolheads `T0–T3`), dynamic Klipper/Moonraker discovery (`moonraker-generic`), and Slicer-First FDM presets (Bambu Lab, Prusa, Creality, Voron, generic FDM).
- Zero-Python 1-command cross-platform bootstrap (`scripts/bootstrap.ps1`, `scripts/bootstrap.sh`, `scripts/bootstrap.py`) managing Python 3.12 via `uv`, optional OpenSCAD installation, and slicer auto-detection.
- Deterministic DfAM (`u1 dfam`), compliant 3MF Core + `Metadata/model_settings.config` multi-part/multi-color assembly (`u1 assemble` / `u1 handoff`), and auto-flattened slicer profiles (`u1 profiles sync`).
- Three opt-in autonomy levels enforced in code: Level 0 Slicer-First, Level 1 Slice + G-code Validation (`u1 check-gcode`) + LAN Upload (`print=false`), and Level 2 Safety Gate (`u1 printer preflight` + explicit `START PRINT` confirmation).
- Bilingual EN/IT agent-first documentation and 33 passing `pytest` tests across 8 modules.

[0.3.2]: https://github.com/TizianoCarpentieri/AnyPrint-Agent/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/TizianoCarpentieri/AnyPrint-Agent/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/TizianoCarpentieri/AnyPrint-Agent/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/TizianoCarpentieri/AnyPrint-Agent/releases/tag/v0.2.0
