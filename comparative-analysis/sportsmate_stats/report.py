from datetime import datetime
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from . import plots
from .config import ALPHA, METRICS, VARIANT_LABELS
from .data import design_table


def num(value, digits=2):
    return f"{value:.{digits}f}".replace(".", ",")


def fmt_p(p, name="p"):
    return f"{name} < 0,001" if p < 0.001 else f"{name} = {num(p, 3)}"


def interpret_contrast(row):
    info = METRICS[row["metric"]]
    a, b = VARIANT_LABELS[row["variant_a"]], VARIANT_LABELS[row["variant_b"]]
    if row["estimate_type"] == "change_pct":
        change = f"{num(abs(row['estimate']), 1)}% {'mai mare' if row['estimate'] > 0 else 'mai mică'}"
        interval = f"IÎ 95% [{num(row['ci_low'], 1)}%, {num(row['ci_high'], 1)}%]"
    else:
        change = f"cu {num(abs(row['estimate']), 4)} {'mai mare' if row['estimate'] > 0 else 'mai mică'}"
        interval = f"IÎ 95% [{num(row['ci_low'], 4)}, {num(row['ci_high'], 4)}]"
    text = (
        f"**{row['contrast']}** – mediana metricii {info.label} pentru {b} este {change} decât pentru {a} "
        f"({num(row['median_b'])} față de {num(row['median_a'])} {info.unit}; {interval}); "
        f"Mann–Whitney U = {num(row['U'], 1)}, {fmt_p(row['p_holm'], 'p Holm')}, "
        f"δ Cliff = {num(row['cliffs_delta'])} (efect {row['magnitude']}). "
    )
    if row["significant"]:
        text += f"Diferența este semnificativă statistic: varianta {b} are o performanță {row['direction']} decât varianta {a}."
        if row["magnitude"] == "neglijabil":
            text += " Mărimea efectului este însă neglijabilă din punct de vedere practic."
    else:
        text += f"Diferența nu este semnificativă statistic la α = {num(ALPHA)}."
        if row["magnitude"] in ("mediu", "mare"):
            text += " Efectul estimat nu este mic, deci un număr mai mare de rulări ar putea clarifica rezultatul."
    return text


def interpret_factorial(rows):
    art = rows[rows["method"] == "ART"].set_index("term")
    log = rows[rows["method"] == "ANOVA log"].set_index("term")
    parts = [
        f"{term} F(1, {int(r['df2'])}) = {num(r['F'])}, {fmt_p(r['p'])}, η²p = {num(r['partial_eta_squared'])}"
        for term, r in art.iterrows()
    ]
    text = "**Analiza factorială 2×2 (ART ANOVA):** " + "; ".join(parts) + ". "
    if art.loc["interacțiune", "significant"]:
        text += ("Interacțiunea este semnificativă: efectul design patterns diferă între monolit și microservicii, "
                 "deci efectele principale se interpretează prin comparațiile simple de mai jos.")
        return text
    significant = [t for t in ("arhitectură", "design patterns") if art.loc[t, "significant"]]
    if not significant:
        return text + "Niciun efect principal nu este semnificativ statistic."
    for term in significant:
        if term in log.index:
            ratio = log.loc[term, "ratio"]
            subject = "microserviciile față de monolit" if term == "arhitectură" else "design patterns față de varianta fără patterns"
            text += (f"Efectul „{term}” este semnificativ; modelul ANOVA pe logaritm estimează pentru {subject} "
                     f"un raport al mediilor geometrice de {num(ratio, 3)} ({num(100 * (ratio - 1), 1)}%). ")
        else:
            text += f"Efectul „{term}” este semnificativ. "
    return text.strip()


def interpret_overall(row):
    info = METRICS[row["metric"]]
    if row["estimate_type"] == "change_pct":
        typical = f"schimbarea tipică (medie geometrică a rapoartelor) este {num(row['typical_change'], 1)}%"
        spread = f"între {num(row['min_change'], 1)}% și {num(row['max_change'], 1)}%"
    else:
        typical = f"diferența medie este {num(row['typical_change'], 4)}"
        spread = f"între {num(row['min_change'], 4)} și {num(row['max_change'], 4)}"
    return (
        f"**{row['contrast']}**, {info.label}: pe cele {row['cells']} combinații scenariu × încărcare, {typical} ({spread}); "
        f"varianta B are o performanță semnificativ mai slabă în {row['significant_worse']}, semnificativ mai bună în "
        f"{row['significant_better']} și nu diferă semnificativ în {row['not_significant']} combinații."
    )


