#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p build

# Некоторые версии ugost2003 заканчиваются командой TeX, которую BibTeX не понимает.
style=$(kpsewhich ugost2003.bst)
sed '/^\\endinput/d' "$style" > build/thesis-gost.bst

compile() {
    local name=$1 source=$2
    local latex=(pdflatex -no-shell-escape -halt-on-error -interaction=nonstopmode
        -file-line-error -output-directory=build -jobname="$name" "$source")
    "${latex[@]}"
    sed -i 's|\\bibstyle{ugost2003}|\\bibstyle{build/thesis-gost}|' "build/$name.aux"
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
    latexdiff --encoding=utf8 --type=diff-style.tex build/old.tex build/new.tex > build/diff.tex
    compile diff build/diff.tex
fi
