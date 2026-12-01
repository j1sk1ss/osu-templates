#!/usr/bin/env python3
"""Compile real page-boundary cases; inspect PDF coordinates and references.

Requires the normal template dependencies, latexmk and pdftotext.
Run from any directory: python3 tests/check-formatting.py
Artifacts and the complete build log remain in build/formatting-check/.
"""

import os
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / "formatting-check"
BUILD.mkdir(parents=True, exist_ok=True)
env = dict(os.environ)
env["TEXINPUTS"] = f"{ROOT}//:" + env.get("TEXINPUTS", "")
document = [r"""\documentclass[14pt,a4paper]{extarticle}
\usepackage{osu}
\input{code-blocks}
\begin{document}
\section{Проверка отступов}
AFTERSECTION Первый абзац после раздела.
\subsection{SUBTITLE Проверка подраздела}
AFTERSUBSECTION Первый абзац после подраздела.
\subsubsection{POINTTITLE Проверка пункта}
AFTERSUBSUBSECTION Первый абзац после пункта.
\subsection{ADJACENTSUB Соседние заголовки}
\subsubsection{ADJACENTPOINT Следующий заголовок}
AFTERADJACENT Первый абзац после соседних заголовков.
\begin{enumerate}\item LISTITEM Проверка отступа метки списка.\end{enumerate}
\begin{table}[h]\caption{TABLECAPTION Проверка подписи таблицы}
\centering\begin{tabular}{|l|}\hline Пример\\\hline\end{tabular}
\end{table}
\section{ADJACENTSECTION Раздел}
\subsection{ADJACENTFIRST Первый подраздел}
AFTERADJACENTSECTION Первый абзац после подраздела.
\section{MULTILINESECTION Длинное название раздела для проверки расположения первого подраздела после заголовка, занимающего несколько строк}
\subsection{MULTILINEFIRST Первый подраздел}
AFTERMULTILINESECTION Первый абзац после подраздела.
"""]
cases = []
for kind in ("osulisting", "lstlisting", "file"):
    # Available space includes the caption: exercise both deferral and splitting.
    for remaining in (55, 75, 95, 115, 145, 210):
        cases.append((kind, remaining, 20, False))
    # Multi-page body and a wrapping caption must also reserve real title height.
    cases.append((kind, 140, 110, True))

for number, (kind, remaining, count, long_caption) in enumerate(cases, 1):
    caption = f"CASE{number:03d} Пример кода"
    if long_caption:
        caption += " с длинным названием для проверки переноса подписи" * 3
    body = "\n".join(f"ROW{number:03d}X{row:03d}" for row in range(1, count + 1))
    document.append(r"\clearpage\null\par\vspace*{\dimexpr\textheight-"
                    + str(remaining) + r"bp-\baselineskip\relax}" + "\n")
    if kind == "file":
        (BUILD / f"code{number}.txt").write_text(body + "\n", encoding="utf-8")
        document.append(r"\ReportCodeFile[871]{" + caption + "}{case:"
                        + str(number) + "}{code" + str(number) + ".txt}\n")
    else:
        document.append(r"\begin{" + kind + "}[caption={" + caption
                        + "},label={case:" + str(number) + "},language=Java]\n"
                        + body + "\n" + r"\end{" + kind + "}\n")

