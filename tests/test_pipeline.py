"""Базовые автотесты пайплайна Defilade_ru."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import polib  # noqa: E402
from build import compile_ru_bundle  # noqa: E402
from patterns import PatternSet, auto_patterns  # noqa: E402
from translate_batch import escape_cell, unescape_cell  # noqa: E402
from verify import check_entry_pair, run_verify  # noqa: E402


def test_verify_passes_allow_untranslated() -> None:
    fails, _ = run_verify(ROOT, allow_untranslated=True)
    assert fails == []


def test_placeholder_and_format_checks() -> None:
    assert check_entry_pair("%d MEN LOW", "МАЛО БОЙЦОВ: %d") == []
    assert check_entry_pair("%d TYRE%s BLOWN", "ПРОБИТО ШИН: %d%s") == []
    assert check_entry_pair("[b]READY[/b]", "[b]ГОТОВ[/b]") == []
    assert check_entry_pair("A\nB", "А\nБ") == []
    # Ошибки должны отлавливаться
    assert check_entry_pair("%d MEN", "БОЙЦЫ") != []
    assert check_entry_pair("[b]OK[/b]", "ОК") != []
    assert check_entry_pair("A\nB", "А Б") != []
    assert check_entry_pair("WAIT - READY", "ЖДИ — ГОТОВ") != []


def test_auto_pattern_drops_english_plural_suffix() -> None:
    po = polib.POFile()
    po.append(polib.POEntry(msgctxt="script", msgid="%d TYRE%s BLOWN", msgstr="ПРОБИТО ШИН: %d%s"))
    pats = auto_patterns(po)
    pset = PatternSet(pats)
    assert pset.resolve("1 TYRE BLOWN", {}) == "ПРОБИТО ШИН: 1"
    assert pset.resolve("3 TYRES BLOWN", {}) == "ПРОБИТО ШИН: 3"


def test_tsv_escape_roundtrip() -> None:
    sample = "Line 1\nLine 2\twith\\slash"
    assert unescape_cell(escape_cell(sample)) == sample


def test_compile_bundle_runs() -> None:
    bundle, pats = compile_ru_bundle(ROOT)
    assert bundle["lang"] == "ru"
    assert "files" in bundle["sinks"]
    assert len(pats) >= 20
