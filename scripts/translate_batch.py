"""Инструмент работы с партиями (батчами) перевода Defilade_ru.

Поддерживает поэтапную локализацию (Этап 1: меню/настройки/обучение/основной HUD;
Этап 2: радиопереговоры и остальные строки до 100%) и удобный формат TSV,
который одинаково хорошо подходит для ИИ-агента и для ручной правки в Excel/редакторе.

Примеры:
  uv run scripts/translate_batch.py status
  uv run scripts/translate_batch.py export --stage 1 --batch-size 100 --out temp/batches
  uv run scripts/translate_batch.py import temp/batches/batch_001.tsv
  uv run scripts/translate_batch.py sync-pot
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

import polib

from verify import check_entry_pair

ROOT = Path(__file__).resolve().parent.parent

# Ключевые файлы Этапа 1 (обучение и боевой HUD) в дополнение ко всем строкам msgctxt="ui"
STAGE1_SCRIPT_FILES = {
    "scripts/ui/menu.gd",
    "scripts/ui/tutorial.gd",
    "scripts/ui/ui_guide.gd",
    "scripts/ui/coach.gd",
    "scripts/ui/command_wheel.gd",
    "scripts/ui/command.gd",
    "scripts/ui/hover_plate.gd",
    "scripts/ui/trench_bar.gd",
    "scripts/ui/army_bar.gd",
    "scripts/ui/key_tips.gd",
    "scripts/ui/report_guide.gd",
    "scripts/ui/dossier.gd",
    "scripts/ui/build_ring.gd",
    "scripts/ui/lobby_parts.gd",
    "scripts/ui/patch_notes_view.gd",
    "scripts/ui/unit_badge.gd",
    "scripts/ui/unit_marks.gd",
    "scripts/ui/site_tags.gd",
    "scripts/ui/rts_radar.gd",
    "scripts/weapons/fpv_pilot.gd",
    "scripts/weapons/scope_view.gd",
    "scripts/modes/first_battle_lines.gd",
}


def is_stage1(entry: polib.POEntry) -> bool:
    ctx = entry.msgctxt or "ui"
    if ctx == "ui" or ctx.startswith("script:"):
        return True
    for fpath, _ in entry.occurrences:
        rel = fpath.replace("\\", "/")
        if rel in STAGE1_SCRIPT_FILES:
            return True
    return False


def load_glossary(root: Path) -> list[tuple[str, str, re.Pattern]]:
    gpath = root / "glossary" / "terms.tsv"
    if not gpath.exists():
        return []
    out: list[tuple[str, str, re.Pattern]] = []
    with gpath.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        for row in reader:
            en = (row.get("en") or "").strip()
            ru = (row.get("ru") or "").strip()
            if not en or not ru:
                continue
            rx = re.compile(r"\b" + re.escape(en) + r"\b", re.IGNORECASE)
            out.append((en, ru, rx))
    return out


def glossary_hints(text: str, glossary: list[tuple[str, str, re.Pattern]]) -> str:
    hits = [f"{en}={ru}" for en, ru, rx in glossary if rx.search(text)]
    return "; ".join(hits[:6])


def escape_cell(s: str) -> str:
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\r", "").replace("\n", "\\n")


def unescape_cell(s: str) -> str:
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        if s[i] == "\\" and i + 1 < n:
            nxt = s[i + 1]
            if nxt == "n":
                out.append("\n")
                i += 2
                continue
            if nxt == "t":
                out.append("\t")
                i += 2
                continue
            if nxt == "\\":
                out.append("\\")
                i += 2
                continue
        out.append(s[i])
        i += 1
    return "".join(out)


def cmd_status(args: argparse.Namespace) -> int:
    po = polib.pofile(str(ROOT / "data" / "ru.po"))
    total = done = fuzzy = 0
    s1_total = s1_done = 0
    s2_total = s2_done = 0
    by_group: Counter[str] = Counter()
    by_group_done: Counter[str] = Counter()

    for e in po:
        if e.obsolete:
            continue
        total += 1
        is_done = bool(e.msgstr.strip()) and "fuzzy" not in e.flags
        if "fuzzy" in e.flags:
            fuzzy += 1
        if is_done:
            done += 1
        if is_stage1(e):
            s1_total += 1
            if is_done:
                s1_done += 1
        else:
            s2_total += 1
            if is_done:
                s2_done += 1

        occ = e.occurrences[0][0].replace("\\", "/") if e.occurrences else "(no file)"
        parts = occ.split("/")
        grp = "/".join(parts[:2]) if len(parts) >= 2 else occ
        by_group[grp] += 1
        if is_done:
            by_group_done[grp] += 1

    pct = (done / total * 100.0) if total else 0.0
    s1_pct = (s1_done / s1_total * 100.0) if s1_total else 0.0
    s2_pct = (s2_done / s2_total * 100.0) if s2_total else 0.0

    print(f"Всего строк:  {done} / {total} ({pct:.1f}%), fuzzy: {fuzzy}")
    print(f"  Этап 1 (UI + обучение + HUD):  {s1_done} / {s1_total} ({s1_pct:.1f}%)")
    print(f"  Этап 2 (радио и остальное):    {s2_done} / {s2_total} ({s2_pct:.1f}%)")
    print("\nРазбивка по разделам:")
    for grp, cnt in by_group.most_common():
        d = by_group_done[grp]
        print(f"  {grp:<22} {d:>5} / {cnt:<5} ({d / cnt * 100:5.1f}%)")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    po = polib.pofile(str(ROOT / "data" / "ru.po"))
    glossary = load_glossary(ROOT)
    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    selected: list[polib.POEntry] = []
    for e in po:
        if e.obsolete:
            continue
        if not args.include_translated and e.msgstr.strip() and "fuzzy" not in e.flags:
            continue
        if args.stage == "1" and not is_stage1(e):
            continue
        if args.stage == "2" and is_stage1(e):
            continue
        if args.filter_file:
            occ_str = " ".join(f.replace("\\", "/") for f, _ in e.occurrences)
            if args.filter_file not in occ_str:
                continue
        selected.append(e)

    # Сортируем: сначала ui, потом по имени файла для лучшего контекста при переводе
    selected.sort(key=lambda e: (0 if (e.msgctxt or "ui") == "ui" else 1, e.occurrences[0][0] if e.occurrences else "", e.msgid))

    if not selected:
        print("Нет строк для экспорта по заданным фильтрам.")
        return 0

    bs = args.batch_size
    written_files = 0
    for start in range(0, len(selected), bs):
        chunk = selected[start : start + bs]
        written_files += 1
        fname = out_dir / f"stage{args.stage}_batch_{written_files:03d}.tsv"
        with fname.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write("ctx\toccurrences\ten\tru\tglossary\n")
            for e in chunk:
                ctx = e.msgctxt or "ui"
                occ = ",".join(f"{f.replace(chr(92), '/')}" for f, _ in e.occurrences[:3])
                en = escape_cell(e.msgid)
                ru = escape_cell(e.msgstr)
                hints = glossary_hints(e.msgid, glossary)
                fh.write(f"{ctx}\t{occ}\t{en}\t{ru}\t{hints}\n")

    print(f"[OK] Экспортировано {len(selected)} строк в {written_files} файл(ов): {out_dir}")
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    po_path = ROOT / "data" / "ru.po"
    po = polib.pofile(str(po_path))
    index: dict[tuple[str, str], polib.POEntry] = {}
    for e in po:
        if e.obsolete:
            continue
        index[(e.msgctxt or "ui", e.msgid)] = e

    updated = 0
    skipped = 0
    errors: list[str] = []

    for raw_path in args.files:
        p = Path(raw_path)
        if not p.is_absolute():
            p = ROOT / p
        if not p.exists():
            errors.append(f"файл не найден: {p}")
            continue
        with p.open("r", encoding="utf-8-sig", newline="") as fh:
            lines = fh.read().splitlines()
        if not lines:
            continue
        header = lines[0].split("\t")
        try:
            i_ctx = header.index("ctx")
            i_en = header.index("en")
            i_ru = header.index("ru")
        except ValueError:
            errors.append(f"{p.name}: в заголовке TSV должны быть колонки ctx, en, ru")
            continue

        for ln_no, line in enumerate(lines[1:], start=2):
            if not line.strip():
                continue
            cols = line.split("\t")
            if len(cols) <= max(i_ctx, i_en, i_ru):
                errors.append(f"{p.name}:{ln_no}: недостаточно колонок")
                continue
            ctx = cols[i_ctx].strip() or "ui"
            en = unescape_cell(cols[i_en])
            ru = unescape_cell(cols[i_ru])
            if not ru.strip():
                skipped += 1
                continue
            entry = index.get((ctx, en))
            if entry is None:
                errors.append(f"{p.name}:{ln_no}: строка не найдена в ru.po: ({ctx}) {en!r}")
                continue
            pair_errs = check_entry_pair(en, ru, ctx)
            if pair_errs:
                for pe in pair_errs:
                    errors.append(f"{p.name}:{ln_no}: {en!r} -> {pe}")
                continue
            if entry.msgstr != ru or "fuzzy" in entry.flags:
                entry.msgstr = ru
                if "fuzzy" in entry.flags:
                    entry.flags.remove("fuzzy")
                updated += 1

    if errors:
        for err in errors[:40]:
            print(f"ERROR {err}", file=sys.stderr)
        if len(errors) > 40:
            print(f"... еще {len(errors) - 40} ошибок", file=sys.stderr)
        print("\n[ABORT] Импорт отменен из-за ошибок формата. Исправьте их и повторите.", file=sys.stderr)
        return 1

    po.save(str(po_path))
    print(f"[OK] Обновлено строк в data/ru.po: {updated} (пропущено пустых: {skipped})")
    return 0


def cmd_sync_pot(args: argparse.Namespace) -> int:
    pot_path = ROOT / "data" / "defilade.pot"
    po_path = ROOT / "data" / "ru.po"
    pot = polib.pofile(str(pot_path))
    po = polib.pofile(str(po_path))
    before = len([e for e in po if not e.obsolete])
    po.merge(pot)
    po.save(str(po_path))
    after = len([e for e in po if not e.obsolete])
    fuzzy = len([e for e in po if not e.obsolete and "fuzzy" in e.flags])
    print(f"[OK] Синхронизировано data/ru.po с data/defilade.pot: было {before}, стало {after}, fuzzy: {fuzzy}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Управление партиями перевода Defilade_ru")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_st = sub.add_parser("status", help="показать прогресс перевода по этапам и разделам")
    p_st.set_defaults(func=cmd_status)

    p_ex = sub.add_parser("export", help="экспортировать непереведенные строки в TSV-партии")
    p_ex.add_argument("--stage", choices=["1", "2", "all"], default="1", help="этап: 1 (UI+обучение+HUD), 2 (остальное), all")
    p_ex.add_argument("--batch-size", type=int, default=100, help="сколько строк в одном файле (по умолчанию 100)")
    p_ex.add_argument("--out", default="temp/batches", help="папка для сохранения TSV-файлов")
    p_ex.add_argument("--filter-file", default="", help="опциональный фильтр по пути файла игры (например tutorial.gd)")
    p_ex.add_argument("--include-translated", action="store_true", help="включать уже переведенные строки")
    p_ex.set_defaults(func=cmd_export)

    p_im = sub.add_parser("import", help="импортировать переведенные TSV-файлы в data/ru.po")
    p_im.add_argument("files", nargs="+", help="пути к TSV-файлам")
    p_im.set_defaults(func=cmd_import)

    p_sy = sub.add_parser("sync-pot", help="обновить data/ru.po из нового data/defilade.pot после патча игры")
    p_sy.set_defaults(func=cmd_sync_pot)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
