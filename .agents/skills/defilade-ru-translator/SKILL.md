---
name: defilade-ru-translator
description: >-
  Use this skill whenever translating, reviewing, verifying, building, or deploying
  the Russian localization for the game Defilade in C:\Users\nik82\Projects\Defilade_ru
  (including exporting/importing TSV batches, updating glossary/terms.tsv, running verify.py,
  or troubleshooting missing strings).
---

# Defilade_ru Translation Skill

This skill governs all translation and localization workflow tasks for the tactical RTS game **Defilade** (`C:\Users\nik82\Projects\Defilade_ru`).

## Project Locations

- **Project root**: `C:\Users\nik82\Projects\Defilade_ru`
- **Steam game folder**: `C:\Program Files (x86)\Steam\steamapps\common\Defilade Demo`
- **Source of truth**: `data/ru.po`, `data/patterns.json`, `glossary/terms.tsv`
- **Style & technical rules**: `docs/translation-guide.md`
- **Roadmap**: `docs/PLAN.md`

## Standard Batch Translation Workflow

1. **Check progress**:
   ```powershell
   cd C:\Users\nik82\Projects\Defilade_ru
   uv run scripts/translate_batch.py status
   ```
2. **Export untranslated strings** (Stage 1 first: UI + tutorial + core HUD; Stage 2 second: radio + remaining):
   ```powershell
   uv run scripts/translate_batch.py export --stage 1 --batch-size 100 --out temp/batches
   ```
3. **Translate a batch TSV file** (`ctx | occurrences | en | ru | glossary`):
   - Read `glossary/terms.tsv` and `docs/translation-guide.md` before translating if not already in context.
   - Fill ONLY the `ru` column (4th tab-separated column). Keep `ctx`, `occurrences`, `en`, and `glossary` untouched.
   - Keep `\n`, `\t`, and `\\` escaped exactly as in the `en` column.
   - Never use em-dashes or en-dashes (`—`, `–`); always use short hyphen `-`.
   - Keep all `%s`, `%d`, `%.1f`, `%%`, `{NAME}` placeholders and BBCode tags (`[b]`, `[color=...]`, etc.) exact and in the same order.
   - For English plural-suffix templates like `%d TYRE%s BLOWN`, keep `%s` in the translation (it is auto-dropped at runtime) and phrase the Russian string to be grammatically valid for any number (e.g. `ПРОБИТО ШИН: %d%s`).
   - Follow military naming rules:
     - Soviet/Russian vehicles & weapons in Cyrillic (`Т-72`, `Т-90`, `БМП-2`, `БТР-80`, `МТ-ЛБ`, `ТОС-1А`, `АК-74`, `РПГ`).
     - Western/NATO vehicles & weapons in original Latin (`Leopard 2A4`, `M2 Bradley`, `Bradley`, `Stryker`, `Javelin`).
     - General military terms in authentic Russian (`ATGM -> ПТУР`, `IFV -> БМП`, `APC -> БТР`, `MBT -> ОБТ`, `IED -> СВУ`, `Suppression -> Подавление`, `Medevac -> Медэвакуация`).
     - Preserve ALL CAPS for uppercase HUD/button strings, keep button labels concise to avoid UI overflow.
     - Keep keyboard keys (`ESC`, `TAB`, `W A S D`, `F1`-`F12`), brand names (`Defilade`, `RBGames`, `Steam`), and non-player debug/technical strings untranslated.
4. **Import translated batch(es) into `data/ru.po`**:
   ```powershell
   uv run scripts/translate_batch.py import temp/batches/stage1_batch_001.tsv
   ```
   If `import` reports format errors, fix the offending rows in the TSV and re-run `import`.
5. **Run verification**:
   ```powershell
   uv run scripts/verify.py --allow-untranslated --show-warnings
   ```
   (Drop `--allow-untranslated` once translation reaches 100%.)
6. **Build & deploy to Steam game folder for live testing**:
   ```powershell
   uv run scripts/build.py --download --allow-untranslated --data-only
   .\scripts\deploy.ps1
   ```
   (Drop `--data-only` if `dist\hid.dll` is present and you want a full release ZIP.)

## When Strings Are Missing In-Game

1. Set `log_missing = true` in `<GameDir>\defilade_ru\config.cfg`.
2. Play through the untranslated screen/flow and close the game.
3. Inspect `%APPDATA%\Godot\app_userdata\Defilade\defilade_ru\misses_ru.tsv`.
4. Add missing static strings to `data/ru.po` or dynamic composed strings to `data/patterns.json` (with `match` and `no_match` tests), then re-run `verify.py` and `build.py`.
