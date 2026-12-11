import argparse

import matplotlib

matplotlib.use("Agg")

from sportsmate_stats.data import load_requests, load_runs, validate_design
from sportsmate_stats.report import write_report
from sportsmate_stats.stats import analyze


def main():
    parser = argparse.ArgumentParser(description="Analiza statistica comparativa a variantelor SportsMate")
    parser.add_argument("--data", default="data", help="directorul cu runs.csv sau requests.csv")
    parser.add_argument("--out", default="results", help="directorul pentru tabele, figuri si raport")
    parser.add_argument("--warmup", type=float, default=0.0, help="secunde eliminate la inceputul fiecarei rulari (doar pentru requests.csv)")
    parser.add_argument("--focus-concurrency", type=int, default=None, help="nivelul de incarcare pentru graficele de interactiune si ECDF")
    args = parser.parse_args()

    runs = load_runs(args.data, args.warmup)
    warnings = validate_design(runs)
    for warning in warnings:
        print(f"AVERTISMENT: {warning}")
    results = analyze(runs)
    report = write_report(results, runs, warnings, args.out, args.data, load_requests(args.data, args.warmup), args.focus_concurrency)
    print(f"Raport generat: {report}")


if __name__ == "__main__":
    main()
