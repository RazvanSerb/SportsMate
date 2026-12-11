import warnings

import numpy as np
import pandas as pd
from scipy import stats

from .config import ALPHA, CONTRASTS, METRICS, N_BOOTSTRAP, SEED, VARIANT_ORDER

CELL = ["scenario", "concurrency"]
TERMS = ["arhitectură", "design patterns", "interacțiune"]


def available_metrics(runs):
    return [m for m in METRICS if m in runs and runs[m].notna().any()]


def values_of(cell, variant, metric):
    return cell.loc[cell["variant"] == variant, metric].dropna().to_numpy(float)


def bootstrap_ci(samples, statistic):
    if any(len(s) < 2 for s in samples) or all(np.ptp(s) == 0 for s in samples):
        value = statistic(*samples, axis=-1)
        return value, value
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        result = stats.bootstrap(
            samples,
            statistic,
            n_resamples=N_BOOTSTRAP,
            method="percentile",
            vectorized=True,
            rng=np.random.default_rng(SEED),
        )
    return result.confidence_interval.low, result.confidence_interval.high


def median_stat(x, axis=-1):
    return np.median(x, axis=axis)


def median_ratio(a, b, axis=-1):
    return np.median(b, axis=axis) / np.median(a, axis=axis)


def median_difference(a, b, axis=-1):
    return np.median(b, axis=axis) - np.median(a, axis=axis)


def describe(runs, metric):
    rows = []
    for (scenario, concurrency, variant), group in runs.groupby(CELL + ["variant"], observed=True):
        x = group[metric].dropna().to_numpy(float)
        if len(x) == 0:
            continue
        low, high = bootstrap_ci((x,), median_stat)
        rows.append({
            "scenario": scenario,
            "concurrency": concurrency,
            "variant": variant,
            "metric": metric,
            "n": len(x),
            "mean": x.mean(),
            "sd": x.std(ddof=1) if len(x) > 1 else np.nan,
            "cv_pct": 100 * x.std(ddof=1) / x.mean() if len(x) > 1 and x.mean() != 0 else np.nan,
            "median": np.median(x),
            "q1": np.percentile(x, 25),
            "q3": np.percentile(x, 75),
            "min": x.min(),
            "max": x.max(),
            "median_ci_low": low,
            "median_ci_high": high,
        })
    return pd.DataFrame(rows)


def cliffs_delta_magnitude(delta):
    size = abs(delta)
    if size < 0.147:
        return "neglijabil"
    if size < 0.33:
        return "mic"
    if size < 0.474:
        return "mediu"
    return "mare"


def compare(a, b, relative=True):
    n_a, n_b = len(a), len(b)
    combined = np.concatenate([a, b])
    if np.ptp(combined) == 0:
        u, p = n_a * n_b / 2, 1.0
    else:
        method = "exact" if len(np.unique(combined)) == len(combined) else "asymptotic"
        result = stats.mannwhitneyu(b, a, alternative="two-sided", method=method)
        u, p = result.statistic, result.pvalue
    delta = 2 * u / (n_a * n_b) - 1
    if relative and np.median(a) > 0:
        ratio = np.median(b) / np.median(a)
        low, high = bootstrap_ci((a, b), median_ratio)
        estimate, ci_low, ci_high = 100 * (ratio - 1), 100 * (low - 1), 100 * (high - 1)
        estimate_type = "change_pct"
    else:
        estimate = np.median(b) - np.median(a)
        ci_low, ci_high = bootstrap_ci((a, b), median_difference)
        estimate_type = "difference"
    return {
        "n_a": n_a,
        "n_b": n_b,
        "median_a": np.median(a),
        "median_b": np.median(b),
        "U": u,
        "p": p,
        "cliffs_delta": delta,
        "magnitude": cliffs_delta_magnitude(delta),
        "hodges_lehmann": np.median(np.subtract.outer(b, a)),
        "estimate_type": estimate_type,
        "estimate": estimate,
        "ci_low": ci_low,
        "ci_high": ci_high,
    }


def holm(pvalues):
    p = np.asarray(pvalues, float)
    adjusted = np.full(len(p), np.nan)
    valid = np.flatnonzero(~np.isnan(p))
    m = len(valid)
    running = 0.0
    for rank, idx in enumerate(valid[np.argsort(p[valid])]):
        running = max(running, min(1.0, (m - rank) * p[idx]))
        adjusted[idx] = running
    return adjusted