def overall_table(overall):
    table = pd.DataFrame({
        "metrică": overall["metric"].map(lambda m: METRICS[m].label),
        "comparație (A → B)": overall["contrast"],
        "schimbare tipică": overall.apply(
            lambda r: f"{r['typical_change']:+.1f}%" if r["estimate_type"] == "change_pct" else f"{r['typical_change']:+.4f}", axis=1),
        "combinații": overall["cells"],
        "B mai slabă": overall["significant_worse"],
        "B mai bună": overall["significant_better"],
        "nesemnificativ": overall["not_significant"],
    })
    return table.to_markdown(index=False)


def descriptive_table(descriptive):
    table = descriptive.copy()
    table["variantă"] = table["variant"].map(VARIANT_LABELS)
    table["mediană [IÎ 95%]"] = table.apply(
        lambda r: f"{r['median']:.4g} [{r['median_ci_low']:.4g}, {r['median_ci_high']:.4g}]", axis=1)
    table["IQR"] = table.apply(lambda r: f"{r['q1']:.4g} – {r['q3']:.4g}", axis=1)
    table["CV %"] = table["cv_pct"].round(1)
    return table[["variantă", "n", "mediană [IÎ 95%]", "IQR", "CV %"]].to_markdown(index=False)


def assumption_summary(assumption_table):
    if assumption_table.empty:
        return "Nu există suficiente rulări (minimum 3 per variantă) pentru testele de normalitate."
    shapiro = assumption_table.filter(like="shapiro_p_").to_numpy(float).ravel()
    shapiro = shapiro[~np.isnan(shapiro)]
    rejected = int((shapiro < ALPHA).sum())
    levene = assumption_table["levene_p"].dropna()
    return (
        f"Testul Shapiro–Wilk respinge normalitatea în {rejected} din {len(shapiro)} grupuri "
        f"(variantă × scenariu × încărcare × metrică). Testul Brown–Forsythe respinge omogenitatea varianțelor "
        f"în {int((levene < ALPHA).sum())} din {len(levene)} comparații. Testele principale sunt neparametrice, "
        "astfel încât concluziile nu depind de aceste ipoteze; ANOVA pe logaritm este raportată doar ca analiză de sensibilitate."
    )


def save_figure(fig, path):
    if fig is None:
        return None
    fig.savefig(path)
    plt.close(fig)
    return path


def make_figures(results, runs, requests, figures_dir, focus_concurrency=None):
    figures_dir = Path(figures_dir)
    figures_dir.mkdir(parents=True, exist_ok=True)
    created = {}
    for metric in results["descriptive"]["metric"].unique():
        created[metric] = [p for p in (
            save_figure(plots.plot_distributions(runs, metric), figures_dir / f"distributie_{metric}.png"),
            save_figure(plots.plot_scalability(results["descriptive"], metric), figures_dir / f"scalabilitate_{metric}.png"),
            save_figure(plots.plot_interaction(results["descriptive"], metric, focus_concurrency), figures_dir / f"interactiune_{metric}.png"),
            save_figure(plots.plot_effects(results["contrasts"], metric), figures_dir / f"efecte_{metric}.png"),
        ) if p is not None]
    ecdf = save_figure(plots.plot_ecdf(requests, focus_concurrency), figures_dir / "ecdf_latenta.png")
    if ecdf:
        created["ecdf"] = [ecdf]
    return created


