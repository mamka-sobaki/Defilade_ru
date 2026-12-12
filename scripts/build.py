"""Сборка русификатора Defilade_ru:
- компиляция data/ru.po + data/patterns.json + data/sinks.json в messages_ru.json и patterns_ru.json;
- загрузка кириллического шрифта NotoSans[wght].ttf (SIL OFL 1.1) в fonts_cache/;
- подготовка распакованной папки dist/stage/defilade_ru/ (для быстрой локальной установки deploy.ps1);
- при наличии dist/hid.dll - проверка DLL и сборка готового архива dist/Defilade_ru-win64-<ver>.zip + SHA256SUMS.txt.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import struct
import sys
import urllib.request
import zipfile
from pathlib import Path

import polib

from patterns import runtime_patterns
from verify import run_verify

ROOT = Path(__file__).resolve().parent.parent
TUTORIAL_JSON = "Assets/Audio/tutorial/tutorial.json"

DOWNLOADS: dict[str, str] = {
    "fonts/NotoSans[wght].ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/notosans/NotoSans%5Bwdth%2Cwght%5D.ttf",
    "licenses/OFL-NotoSans.txt": "https://raw.githubusercontent.com/google/fonts/main/ofl/notosans/OFL.txt",
}


def inspect_pe_imports_and_marker(dll_path: Path) -> tuple[list[str], bool]:
    data = dll_path.read_bytes()
    has_marker = b"defilade_ru_loader_version" in data
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    num_sec = struct.unpack_from("<H", data, pe + 6)[0]
    opt_sz = struct.unpack_from("<H", data, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", data, opt)[0]
    dd_off = opt + (112 if magic == 0x20B else 96)
    imp_rva, _ = struct.unpack_from("<II", data, dd_off + 8)

    secs = []
    sec_off = opt + opt_sz
    for i in range(num_sec):
        s = sec_off + i * 40
        vsz, vrva, rsz, rptr = struct.unpack_from("<IIII", data, s + 8)
        secs.append((vrva, max(vsz, rsz), rptr))

    def rva2off(rva: int) -> int | None:
        for vrva, sz, rptr in secs:
            if vrva <= rva < vrva + sz:
                return rptr + (rva - vrva)
        return None

    off = rva2off(imp_rva)
    dlls: list[str] = []
    if off is not None:
        while True:
            fields = struct.unpack_from("<IIIII", data, off)
            if not any(fields):
                break
            noff = rva2off(fields[3])
            if noff is not None:
                end = data.index(b"\x00", noff)
                dlls.append(data[noff:end].decode("ascii", "replace"))
            off += 20
    return dlls, has_marker


def _gdc_rel(path: str) -> str:
    rel = path.replace("\\", "/")
    return rel[:-3] + ".gdc" if rel.endswith(".gd") else rel


def compile_ru_bundle(root: Path) -> tuple[dict, list[dict]]:
    po = polib.pofile(str(root / "data" / "ru.po"))
    ui: dict[str, str] = {}
    tutorial_clips: dict[str, str] = {}

    for e in po:
        if e.obsolete or "fuzzy" in e.flags or not e.msgstr.strip():
            continue
        ctx = e.msgctxt or "ui"
        if ctx == "ui":
            ui[e.msgid] = e.msgstr
            continue
        if ctx.startswith("script:"):
            ui[_gdc_rel(ctx[len("script:") :]) + "\u0004" + e.msgid] = e.msgstr
            continue
        files = set()
        for file_path, line_or_key in e.occurrences:
            rel = file_path.replace("\\", "/")
            files.add(rel)
            if rel == TUTORIAL_JSON:
                m_clip = re.search(r"tutorial_clip:([^\s]+)", e.comment or "")
                if m_clip:
                    tutorial_clips[m_clip.group(1)] = e.msgstr
                elif line_or_key:
                    tutorial_clips[line_or_key] = e.msgstr
        if files == {TUTORIAL_JSON}:
            continue
        ui["script\u0004" + e.msgid] = e.msgstr
        if any(f.startswith("Assets/Campaign/book/") for f in files) and e.msgid.upper() != e.msgid:
            ui.setdefault("script\u0004" + e.msgid.upper(), e.msgstr.upper())

    # Алиасы в ВЕРХНЕМ РЕГИСТРЕ для строк, которые игра переводит через to_upper() перед отрисовкой
    for k, v in list(ui.items()):
        ctx, sep, mid = k.rpartition("\u0004")
        up = mid.upper()
        if up != mid and not (not sep and "script\u0004" + up in ui):
            ui.setdefault(ctx + sep + up, v.upper() if v == v.upper() else v)

    raw_pats = json.loads((root / "data" / "patterns.json").read_text(encoding="utf-8"))
    pats = [p.bundle() for p in runtime_patterns(raw_pats, "ru", po)]
    sinks = json.loads((root / "data" / "sinks.json").read_text(encoding="utf-8"))
    bundle: dict = {"lang": "ru", "ui": ui, "sinks": sinks}
    if tutorial_clips:
        bundle["tutorial_clips"] = tutorial_clips
    return bundle, pats


def ensure_downloads(root: Path, download: bool) -> dict[str, Path]:
    cache_dir = root / "fonts_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    out: dict[str, Path] = {}
    for rel, url in DOWNLOADS.items():
        dst = cache_dir / rel.replace("/", "_")
        if not dst.exists():
            if not download:
                continue
            print(f"[...] Скачиваю {rel}...")
            req = urllib.request.Request(url, headers={"User-Agent": "Defilade_ru-Builder"})
            part = dst.with_name(dst.name + ".part")
            with urllib.request.urlopen(req, timeout=120) as resp, part.open("wb") as fh:
                shutil.copyfileobj(resp, fh)
            part.replace(dst)
            print(f"[OK] Сохранено в кэш: {dst.name} ({dst.stat().st_size / 1024:.0f} КБ)")
        out[rel] = dst
    return out


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="Сборка пакета русификации Defilade_ru")
    ap.add_argument("--version", default="v0.1.0-dev", help="версия сборки")
    ap.add_argument("--download", action="store_true", help="скачать NotoSans[wght].ttf и лицензию в fonts_cache/")
    ap.add_argument("--allow-untranslated", action="store_true", help="разрешить непереведенные строки (для поэтапного теста)")
    ap.add_argument("--allow-fuzzy", action="store_true", help="разрешить fuzzy-строки")
    ap.add_argument("--skip-verify", action="store_true", help="пропустить verify.py")
    ap.add_argument("--data-only", action="store_true", help="собрать только папку dist/stage/defilade_ru без hid.dll и ZIP")
    args = ap.parse_args()

    if not args.skip_verify:
        fails, warns = run_verify(ROOT, allow_fuzzy=args.allow_fuzzy, allow_untranslated=args.allow_untranslated)
        if fails:
            for f in fails[:30]:
                print(f"FAIL {f}", file=sys.stderr)
            return 1
        print(f"[OK] Проверка качества пройдена (предупреждений: {len(warns)})")

    bundle, pats = compile_ru_bundle(ROOT)
    downloads = ensure_downloads(ROOT, download=args.download)

    stage_root = ROOT / "dist" / "stage" / "defilade_ru"
    if stage_root.exists():
        shutil.rmtree(stage_root)
    shutil.copytree(ROOT / "mod" / "defilade_ru", stage_root)

    (stage_root / "VERSION").write_text(args.version + "\n", encoding="utf-8", newline="\n")
    (stage_root / "messages_ru.json").write_text(
        json.dumps(bundle, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
        newline="\n",
    )
    (stage_root / "patterns_ru.json").write_text(
        json.dumps(pats, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
        newline="\n",
    )

    for rel, cached in downloads.items():
        target = stage_root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(cached, target)

    print(
        f"[OK] Собран runtime в {stage_root} "
        f"(строк: {len(bundle['ui'])}, шаблонов: {len(pats)}, шрифт: {'да' if 'fonts/NotoSans[wght].ttf' in downloads else 'нет'})"
    )

    if args.data_only:
        return 0

    loader_path = ROOT / "dist" / "hid.dll"
    if not loader_path.exists():
        print(
            "[WARN] Файл dist/hid.dll не найден. Папка dist/stage/defilade_ru/ собрана, "
            "но ZIP с загрузчиком не создан. Соберите hid.dll через GitHub Actions и положите в dist/hid.dll.",
            file=sys.stderr,
        )
        return 1

    deps, has_marker = inspect_pe_imports_and_marker(loader_path)
    if not has_marker:
        print("[ERROR] В dist/hid.dll отсутствует маркер defilade_ru_loader_version.", file=sys.stderr)
        return 1
    if [d.upper() for d in deps] != ["KERNEL32.DLL"]:
        print(f"[ERROR] Неожиданные зависимости dist/hid.dll: {deps}", file=sys.stderr)
        return 1

    zip_path = ROOT / "dist" / f"Defilade_ru-win64-{args.version}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(loader_path, "hid.dll")
        for fpath in sorted(stage_root.rglob("*")):
            if fpath.is_file():
                zf.write(fpath, "defilade_ru/" + fpath.relative_to(stage_root).as_posix())
        lic = ROOT / "LICENSE"
        if lic.exists():
            zf.write(lic, "defilade_ru/licenses/LICENSE.txt")

    sha = sha256_file(zip_path)
    sums_path = ROOT / "dist" / "SHA256SUMS.txt"
    sums_path.write_text(f"{sha}  {zip_path.name}\n", encoding="utf-8", newline="\n")
    print(f"[OK] Упакован архив: {zip_path} ({zip_path.stat().st_size / 1024:.0f} КБ)")
    print(f"[OK] SHA-256: {sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