def direction(row, metric):
    if not row["significant"]:
        return "fără diferență semnificativă"
    higher = row["estimate"] > 0
    return "mai slabă" if higher == METRICS[metric].lower_is_better else "mai bună"


def contrasts(runs, metrics):
    rows = []
    for (scenario, concurrency), cell in runs.groupby(CELL):
        for metric in metrics:
            family = []
            for name, variant_a, variant_b in CONTRASTS:
                a, b = values_of(cell, variant_a, metric), values_of(cell, variant_b, metric)
                if len(a) < 2 or len(b) < 2:
                    continue
                row = {
                    "scenario": scenario,
                    "concurrency": concurrency,
                    "metric": metric,
                    "contrast": name,
                    "variant_a": variant_a,
                    "variant_b": variant_b,
                }
                row.update(compare(a, b, METRICS[metric].relative))
                family.append(row)
            for row, p_holm in zip(family, holm([r["p"] for r in family])):
                row["p_holm"] = p_holm
                row["significant"] = p_holm < ALPHA
                row["direction"] = direction(row, metric)
            rows.extend(family)
    return pd.DataFrame(rows)


def omnibus(runs, metrics):
    rows = []
    for (scenario, concurrency), cell in runs.groupby(CELL):
        for metric in metrics:
            groups = [values_of(cell, v, metric) for v in VARIANT_ORDER]
            groups = [g for g in groups if len(g) >= 2]
            if len(groups) < 2:
                continue
            n = sum(len(g) for g in groups)
            if np.ptp(np.concatenate(groups)) == 0:
                h, p = 0.0, 1.0
            else:
                h, p = stats.kruskal(*groups)
            rows.append({
                "scenario": scenario,
                "concurrency": concurrency,
                "metric": metric,
                "groups": len(groups),
                "n": n,
                "H": h,
                "df": len(groups) - 1,
                "p": p,
                "epsilon_squared": h / (n - 1),
            })
    return pd.DataFrame(rows)


def assumptions(runs, metrics):
    rows = []
    for (scenario, concurrency), cell in runs.groupby(CELL):
        for metric in metrics:
            groups = {v: values_of(cell, v, metric) for v in VARIANT_ORDER}
            groups = {v: g for v, g in groups.items() if len(g) >= 3}
            if len(groups) < 2:
                continue
            row = {"scenario": scenario, "concurrency": concurrency, "metric": metric}
            for variant, g in groups.items():
                row[f"shapiro_p_{variant}"] = stats.shapiro(g).pvalue if np.ptp(g) > 0 else np.nan
            shapiro = [p for k, p in row.items() if k.startswith("shapiro_p_") and not np.isnan(p)]
            row["normal_all_groups"] = bool(shapiro) and min(shapiro) >= ALPHA
            values = list(groups.values())
            row["levene_p"] = stats.levene(*values, center="median").pvalue if np.ptp(np.concatenate(values)) > 0 else np.nan
            row["equal_variances"] = bool(row["levene_p"] >= ALPHA) if not np.isnan(row["levene_p"]) else np.nan
            rows.append(row)
    return pd.DataFrame(rows)


def effect_codes(cell):
    a = np.where(cell["architecture"] == "microservices", 1.0, -1.0)
    b = np.where(cell["patterns"] == "cu patterns", 1.0, -1.0)
    return a, b


def linear_anova(y, a, b):
    ones = np.ones_like(y)
    full = np.column_stack([ones, a, b, a * b])
    beta, rss_full = fit(full, y)
    df_resid = len(y) - full.shape[1]
    rows = []
    for index, term in enumerate(TERMS, start=1):
        _, rss_reduced = fit(np.delete(full, index, axis=1), y)
        ss = rss_reduced - rss_full
        with np.errstate(divide="ignore", invalid="ignore"):
            f = ss / (rss_full / df_resid)
            eta = ss / (ss + rss_full)
        rows.append({
            "term": term,
            "df1": 1,
            "df2": df_resid,
            "F": f,
            "p": stats.f.sf(f, 1, df_resid) if np.isfinite(f) else np.nan,
            "partial_eta_squared": eta,
            "coefficient": beta[index],
        })
    return rows, y - full @ beta


