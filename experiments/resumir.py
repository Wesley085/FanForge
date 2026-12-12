#!/usr/bin/env python3
"""Resume o CSV do teste de estresse: por degrau, mediana/máx do coretemp_pkg e MHz.

Uso: python3 resumir.py estresse-AAAAMMDD-HHMMSS.csv

Usa os últimos 20 s de cada degrau (regime quase estável). A mediana ignora os
picos de turbo de uma amostra.
"""
import csv
import statistics
import sys
from collections import OrderedDict


def main(path: str) -> int:
    rows = OrderedDict()
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            rows.setdefault(r["step"], []).append(r)
    if not rows:
        print("CSV vazio (nenhum degrau rodou).")
        return 1

    print("\n| Degrau (CPU,GPU) | Amostras | pkg mediana (últ. 20 s) | pkg máx | MHz mediana | Resultado |")
    print("|---|---|---|---|---|---|")
    for step, rs in rows.items():
        abortado = any(r["nota"] == "ABORTADO" for r in rs)
        data = [r for r in rs if r["nota"] != "ABORTADO"] or rs
        tmax = max(int(r["t"]) for r in data)
        tail = [r for r in data if int(r["t"]) > tmax - 20] or data
        med = statistics.median(int(r["pkg"]) for r in tail)
        peak = max(int(r["pkg"]) for r in data)
        mhz = [int(r["mhz"]) for r in tail if int(r["mhz"]) > 0]
        mhz_med = f"{statistics.median(mhz):.0f}" if mhz else "n/d"
        label = "automático" if step == "0-0" else step.replace("-", ",")
        print(f"| {label} | {len(data)} | {med:.0f} °C | {peak} °C | {mhz_med} | "
              f"{'⚠️ ABORTADO' if abortado else 'ok'} |")
    print("\nLeitura: pkg menor com MHz maior = melhor refrigeração. MHz caindo com pkg alto = throttling.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(main(sys.argv[1]))
