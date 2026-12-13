#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p build

compile() {
    local name=$1 source=$2
    local latex=(pdflatex -no-shell-escape -halt-on-error -interaction=nonstopmode
        -file-line-error -output-directory=build -jobname="$name" "$source")
    "${latex[@]}"
    bibtex "build/$name"
    "${latex[@]}"
    "${latex[@]}"
    if grep -E 'undefined (references|citations)|Citation .* undefined' "build/$name.log"; then
        return 1
    fi
}

compile thesis thesis.tex
if [[ -n ${1:-} ]]; then
    base=$(git rev-parse --verify --end-of-options "$1^{commit}")
    mkdir -p build/base
    if git cat-file -e "$base:thesis.tex" 2>/dev/null; then
        git archive "$base" thesis.tex chapters | tar -x -C build/base
    else
        # В первом PR основная ветка пуста. Сравниваем с тем же титулом без разделов.
        sed '/^\\input{chapters\//d' thesis.tex > build/base/thesis.tex
    fi
    # Разворачиваем главы отдельно, чтобы latexdiff работал и в пути с кириллицей.
    (cd build/base && latexpand --fatal thesis.tex) > build/old.tex
    latexpand --fatal thesis.tex > build/new.tex
    # Без таблиц в базовой версии latexdiff может вставить удалённые абзацы в ячейки.
    # Для уже существующих таблиц сохраняем обычное сравнение текста.
    review=build/new.tex
    if ! grep -Fq '\begin{tabularx}' build/old.tex && grep -Fq '\begin{tabularx}' build/new.tex; then
        review=build/review.tex
        sed -e 's/\\begin{tabularx}/\\begin{DIFnomarkup}\\color{added}&/' \
            -e 's/\\end{tabularx}/&\\end{DIFnomarkup}/' build/new.tex > "$review"
    fi
    # Зачёркиваем удалённые заголовки без сброса нумерации вложенных пунктов.
    latexdiff --encoding=utf8 --type=diff-style.tex \
        --append-context1cmd=section,subsection,subsubsection \
        build/old.tex "$review" > build/diff.tex
    compile diff build/diff.tex
fi
