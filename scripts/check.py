"""Проверки из корня проекта после сборки bash build.sh."""

import html
import os
from pathlib import Path
import re
import subprocess
import sys

from bibtexparser.bparser import BibTexParser


BUILD = Path("build")


def layout():
    # Диагностика в макете с зачёркиваниями не относится к чистовой работе.
    log = (BUILD / "thesis.log").read_text(encoding="utf-8", errors="replace")
    source = "thesis.tex"
    issues = []
    for line in log.splitlines():
        for match in re.finditer(r"\((?:\./)?(chapters/[^()\s]+\.tex|(?:build/)?thesis\.bbl)", line):
            source = match[1]
        if re.match(r"(?:Over|Under)full \\[hv]box", line):
            issues.append(f"{source} — {line}")
    if "Output written on" not in log:
        issues.append("Сборка чистового PDF не завершена.")
    return issues


def bibliography():
    database = BibTexParser(ignore_nonstandard_types=False).parse(
        Path("literature.bib").read_text(encoding="utf-8")
    )
    aux = (BUILD / "thesis.aux").read_text(encoding="utf-8")
    citations = re.findall(r"\\citation\{([^}]*)\}", aux)
    cited = list(dict.fromkeys(key.strip() for group in citations for key in group.split(",")))
    numbers = dict(re.findall(r"\\bibcite\{([^}]+)\}\{(\d+)\}", aux))
    issues = []
    keys = set()
    identifiers = {}
    for entry in database.entries:
        key = entry["ID"]
        if key in keys:
            issues.append(f"Повтор ключа {key}.")
        keys.add(key)
        for field in ("doi", "url"):
            value = entry.get(field, "").strip().rstrip("/")
            if value:
                if field == "doi":
                    value = value.casefold()
                previous = identifiers.setdefault((field, value), key)
                if previous != key:
                    issues.append(f"Совпадает {field} у {previous} и {key}.")
    for key in sorted(keys.difference(cited)):
        issues.append(f"Нет ссылки на {key}.")
    for expected, key in enumerate(cited, 1):
        if key not in keys:
            issues.append(f"В literature.bib отсутствует {key}.")
        elif numbers.get(key) != str(expected):
            issues.append(f"{key} — ожидался номер {expected}, получен {numbers.get(key, 'не определён')}.")
    if not cited:
        issues.append("Нет ссылок на источники.")
    intro = Path("chapters/introduction.tex").read_text(encoding="utf-8")
    for number, line in enumerate(intro.splitlines(), 1):
        if re.search(r"\\cite\b", re.split(r"(?<!\\)%", line)[0]):
            issues.append(f"Ссылка во введении, строка {number}.")
    return issues


def run_tool(command):
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=300)
    if result.returncode or result.stdout.strip():
        return (result.stdout.strip() or result.stderr.strip()
                or f"Код завершения {result.returncode}").splitlines()
    return []


def chktex():
    files = [str(p) for p in sorted(Path("chapters").glob("*.tex"))]
    return run_tool(["chktex", "-q", "-v0", "-I0", "thesis.tex", *files])


def language():
    return run_tool([sys.executable, "-X", "utf8", "scripts/ltex.py"])


def main():
    BUILD.mkdir(exist_ok=True)
    checks = {
        "Сборка PDF": lambda: [] if os.environ.get("BUILD_RESULT", "success") == "success"
        else ["Ошибка на этапе сборки. Подробности в журнале GitHub Actions."],
        "Вёрстка": layout,
        "Библиография": bibliography,
        "ChkTeX": chktex,
        "Орфография и грамматика": language,
    }
    rows = ["## Проверка работы", "", "| Проверка | Результат |", "|---|---|"]
    details = []
    for label, check in checks.items():
        try:
            issues = check()
        except Exception as exc:
            # Отказ одного инструмента не должен скрывать результаты остальных.
            issues = [f"{type(exc).__name__}: {exc}"]
        status = f"Замечаний — {len(issues)}" if issues else "Пройдена"
        print(f"{label} — {status}")
        rows.append(f"| {label} | {status} |")
        if issues:
            for line in issues:
                print(f"  {label} | {line}")
            details.extend(["", f"### {label}", "", "<pre>",
                            html.escape("\n".join(issues)[:12000]), "</pre>"])
    summary = "\n".join(rows + details) + "\n"
    (BUILD / "quality.md").write_text(summary, encoding="utf-8")
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as stream:
            stream.write(summary)
    return int(bool(details))


if __name__ == "__main__":
    sys.exit(main())
