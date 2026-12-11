import math

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter
from matplotlib.patches import Patch

from .config import (
    ARCHITECTURE_LABELS,
    ARCHITECTURES,
    CONTRASTS,
    METRICS,
    PATTERN_LEVELS,
    VARIANT_LABELS,
    VARIANT_ORDER,
    VARIANTS,
)

TEXT = "#191919"
MUTED = "#666666"
GRID = "#e4e4e4"
ARCHITECTURE_COLORS = {"monolith": "#257de0", "microservices": "#f47230"}
PATTERN_COLORS = {"fără patterns": "#666666", "cu patterns": "#6a4ce2"}
PATTERN_LINES = {"fără patterns": "-", "cu patterns": "--"}
PATTERN_MARKERS = {"fără patterns": "o", "cu patterns": "s"}
PATTERN_HATCH = {"fără patterns": "", "cu patterns": "////"}


def use_style():
    plt.rcParams.update({
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.edgecolor": MUTED,
        "axes.labelcolor": TEXT,
        "axes.titlecolor": TEXT,
        "axes.titlesize": 11,
        "axes.labelsize": 10,
        "axes.grid": True,
        "axes.axisbelow": True,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "legend.frameon": False,
        "font.size": 9,
        "savefig.dpi": 200,
        "savefig.bbox": "tight",
    })


def axis_label(metric):
    info = METRICS[metric]
    return f"{info.label} ({info.unit})"


def style_of(variant):
    architecture, patterns = VARIANTS[variant]
    return ARCHITECTURE_COLORS[architecture], PATTERN_LINES[patterns], PATTERN_MARKERS[patterns], PATTERN_HATCH[patterns]


def variant_legend(kind="patch"):
    handles = []
    for variant in VARIANT_ORDER:
        color, line, marker, hatch = style_of(variant)
        if kind == "patch":
            handles.append(Patch(facecolor=color + "40", edgecolor=color, hatch=hatch, label=VARIANT_LABELS[variant]))
        else:
            handles.append(Line2D([], [], color=color, linestyle=line, marker=marker, label=VARIANT_LABELS[variant]))
    return handles


def finish(fig, handles, title, ncol=4):
    height = fig.get_figheight()
    fig.tight_layout(rect=(0, 0, 1, 1 - 0.85 / height))
    fig.legend(handles=handles, loc="upper center", ncol=ncol, bbox_to_anchor=(0.5, 1 - 0.4 / height))
    fig.suptitle(title, y=1 - 0.08 / height, va="top", color=TEXT, fontsize=12)
    return fig


def facet_axes(count, width=4.2, height=3.2, sharey=False):
    cols = min(3, count)
    rows = math.ceil(count / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(width * cols, height * rows), squeeze=False, sharey=sharey)
    for ax in axes.flat[count:]:
        ax.set_visible(False)
    return fig, axes.flat[:count]


def plot_distributions(runs, metric):
    use_style()
    scenarios = sorted(runs["scenario"].unique())
    fig, axes = facet_axes(len(scenarios))
    width = 0.18
    rng = np.random.default_rng(0)
    for ax, scenario in zip(axes, scenarios):
        data = runs[runs["scenario"] == scenario]
        levels = sorted(data["concurrency"].unique())
        for i, users in enumerate(levels):
            for j, variant in enumerate(VARIANT_ORDER):
                values = data.loc[(data["concurrency"] == users) & (data["variant"] == variant), metric].dropna()
                if values.empty:
                    continue
                color, _, _, hatch = style_of(variant)
                x = i + (j - 1.5) * (width + 0.02)
                box = ax.boxplot(values, positions=[x], widths=width, patch_artist=True, showfliers=False,
                                 medianprops={"color": TEXT, "linewidth": 1.5},
                                 whiskerprops={"color": color}, capprops={"color": color})
                box["boxes"][0].set(facecolor=color + "40", edgecolor=color, hatch=hatch, linewidth=1)
                jitter = rng.uniform(-width / 4, width / 4, len(values))
                ax.scatter(x + jitter, values, s=9, color=color, edgecolor="white", linewidth=0.4, zorder=3)
        ax.set_xticks(range(len(levels)), [str(u) for u in levels])
        ax.set_xlabel("Utilizatori concurenți")
        ax.set_ylabel(axis_label(metric))
        ax.set_title(scenario)
    return finish(fig, variant_legend(), f"Distribuția pe rulări: {METRICS[metric].label}")


def plot_scalability(descriptive, metric):
    data = descriptive[descriptive["metric"] == metric]
    if data["concurrency"].nunique() < 2:
        return None
    use_style()
    scenarios = sorted(data["scenario"].unique())
    fig, axes = facet_axes(len(scenarios))
    for ax, scenario in zip(axes, scenarios):
        for variant in VARIANT_ORDER:
            rows = data[(data["scenario"] == scenario) & (data["variant"] == variant)].sort_values("concurrency")
            if rows.empty:
                continue
            color, line, marker, _ = style_of(variant)
            ax.fill_between(rows["concurrency"], rows["median_ci_low"], rows["median_ci_high"], color=color, alpha=0.12, linewidth=0)
            ax.plot(rows["concurrency"], rows["median"], color=color, linestyle=line, marker=marker, markersize=5, linewidth=2)
        ax.set_xticks(sorted(data["concurrency"].unique()))
        ax.set_xlabel("Utilizatori concurenți")
        ax.set_ylabel(axis_label(metric))
        ax.set_title(scenario)
    return finish(fig, variant_legend("line"), f"Scalabilitate: mediana {METRICS[metric].label} (IÎ 95% bootstrap)")