# The range API must use the same caption and counter, without incrementing on
# a continuation. Also exercise the default firstnumber in Unicode file input.
(BUILD / "range.txt").write_text("one\ntwo\nthree\nfour\nfive\nsix\n", encoding="utf-8")
document.append(r"""\clearpage
\OSUListingStart[range]{range.txt}{RANGECAPTION}{1}{3}
\OSUListingContinue{range.txt}{4}{6}
\ReportCodeFile{DEFAULTCAPTION}{default}{range.txt}
\end{document}
""")
(BUILD / "formatting.tex").write_text("\n".join(document), encoding="utf-8")
with (BUILD / "build.log").open("w") as log:
    subprocess.run(["latexmk", "-g", "-xelatex", "-interaction=nonstopmode",
                    "-halt-on-error", "-file-line-error", "formatting.tex"],
                   cwd=BUILD, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
subprocess.run(["pdftotext", "-bbox", str(BUILD / "formatting.pdf"),
                str(BUILD / "formatting.html")], check=True)
ns = "{http://www.w3.org/1999/xhtml}"
pages = ET.parse(BUILD / "formatting.html").findall(f".//{ns}page")
words = [(page_number, word.text or "", word.attrib)
         for page_number, page in enumerate(pages, 1)
         for word in page.iter(f"{ns}word")]
expected_x = (30 + 12.5) * 72 / 25.4
for marker in ("AFTERSECTION", "AFTERSUBSECTION", "AFTERSUBSUBSECTION", "1)", "Таблица", "Листинг", "Продолжение"):
    found = [data for _, text, data in words if text == marker]
    assert found, f"Missing marker: {marker}"
    for data in found:
        assert abs(float(data["xMin"]) - expected_x) < .3, (marker, data)

def y(marker):
    return float(next(data["yMin"] for _, text, data in words if text == marker))


for first, second, distance in (("AFTERSECTION", "SUBTITLE", 50.4),
                                ("SUBTITLE", "AFTERSUBSECTION", 50.4),
                                ("AFTERSUBSECTION", "POINTTITLE", 50.4),
                                ("POINTTITLE", "AFTERSUBSUBSECTION", 50.4),
                                ("ADJACENTSUB", "ADJACENTPOINT", 33.6)):
    assert abs(y(second) - y(first) - distance) < .3, (first, second, y(second) - y(first))

# Appendix Ж illustrates a FREE line gap, rather than one baseline distance.
# Cover the actual section/subsection pair, including a wrapped section title.
for heading, child, paragraph in (("ADJACENTSECTION", "ADJACENTFIRST", "AFTERADJACENTSECTION"),
                                  ("MULTILINESECTION", "MULTILINEFIRST", "AFTERMULTILINESECTION")):
    page_number = next(p for p, text, _ in words if text == child)
    assert next(p for p, text, _ in words if text == heading) == page_number
    last_heading_bottom = max(float(data["yMax"]) for p, _, data in words
                              if p == page_number and float(data["yMin"]) < y(child))
    gap = y(child) - last_heading_bottom
    assert 16.8 <= gap <= 25, (heading, child, gap)
    assert abs(y(paragraph) - y(child) - 50.4) < .3

aux = (BUILD / "formatting.aux").read_text(encoding="utf-8")
for number, (_, _, count, _) in enumerate(cases, 1):
    by_page = {}
    for page, text, _ in words:
        if re.fullmatch(fr"ROW{number:03d}X\d{{3}}", text):
            by_page.setdefault(page, []).append(text)
    assert sum(map(len, by_page.values())) == count, (number, by_page)
    caption_pages = [p for p, text, _ in words if text == f"CASE{number:03d}"]
    assert caption_pages == [min(by_page)], (number, caption_pages, by_page)
    if len(by_page) > 1:
        assert len(by_page[min(by_page)]) >= 2, ("Orphan first line", number, by_page)
    label = re.search(r"\\newlabel\{case:" + str(number) + r"\}\{\{(\d+)\}\{(\d+)\}", aux)
    assert label and tuple(map(int, label.groups())) == (number, min(by_page)), (number, label)
for label, expected in (("range", len(cases) + 1), ("default", len(cases) + 2)):
    assert re.search(r"\\newlabel\{" + label + r"\}\{\{" + str(expected) + r"\}", aux), label
log = (BUILD / "formatting.log").read_text(encoding="utf-8")
assert "Overfull" not in log and "undefined references" not in log
print(f"PASS: {len(cases)} page-boundary cases; caption/paragraph/list indents; heading spacing; numbering and reference pages.")
print(f"PDF: {BUILD / 'formatting.pdf'}")