def write_report(results, runs, warnings, out_dir, source, requests=None, focus_concurrency=None):
    out_dir = Path(out_dir)
    tables_dir = out_dir / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    for name, table in results.items():
        table.to_csv(tables_dir / f"{name}.csv", index=False)
    design_table(runs).to_csv(tables_dir / "design.csv")
    figures = make_figures(results, runs, requests, out_dir / "figures", focus_concurrency)

    lines = [
        "# Raport statistic comparativ – SportsMate",
        "",
        f"Generat automat la {datetime.now():%Y-%m-%d %H:%M} din `{source}`: {len(runs)} rulări, "
        f"{runs['scenario'].nunique()} scenarii, niveluri de încărcare: "
        f"{', '.join(str(c) for c in sorted(runs['concurrency'].unique()))} utilizatori concurenți. "
        "Metodologia și justificarea testelor sunt descrise în `METHODOLOGY.md`.",
        "",
        "## 1. Datele analizate",
        "",
        "Numărul de rulări independente pentru fiecare combinație:",
        "",
        design_table(runs).reset_index().to_markdown(index=False),
        "",
    ]
    if warnings:
        lines += ["Avertismente de validare:", ""] + [f"- {w}" for w in warnings]
    else:
        lines.append("Datele respectă designul experimental complet.")
    lines += ["", "## 2. Impactul global al arhitecturii și al design patterns", ""]
    if results["overall"].empty:
        lines.append("Nu există suficiente date pentru comparații.")
    else:
        lines += [
            "În fiecare comparație, A este varianta de referință: pentru arhitectură A = monolit și B = microservicii, "
            "iar pentru design patterns A = varianta fără patterns și B = varianta cu patterns. Schimbarea tipică este "
            "media geometrică a rapoartelor medianelor B/A pe toate combinațiile scenariu × încărcare "
            "(pentru rata de erori, media diferențelor B − A).",
            "",
            overall_table(results["overall"]),
            "",
        ]
        for metric, group in results["overall"].groupby("metric", sort=False):
            lines += [f"**{METRICS[metric].label}**", ""] + [f"- {interpret_overall(row)}" for _, row in group.iterrows()] + [""]
    if "ecdf" in figures:
        lines += ["", f"![ECDF latență]({figures['ecdf'][0].relative_to(out_dir).as_posix()})"]

    lines += ["", "## 3. Rezultate pe metrici", ""]
    for metric in results["descriptive"]["metric"].unique():
        info = METRICS[metric]
        lines += [f"### {info.label} ({info.unit})", ""]
        lines += [f"![{p.stem}]({p.relative_to(out_dir).as_posix()})" for p in figures.get(metric, [])]
        lines.append("")
        descriptive = results["descriptive"][results["descriptive"]["metric"] == metric]
        for (scenario, concurrency), cell in descriptive.groupby(["scenario", "concurrency"]):
            lines += [f"#### {scenario} – {concurrency} utilizatori concurenți", "", descriptive_table(cell), ""]
            omnibus = results["omnibus"]
            omnibus = omnibus[(omnibus["scenario"] == scenario) & (omnibus["concurrency"] == concurrency) & (omnibus["metric"] == metric)]
            for _, row in omnibus.iterrows():
                lines += [f"**Kruskal–Wallis:** H({row['df']}) = {num(row['H'])}, {fmt_p(row['p'])}, ε² = {num(row['epsilon_squared'])}.", ""]
            factorial = results["factorial"]
            factorial = factorial[(factorial["scenario"] == scenario) & (factorial["concurrency"] == concurrency) & (factorial["metric"] == metric)]
            if not factorial.empty:
                lines += [interpret_factorial(factorial), ""]
            contrast = results["contrasts"]
            contrast = contrast[(contrast["scenario"] == scenario) & (contrast["concurrency"] == concurrency) & (contrast["metric"] == metric)]
            lines += [f"- {interpret_contrast(row)}" for _, row in contrast.iterrows()]
            lines.append("")

    lines += ["## 4. Verificarea ipotezelor", "", assumption_summary(results["assumptions"]), ""]
    lines += [
        "## 5. Tabele complete",
        "",
        "Toate rezultatele numerice sunt salvate în `tables/` (CSV): `descriptive.csv`, `assumptions.csv`, "
        "`omnibus.csv`, `factorial.csv`, `contrasts.csv`, `overall.csv`, `design.csv`.",
        "",
    ]
    report_path = out_dir / "report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path