def plot_interaction(descriptive, metric, concurrency=None):
    data = descriptive[descriptive["metric"] == metric]
    concurrency = concurrency if concurrency is not None else data["concurrency"].max()
    data = data[data["concurrency"] == concurrency]
    use_style()
    scenarios = sorted(data["scenario"].unique())
    fig, axes = facet_axes(len(scenarios), width=3.6)
    for ax, scenario in zip(axes, scenarios):
        for offset, patterns in zip((-0.03, 0.03), PATTERN_LEVELS):
            xs, ys, low, high = [], [], [], []
            for x, architecture in enumerate(ARCHITECTURES):
                variant = next(v for v, key in VARIANTS.items() if key == (architecture, patterns))
                row = data[(data["scenario"] == scenario) & (data["variant"] == variant)]
                if row.empty:
                    continue
                row = row.iloc[0]
                xs.append(x + offset)
                ys.append(row["median"])
                low.append(row["median"] - row["median_ci_low"])
                high.append(row["median_ci_high"] - row["median"])
            ax.errorbar(xs, ys, yerr=[low, high], color=PATTERN_COLORS[patterns], linestyle=PATTERN_LINES[patterns],
                        marker=PATTERN_MARKERS[patterns], markersize=6, linewidth=2, capsize=3)
        ax.set_xticks([0, 1], [ARCHITECTURE_LABELS[a] for a in ARCHITECTURES])
        ax.set_xlim(-0.4, 1.4)
        ax.set_ylabel(axis_label(metric))
        ax.set_title(scenario)
    handles = [Line2D([], [], color=PATTERN_COLORS[p], linestyle=PATTERN_LINES[p], marker=PATTERN_MARKERS[p], label=p.capitalize())
               for p in PATTERN_LEVELS]
    title = f"Interacțiune arhitectură × design patterns: {METRICS[metric].label}, {concurrency} utilizatori"
    return finish(fig, handles, title, ncol=2)


def plot_effects(contrast_table, metric):
    data = contrast_table[contrast_table["metric"] == metric].copy()
    if data.empty:
        return None
    use_style()
    data["cell"] = data["scenario"] + " · " + data["concurrency"].astype(str) + " utiliz."
    cells = sorted(data["cell"].unique(), key=lambda c: (c.split(" · ")[0], int(c.split(" · ")[1].split()[0])))
    y_of = {cell: i for i, cell in enumerate(reversed(cells))}
    fig, axes = plt.subplots(1, len(CONTRASTS), figsize=(3.4 * len(CONTRASTS), 1.8 + 0.32 * len(cells)), sharey=True, squeeze=False)
    relative = METRICS[metric].relative
    for ax, (name, _, _) in zip(axes[0], CONTRASTS):
        rows = data[data["contrast"] == name]
        for _, row in rows.iterrows():
            y = y_of[row["cell"]]
            ax.plot([row["ci_low"], row["ci_high"]], [y, y], color=TEXT, linewidth=1.5, solid_capstyle="round")
            ax.plot(row["estimate"], y, marker="o", markersize=7, color=TEXT,
                    markerfacecolor=TEXT if row["significant"] else "white", markeredgewidth=1.5)
        ax.axvline(0, color=MUTED, linewidth=1, linestyle=":")
        ax.set_title(name, fontsize=10)
        ax.set_xlabel("Schimbare a medianei B față de A (%)" if relative else "Diferența medianelor B − A")
        ax.grid(axis="y", visible=False)
    axes[0][0].set_yticks(list(y_of.values()), list(y_of.keys()))
    handles = [
        Line2D([], [], marker="o", color=TEXT, linestyle="", markerfacecolor=TEXT, label="semnificativ (p Holm < 0,05)"),
        Line2D([], [], marker="o", color=TEXT, linestyle="", markerfacecolor="white", label="nesemnificativ"),
    ]
    return finish(fig, handles, f"Efecte estimate cu IÎ 95%: {METRICS[metric].label} (A → B, conform comparației)", ncol=2)


def plot_ecdf(requests, concurrency=None):
    if requests is None or requests.empty:
        return None
    concurrency = concurrency if concurrency is not None else requests["concurrency"].max()
    data = requests[(requests["concurrency"] == concurrency) & requests["success"]]
    use_style()
    scenarios = sorted(data["scenario"].astype(str).unique())
    fig, axes = facet_axes(len(scenarios))
    for ax, scenario in zip(axes, scenarios):
        for variant in VARIANT_ORDER:
            values = np.sort(data.loc[(data["scenario"].astype(str) == scenario) & (data["variant"] == variant), "latency_ms"].to_numpy())
            if len(values) == 0:
                continue
            color, line, _, _ = style_of(variant)
            ax.step(values, np.arange(1, len(values) + 1) / len(values), where="post", color=color, linestyle=line, linewidth=2)
        ax.set_xscale("log")
        ax.xaxis.set_major_locator(LogLocator(subs=(1, 2, 5)))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.set_xlabel("Latență (ms, scară logaritmică)")
        ax.set_ylabel("Proporție cumulată a cererilor")
        ax.set_title(scenario)
    return finish(fig, variant_legend("line"), f"Funcția de distribuție empirică a latenței, {concurrency} utilizatori")
