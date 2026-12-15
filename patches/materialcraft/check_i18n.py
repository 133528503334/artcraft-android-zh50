#!/usr/bin/env python3
"""Validate the zh-hans MaterialCraft catalog (ours, zh50).

Usage: check_i18n.py [catalog.tsv]

Checks every row of i18n/zh-hans/materialcraft.tsv (craft-i18n sibling
format: context TAB English source TAB translation):
  - exactly 3 TAB-separated columns, non-empty source and translation;
  - no duplicate (context, source) keys;
  - placeholders match the source exactly as multisets: `{}`-style and
    `{name}` braces plus `%s`-style printf tokens;
  - a trailing "…" or "..." in the source is kept in the translation
    (and not invented where the source has none);
  - escapes are only \\n, \\t and \\\\ inside a column.
Prints coverage (translated/total) and exits non-zero on any failure.
"""
import pathlib
import re
import sys
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
PATH = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "i18n/zh-hans/materialcraft.tsv"

PLACEHOLDER = re.compile(r"\{[^{}]*\}|%[#0\- +]*\d*(?:\.\d+)?[sdifouxXeEgGc%]")
BAD_ESCAPE = re.compile(r"\\(?![nt\\])")


def placeholders(text):
    return Counter(PLACEHOLDER.findall(text))


def main():
    rows = []
    problems = []
    seen = set()
    for lineno, line in enumerate(PATH.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        cols = line.split("\t")
        if len(cols) != 3:
            problems.append(f"line {lineno}: {len(cols)} columns, want 3")
            continue
        context, source, translation = cols
        rows.append((context, source, translation))
        if not source.strip() or not translation.strip():
            problems.append(f"line {lineno}: empty source or translation")
        if (context, source) in seen:
            problems.append(f"line {lineno}: duplicate key {source!r}")
        seen.add((context, source))
        if placeholders(source) != placeholders(translation):
            problems.append(
                f"line {lineno}: placeholders {dict(placeholders(source))} != "
                f"{dict(placeholders(translation))} for {source!r}"
            )
        for ending in ("…", "..."):
            if source.endswith(ending) != translation.endswith(ending):
                problems.append(f"line {lineno}: trailing {ending!r} mismatch for {source!r}")
        for col in (source, translation):
            if BAD_ESCAPE.search(col):
                problems.append(f"line {lineno}: bad escape in {col!r}")
    translated = sum(1 for _, _, t in rows if t.strip())
    print(f"catalog: {PATH}")
    print(f"coverage: {translated}/{len(rows)} translated")
    if problems:
        print(f"FAIL: {len(problems)} problem(s)")
        for problem in problems[:50]:
            print(" ", problem)
        return 1
    print("placeholder check: OK ({} / {name} / %s multisets match source on every row)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
