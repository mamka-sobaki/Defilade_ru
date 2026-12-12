"""Генерация и проверка регулярных шаблонов для Defilade_ru.

Игра собирает динамические строки из английских шаблонов (например "3 TYRES BLOWN")
до вывода на экран. Этот модуль объединяет ручные шаблоны из data/patterns.json
с автошаблонами, сгенерированными из переведенных строк data/ru.po с плейсхолдерами.
Порядок поиска полностью совпадает с mod/defilade_ru/translator.gd.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from dataclasses import replace as dc_replace

import polib

PH_RE = re.compile(r"%%|%([-+0]*)(\d+|\*)?(?:\.(\d+|\*))?([scdoxXfv])|\{([a-zA-Z0-9_]+)\}")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z']*")
CYR_RE = re.compile(r"[\u0400-\u04ff]")
SEG_RE = re.compile(r"[.!?;:][ \t\n\r\f\v]+")
_LETTER = re.compile(r"[A-Za-z]")

TEXT, NUM, DROP = "text", "num", "drop"


@dataclass
class _Tok:
    lit: str = ""
    kind: str = ""
    rx: str = ""
    group: int = 0
    sample: str = ""
    slot: str = ""


@dataclass
class Pattern:
    regex: str
    replace: str
    key: str = ""
    prefix: str = ""
    contains: str = ""
    src: str = ""
    mid: int = -1
    sample: str = ""
    compiled: re.Pattern = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.compiled = re.compile(self.regex)

    def bundle(self) -> dict:
        return {
            "regex": self.regex,
            "replace": self.replace,
            "key": self.key,
            "prefix": self.prefix,
            "contains": self.contains,
        }


def skip_patterns(src: str) -> bool:
    """Синхронно с translator.gd: строки на кириллице без латинских слов не прогоняем через шаблоны."""
    return CYR_RE.search(src) is not None and WORD_RE.search(src) is None


def expand(replace: str, m: re.Match, lookup) -> str | None:
    """Применяет шаблон замены: $tN переводит группу (фоллбэк - оригинал), $TN требует перевода, $N подставляет как есть."""
    get = lookup if callable(lookup) else (lambda s: lookup.get(s, ""))
    out = replace
    for gi in range(m.re.groups, 0, -1):
        grp = m.group(gi) or ""
        if f"$t{gi}" in out:
            out = out.replace(f"$t{gi}", get(grp) or grp)
        if f"$T{gi}" in out:
            v = get(grp)
            if not v:
                return None
            out = out.replace(f"$T{gi}", v)
        out = out.replace(f"${gi}", grp)
    return out


def _tokenize(msgid: str, frag: bool = False) -> tuple[list[_Tok], int] | None:
    toks: list[_Tok] = []
    slots: dict[str, int] = {}
    groups = 0
    pos = 0
    for m in PH_RE.finditer(msgid):
        if m.start() > pos:
            toks.append(_Tok(lit=msgid[pos : m.start()]))
        pos = m.end()
        whole = m.group(0)
        if whole == "%%":
            toks.append(_Tok(lit="%"))
            continue
        name = m.group(5)
        if name is not None:
            if name in slots:
                toks.append(_Tok(kind=TEXT, rx=f"\\{slots[name]}", group=slots[name], sample=f"Q{name}", slot=name))
                continue
            groups += 1
            slots[name] = groups
            toks.append(_Tok(kind=TEXT, rx="(.+?)", group=groups, sample=f"Q{name}", slot=name))
            continue
        width, prec, conv = m.group(2), m.group(3), m.group(4)
        if width == "*" or prec == "*":
            return None
        groups += 1
        pad = r"\s*" if width else ""
        prev = toks[-1].lit[-1:] if toks and not toks[-1].kind else ""
        if conv == "s":
            if _LETTER.fullmatch(prev or "_"):
                if frag:
                    toks.append(_Tok(kind=TEXT, rx=r"(\W.*?)", group=groups, sample=" QX"))
                else:
                    # Английский суффикс множественного числа (TYRE%s, LORR%s) - в русском шаблоне отбрасывается
                    toks.append(_Tok(kind=DROP, rx="([A-Za-z]{0,3})", group=groups, sample="s"))
            elif prev == "=":
                toks.append(_Tok(kind=NUM, rx="(.+?)", group=groups, sample="#abc"))
            else:
                toks.append(_Tok(kind=TEXT, rx=f"{pad}(.*?){pad}", group=groups, sample="QX"))
        elif conv in "do":
            toks.append(_Tok(kind=NUM, rx=f"{pad}([-+]?\\d+)", group=groups, sample="7"))
        elif conv in "xX":
            toks.append(_Tok(kind=NUM, rx=f"{pad}([0-9a-fA-F]+)", group=groups, sample="7"))
        elif conv == "f":
            p = int(prec) if prec is not None else 6
            num = f"\\d+\\.\\d{{{p}}}" if p else "\\d+"
            toks.append(_Tok(kind=NUM, rx=f"{pad}([-+]?{num})", group=groups, sample="1." + "5" * p if p else "2"))
        elif conv == "c":
            toks.append(_Tok(kind=NUM, rx="(.)", group=groups, sample="q"))
        else:
            toks.append(_Tok(kind=NUM, rx="(.+?)", group=groups, sample="(1, 2)"))
    if pos < len(msgid):
        toks.append(_Tok(lit=msgid[pos:]))
    return toks, groups


def _key_words(toks: list[_Tok]) -> list[str]:
    out: list[str] = []
    for i, t in enumerate(toks):
        if t.kind:
            continue
        prev_kind = toks[i - 1].kind if i > 0 else ""
        next_kind = toks[i + 1].kind if i + 1 < len(toks) else ""
        for m in WORD_RE.finditer(t.lit):
            left_ok = (m.start() > 0 and t.lit[m.start() - 1] != "'") or (m.start() == 0 and prev_kind in ("", NUM))
            right_ok = m.end() < len(t.lit) or next_kind in ("", NUM)
            if left_ok and right_ok:
                out.append(m.group(0))
    return out


def _replacement(msgstr: str, toks: list[_Tok]) -> str | None:
    pct = [t for t in toks if t.kind and not t.slot]
    slots = {t.slot: t.group for t in toks if t.slot}
    out: list[str] = []
    pos = 0
    k = 0
    for m in PH_RE.finditer(msgstr):
        out.append(msgstr[pos : m.start()])
        pos = m.end()
        if m.group(0) == "%%":
            out.append("%")
            continue
        name = m.group(5)
        if name is not None:
            if name not in slots:
                return None
            out.append(f"$t{slots[name]}")
            continue
        if k >= len(pct):
            return None
        t = pct[k]
        k += 1
        if t.kind == DROP:
            continue
        out.append(f"$t{t.group}" if t.kind == TEXT else f"${t.group}")
    out.append(msgstr[pos:])
    if k != len(pct):
        return None
    return "".join(out)


def auto_patterns(po: polib.POFile) -> list[Pattern]:
    raw: list[tuple[int, str, list[_Tok], str, str]] = []
    seen: set[str] = set()
    for e in po:
        if e.obsolete or "fuzzy" in e.flags or not e.msgstr or e.msgstr == e.msgid or "$" in e.msgstr:
            continue
        if (e.msgctxt or "") not in ("ui", "script") or not PH_RE.search(e.msgid):
            continue
        for frag in (False, True):
            parsed = _tokenize(e.msgid, frag)
            if parsed is None:
                break
            toks, groups = parsed
            if frag and not any(t.rx == r"(\W.*?)" for t in toks):
                break
            if groups == 0:
                break
            lit = "".join(t.lit for t in toks if not t.kind)
            letters = len(_LETTER.findall(lit))
            has_text = any(t.kind == TEXT for t in toks)
            if letters == 0 or (has_text and (letters < 2 or len(lit.replace(" ", "")) < 3)):
                break
            repl = _replacement(e.msgstr, toks)
            if repl is None:
                continue
            rx = "^" + "".join(t.rx if t.kind else re.escape(t.lit) for t in toks) + "$"
            if rx in seen:
                continue
            seen.add(rx)
            raw.append((len(lit), rx, toks, repl, e.msgid))

    df = Counter(w for r in raw for w in set(_key_words(r[2])))
    out: list[Pattern] = []
    upper: list[tuple[str, list[_Tok], str]] = []
    for _, rx, toks, repl, msgid in sorted(raw, key=lambda r: (-r[0], r[4])):
        words = _key_words(toks)
        key = min(words, key=lambda w: (df[w], -len(w))) if words else ""
        sample = "".join(t.sample if t.kind else t.lit for t in toks)
        out.append(Pattern(regex=rx, replace=repl, key=key, src=msgid, sample=sample))
        up = [t if t.kind else dc_replace(t, lit=t.lit.upper()) for t in toks]
        urx = "^" + "".join(t.rx if t.kind else re.escape(t.lit) for t in up) + "$"
        if urx not in seen:
            seen.add(urx)
            upper.append((urx, up, repl))
    udf = Counter(w for r in upper for w in set(_key_words(r[1])))
    for urx, up, repl in upper:
        words = _key_words(up)
        out.append(Pattern(regex=urx, replace=repl, key=min(words, key=lambda w: (udf[w], -len(w))) if words else ""))
    return out


def manual_patterns(raw: list[dict], lang: str = "ru") -> list[Pattern]:
    return [
        Pattern(
            regex=item["regex"],
            replace=item[f"replace_{lang}"],
            key=item.get("key", ""),
            prefix=item.get("prefix", ""),
            contains=item.get("contains", ""),
            mid=i,
        )
        for i, item in enumerate(raw)
        if item.get(f"replace_{lang}")
    ]


def runtime_patterns(raw: list[dict], lang: str, po: polib.POFile) -> list[Pattern]:
    man = manual_patterns(raw, lang)
    return [p for p in man if not raw[p.mid].get("last")] + auto_patterns(po) + [p for p in man if raw[p.mid].get("last")]


class PatternSet:
    """Python-версия сопоставления шаблонов из translator.gd для автотестов verify.py."""

    def __init__(self, pats: list[Pattern]) -> None:
        self.pats = pats
        self.by_key: dict[str, list[int]] = {}
        self.rest: list[int] = []
        for i, p in enumerate(pats):
            (self.by_key.setdefault(p.key, []) if p.key else self.rest).append(i)

    def _matches(self, src: str):
        if skip_patterns(src):
            return
        idx = set(self.rest)
        for w in WORD_RE.findall(src):
            idx.update(self.by_key.get(w, ()))
        for i in sorted(idx):
            p = self.pats[i]
            if p.prefix and not src.startswith(p.prefix):
                continue
            if p.contains and p.contains not in src:
                continue
            m = p.compiled.search(src)
            if m:
                yield i, m

    def first_hit(self, src: str, exact: dict[str, str] | None = None) -> int | None:
        for i, m in self._matches(src):
            if exact is None or expand(self.pats[i].replace, m, lambda s: self.resolve(s, exact, 1)):
                return i
        return None

    def resolve(self, src: str, exact: dict[str, str], depth: int = 0) -> str:
        hit = exact.get(src, "")
        if hit or depth > 2 or not src or skip_patterns(src):
            return hit
        for i, m in self._matches(src):
            out = expand(self.pats[i].replace, m, lambda s: self.resolve(s, exact, depth + 1))
            if out:
                return out
        if depth == 0 and "\n" in src:
            lines = src.split("\n")
            done = [
                self.resolve(ln + "\n", exact, 1).removesuffix("\n") or self.resolve(ln, exact, 1) if ln else ""
                for ln in lines
            ]
            return "\n".join(d or ln for d, ln in zip(done, lines)) if any(done) else ""
        return self._sentences(src, exact) if depth <= 1 else ""

    def _sentences(self, src: str, exact: dict[str, str]) -> str:
        cuts = [0] + [m.end() for m in SEG_RE.finditer(src)]
        if cuts[-1] != len(src):
            cuts.append(len(src))
        if len(cuts) < 3:
            return ""
        best = {0: ""}
        for j in range(1, len(cuts)):
            for i in range(j):
                if i not in best:
                    continue
                seg = src[cuts[i] : cuts[j]]
                t = self.resolve(seg, exact, 2)
                core = seg.rstrip(" \t\n\r\f\v")
                if not t and core != seg and (t := self.resolve(core, exact, 2)):
                    t += seg[len(core) :]
                if t:
                    best[j] = best[i] + t
                    break
        return best.get(len(cuts) - 1, "")
