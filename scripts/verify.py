"""Контроль качества перевода Defilade_ru.

Проверяет:
1. Плейсхолдеры (%s, %d, %.1f, %%, {NAME}) - количество, порядок и имена.
2. BBCode-теги ([b], [/b], [color=...], [url=...]) - точное совпадение набора.
3. Начальные/конечные пробелы и количество переводов строк.
4. Отсутствие длинных тире (— / –) - по правилу проекта используем короткий дефис "-".
5. Все ручные регулярные шаблоны из data/patterns.json и их match/no_match тесты.
6. Автошаблоны из data/ru.po (отсутствие конфликтов и битых замен).
7. Предупреждения по длине коротких HUD/UI строк (помогают отловить выход за рамки).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import polib

from patterns import PH_RE, PatternSet, runtime_patterns

ROOT = Path(__file__).resolve().parent.parent

BBCODE_RE = re.compile(r"\[/?(?:b|i|u|s|code|center|right|left|fill|indent|url|img|font|font_size|color|bgcolor|fgcolor|outline_size|outline_color|table|cell|ul|ol|p|hint|lb|rb)(?:=[^\]]+)?\]")
LONG_DASH_RE = re.compile(r"[—–]")


def extract_placeholders(text: str) -> tuple[list[str], list[str]]:
    """Возвращает (список %-плейсхолдеров в порядке появления, отсортированный список {NAME})."""
    pcts: list[str] = []
    braces: list[str] = []
    for m in PH_RE.finditer(text):
        whole = m.group(0)
        if whole == "%%":
            pcts.append("%%")
        elif m.group(5) is not None:
            braces.append("{" + m.group(5) + "}")
        else:
            pcts.append(whole)
    return pcts, sorted(braces)


def extract_bbcode(text: str) -> Counter[str]:
    return Counter(BBCODE_RE.findall(text))


def check_entry_pair(msgid: str, msgstr: str, ctx: str = "") -> list[str]:
    """Проверяет одну пару (оригинал, перевод). Возвращает список ошибок."""
    errs: list[str] = []
    if not msgstr:
        return errs

    src_pct, src_br = extract_placeholders(msgid)
    dst_pct, dst_br = extract_placeholders(msgstr)
    if src_pct != dst_pct:
        errs.append(f"плейсхолдеры % не совпадают: ожидалось {src_pct}, получено {dst_pct}")
    if src_br != dst_br:
        errs.append(f"плейсхолдеры {{}} не совпадают: ожидалось {src_br}, получено {dst_br}")

    src_bb = extract_bbcode(msgid)
    dst_bb = extract_bbcode(msgstr)
    if src_bb != dst_bb:
        errs.append(f"BBCode не совпадает: ожидалось {dict(src_bb)}, получено {dict(dst_bb)}")

    if msgid.count("\n") != msgstr.count("\n"):
        errs.append(f"число переносов строк \\n не совпадает ({msgid.count(chr(10))} vs {msgstr.count(chr(10))})")

    src_lead = len(msgid) - len(msgid.lstrip(" \t"))
    dst_lead = len(msgstr) - len(msgstr.lstrip(" \t"))
    src_trail = len(msgid) - len(msgid.rstrip(" \t"))
    dst_trail = len(msgstr) - len(msgstr.rstrip(" \t"))
    if (src_lead > 0) != (dst_lead > 0) or (src_trail > 0) != (dst_trail > 0):
        errs.append("не совпадают ведущие или хвостовые пробелы")

    if LONG_DASH_RE.search(msgstr) and not LONG_DASH_RE.search(msgid):
        errs.append("обнаружено длинное тире (используйте короткий дефис '-')")

    return errs


def run_verify(
    root: Path,
    allow_fuzzy: bool = False,
    allow_untranslated: bool = False,
) -> tuple[list[str], list[str]]:
    fails: list[str] = []
    warns: list[str] = []

    po_path = root / "data" / "ru.po"
    if not po_path.exists():
        return [f"не найден файл {po_path}"], warns

    po = polib.pofile(str(po_path))
    translated = 0
    untranslated = 0
    fuzzy_cnt = 0
    exact_lookup: dict[str, str] = {}

    for e in po:
        if e.obsolete:
            continue
        ctx = e.msgctxt or "ui"
        if "fuzzy" in e.flags:
            fuzzy_cnt += 1
            if not allow_fuzzy:
                fails.append(f"[fuzzy] ({ctx}) {e.msgid!r}")
            continue
        if not e.msgstr.strip():
            untranslated += 1
            if not allow_untranslated:
                fails.append(f"[untranslated] ({ctx}) {e.msgid!r}")
            continue
        translated += 1
        exact_lookup[e.msgid] = e.msgstr

        for err in check_entry_pair(e.msgid, e.msgstr, ctx):
            fails.append(f"[format] ({ctx}) {e.msgid!r} -> {err}")

        # Предупреждение по длине для коротких кнопок/меток
        if len(e.msgid) <= 24 and "\n" not in e.msgid and len(e.msgstr) > max(len(e.msgid) * 1.9, len(e.msgid) + 10):
            warns.append(f"[wide] ({ctx}) {e.msgid!r} ({len(e.msgid)}) -> {e.msgstr!r} ({len(e.msgstr)})")

    # Проверка data/patterns.json
    pat_path = root / "data" / "patterns.json"
    if not pat_path.exists():
        fails.append(f"не найден файл {pat_path}")
        return fails, warns

    raw_pats = json.loads(pat_path.read_text(encoding="utf-8"))
    pats = runtime_patterns(raw_pats, "ru", po)
    pset = PatternSet(pats)

    for idx, item in enumerate(raw_pats):
        pid = item.get("id", f"#{idx}")
        repl = item.get("replace_ru", "")
        if not repl:
            fails.append(f"[pattern:{pid}] отсутствует replace_ru")
            continue
        if LONG_DASH_RE.search(repl):
            fails.append(f"[pattern:{pid}] длинное тире в replace_ru: {repl!r}")
        tests = item.get("tests", {})
        for tc in tests.get("match", []):
            inp = tc["in"]
            expected = tc["ru"]
            local_lookup = dict(exact_lookup)
            local_lookup.update(tc.get("lookup", {}))
            got = pset.resolve(inp, local_lookup)
            if got != expected:
                fails.append(f"[pattern:{pid}] match failed: {inp!r} -> {got!r}, ожидалось {expected!r}")
        for nm in tests.get("no_match", []):
            # Проверяем конкретный шаблон, что он не срабатывает на no_match
            rx = re.compile(item["regex"])
            pref = item.get("prefix", "")
            cont = item.get("contains", "")
            if (not pref or nm.startswith(pref)) and (not cont or cont in nm) and rx.search(nm):
                fails.append(f"[pattern:{pid}] no_match ошибочно совпал: {nm!r}")

    # Проверка автошаблонов (компиляция и самопопадание)
    for i, p in enumerate(pats):
        if p.sample:
            hit = pset.first_hit(p.sample)
            if hit != i:
                warns.append(f"[auto-pattern] шаблон {p.src!r} перехвачен другим шаблоном #{hit}")

    # Проверка sinks.json
    sinks_path = root / "data" / "sinks.json"
    if not sinks_path.exists():
        fails.append(f"не найден файл {sinks_path}")
    else:
        try:
            sinks = json.loads(sinks_path.read_text(encoding="utf-8"))
            if not sinks.get("files"):
                fails.append("[sinks] пустой список files")
        except Exception as exc:
            fails.append(f"[sinks] ошибка JSON: {exc}")

    return fails, warns


def main() -> int:
    ap = argparse.ArgumentParser(description="Проверка качества перевода Defilade_ru")
    ap.add_argument("--allow-fuzzy", action="store_true", help="не считать fuzzy-записи ошибкой")
    ap.add_argument("--allow-untranslated", action="store_true", help="разрешить непереведенные строки (для поэтапной работы)")
    ap.add_argument("--show-warnings", action="store_true", help="показать предупреждения (например длинные кнопки)")
    args = ap.parse_args()

    fails, warns = run_verify(ROOT, allow_fuzzy=args.allow_fuzzy, allow_untranslated=args.allow_untranslated)
    if args.show_warnings and warns:
        for w in warns[:50]:
            print(f"WARN {w}")
        if len(warns) > 50:
            print(f"... еще {len(warns) - 50} предупреждений")

    if fails:
        for f in fails[:50]:
            print(f"FAIL {f}", file=sys.stderr)
        if len(fails) > 50:
            print(f"... еще {len(fails) - 50} ошибок", file=sys.stderr)
        print(f"\n[FAIL] Ошибок: {len(fails)}, предупреждений: {len(warns)}", file=sys.stderr)
        return 1

    print(f"[OK] Проверка пройдена (ошибок: 0, предупреждений: {len(warns)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
