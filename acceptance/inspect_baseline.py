"""Run the existing six parser examples without altering their standard answers."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from openpyxl import load_workbook
from business import program_document_parser as parser


def text(value):
    return "" if value is None else str(value)


def main():
    output = ROOT / "acceptance/results/baseline"
    output.mkdir(parents=True, exist_ok=True)
    reference = ROOT.parent / "backend_1_7/backend/parse/code_v9/data/gt"
    summaries = []
    for number in range(1, 7):
        source = ROOT.parent / f"backend_1_7/parse_test_files/程序格式-{number}.docx"
        target = output / f"data{number}.xlsx"
        parser.complement_time_cnt = 0
        start = time.perf_counter()
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            parser.main(str(source), str(target))
        (output / f"data{number}.log").write_text(log.getvalue(), encoding="utf-8")
        actual = list(load_workbook(target, data_only=True).active.values)
        gold = list(load_workbook(reference / f"data{number}.xlsx", data_only=True).active.values)
        diffs = []
        for row in range(max(len(actual), len(gold))):
            for col in range(5):
                a = text(actual[row][col]) if row < len(actual) else ""
                g = text(gold[row][col]) if row < len(gold) else ""
                if a != g:
                    diffs.append({"row": row + 1, "column": col + 1, "expected": g, "actual": a})
        summaries.append({"document": number, "rows": len(actual), "gold_rows": len(gold),
                          "seconds": time.perf_counter() - start, "differences": diffs})
    (output / "summary.json").write_text(json.dumps(summaries, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summaries, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