def fit(x, y):
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    residuals = y - x @ beta
    return beta, float(residuals @ residuals)


def aligned_rank_anova(cell, metric):
    y = cell[metric].to_numpy(float)
    grand = y.mean()
    by_a = cell.groupby("architecture")[metric].transform("mean").to_numpy()
    by_b = cell.groupby("patterns")[metric].transform("mean").to_numpy()
    by_ab = cell.groupby(["architecture", "patterns"])[metric].transform("mean").to_numpy()
    residual = y - by_ab
    effects = {
        "arhitectură": by_a - grand,
        "design patterns": by_b - grand,
        "interacțiune": by_ab - by_a - by_b + grand,
    }
    a, b = effect_codes(cell)
    rows = []
    for term, effect in effects.items():
        ranks = stats.rankdata(residual + effect)
        term_rows, _ = linear_anova(ranks, a, b)
        row = next(r for r in term_rows if r["term"] == term)
        row.pop("coefficient")
        rows.append(row)
    return rows


def log_anova(cell, metric):
    y = cell[metric].to_numpy(float)
    a, b = effect_codes(cell)
    rows, residuals = linear_anova(np.log(y), a, b)
    shapiro_p = stats.shapiro(residuals).pvalue if len(y) >= 3 and np.ptp(residuals) > 0 else np.nan
    for row in rows:
        scale = 4 if row["term"] == "interacțiune" else 2
        row["ratio"] = float(np.exp(scale * row.pop("coefficient")))
        row["residual_shapiro_p"] = shapiro_p
    return rows


def factorial(runs, metrics):
    rows = []
    for (scenario, concurrency), cell in runs.groupby(CELL):
        for metric in metrics:
            data = cell.dropna(subset=[metric])
            counts = data.groupby(["architecture", "patterns"]).size()
            if len(counts) < 4 or counts.min() < 2:
                continue
            methods = [("ART", aligned_rank_anova(data, metric))]
            if (data[metric] > 0).all():
                methods.append(("ANOVA log", log_anova(data, metric)))
            for method, method_rows in methods:
                for row in method_rows:
                    row.update(scenario=scenario, concurrency=concurrency, metric=metric, method=method)
                    row["significant"] = bool(row["p"] < ALPHA) if not np.isnan(row["p"]) else False
                    rows.append(row)
    columns = ["scenario", "concurrency", "metric", "method", "term", "df1", "df2", "F", "p",
               "significant", "partial_eta_squared", "ratio", "residual_shapiro_p"]
    return pd.DataFrame(rows).reindex(columns=columns)


def overall_impact(contrast_table):
    rows = []
    for (metric, contrast), group in contrast_table.groupby(["metric", "contrast"], sort=False):
        relative = METRICS[metric].relative
        estimates = group.loc[group["estimate_type"] == ("change_pct" if relative else "difference"), "estimate"]
        if relative:
            typical = 100 * (np.exp(np.log1p(estimates / 100).mean()) - 1)
        else:
            typical = estimates.mean()
        rows.append({
            "metric": metric,
            "contrast": contrast,
            "estimate_type": "change_pct" if relative else "difference",
            "cells": len(group),
            "typical_change": typical,
            "min_change": estimates.min(),
            "max_change": estimates.max(),
            "significant_worse": int((group["direction"] == "mai slabă").sum()),
            "significant_better": int((group["direction"] == "mai bună").sum()),
            "not_significant": int((~group["significant"]).sum()),
        })
    return pd.DataFrame(rows)


def analyze(runs, metrics=None):
    metrics = metrics or available_metrics(runs)
    descriptive = pd.concat([describe(runs, m) for m in metrics], ignore_index=True)
    contrast_table = contrasts(runs, metrics)
    return {
        "descriptive": descriptive,
        "assumptions": assumptions(runs, metrics),
        "omnibus": omnibus(runs, metrics),
        "factorial": factorial(runs, metrics),
        "contrasts": contrast_table,
        "overall": overall_impact(contrast_table) if not contrast_table.empty else pd.DataFrame(),
    }
