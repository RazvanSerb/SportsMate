import math

import numpy as np
import pandas as pd
from scipy import stats

ALPHA = 0.05
EXACT_SPLITS = 20000


def mann_whitney(a, b, alternative="two-sided"):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) == 0 or len(b) == 0:
        return np.nan, np.nan
    values = np.concatenate([a, b])
    if np.ptp(values) == 0:
        return len(a) * len(b) / 2, 1.0
    splits = math.comb(len(values), len(a))
    if len(np.unique(values)) == len(values) and len(values) <= 40:
        method = "exact"
    elif splits <= EXACT_SPLITS:
        method = stats.PermutationMethod(n_resamples=splits)
    else:
        method = "asymptotic"
    result = stats.mannwhitneyu(a, b, alternative=alternative, method=method)
    return float(result.statistic), float(result.pvalue)


def min_p(n_a, n_b):
    if not n_a or not n_b:
        return np.nan
    return 1 / math.comb(n_a + n_b, n_a)


def cliffs_delta(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) == 0 or len(b) == 0:
        return np.nan
    diff = a[:, None] - b[None, :]
    return float((np.sum(diff > 0) - np.sum(diff < 0)) / diff.size)


def effect_label(delta):
    size = abs(delta)
    if np.isnan(size):
        return "-"
    if size < 0.147:
        return "neglijabil"
    if size < 0.33:
        return "mic"
    if size < 0.474:
        return "mediu"
    return "mare"


def ratio_ci(a, b, n=10000, seed=7):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 2 or len(b) < 2 or np.median(a) <= 0:
        return np.nan, np.nan
    rng = np.random.default_rng(seed)
    ma = np.median(rng.choice(a, (n, len(a))), axis=1)
    mb = np.median(rng.choice(b, (n, len(b))), axis=1)
    valid = ma > 0
    low, high = np.percentile(mb[valid] / ma[valid], [2.5, 97.5])
    return float(low), float(high)


def holm(pvalues):
    p = np.asarray(pvalues, float)
    adjusted = np.full(len(p), np.nan)
    finite = np.where(~np.isnan(p))[0]
    running = 0.0
    for rank, i in enumerate(finite[np.argsort(p[finite])]):
        running = max(running, min(1.0, (len(finite) - rank) * p[i]))
        adjusted[i] = running
    return adjusted


def tost_ratio(a, b, margin=0.05):
    a, b = np.log(np.asarray(a, float)), np.log(np.asarray(b, float))
    if len(a) < 2 or len(b) < 2:
        return np.nan
    low = stats.ttest_ind(b, a + np.log(1 - margin), equal_var=False, alternative="greater").pvalue
    high = stats.ttest_ind(b, a + np.log(1 + margin), equal_var=False, alternative="less").pvalue
    return float(max(low, high))


def wilcoxon(x, y, alternative="two-sided"):
    x, y = np.asarray(x, float), np.asarray(y, float)
    d = x - y
    if np.all(d == 0):
        return np.nan, 1.0
    result = stats.wilcoxon(x, y, zero_method="zsplit", alternative=alternative)
    return float(result.statistic), float(result.pvalue)


OPPOSITE = {"less": "greater", "greater": "less"}


def compare(frame, metric, pairs, group_cols, alternative):
    rows = []
    for keys, cell in frame.groupby(group_cols) if group_cols else [((), frame)]:
        keys = keys if isinstance(keys, tuple) else (keys,)
        for label, first, second in pairs:
            a = cell.loc[cell["variant"] == first, metric].dropna().to_numpy(float)
            b = cell.loc[cell["variant"] == second, metric].dropna().to_numpy(float)
            u, p = mann_whitney(a, b, alternative)
            _, p_opposite = mann_whitney(a, b, OPPOSITE[alternative])
            low, high = ratio_ci(b, a)
            rows.append({
                **dict(zip(group_cols, keys)), "comparatie": label, "a": first, "b": second,
                "n_a": len(a), "n_b": len(b),
                "mediana_a": float(np.median(a)) if len(a) else np.nan,
                "mediana_b": float(np.median(b)) if len(b) else np.nan,
                "raport_a_b": float(np.median(a) / np.median(b)) if len(a) and len(b) and np.median(b) else np.nan,
                "ic95_raport_min": low, "ic95_raport_max": high, "U": u, "p": p, "p_opus": p_opposite,
                "p_min": min_p(len(a), len(b)), "cliff_delta": cliffs_delta(a, b),
            })
    table = pd.DataFrame(rows)
    if table.empty:
        return table
    table["p_holm"] = holm(table["p"])
    table["semnificativ"] = table["p_holm"] < ALPHA
    table["opus"] = holm(table["p_opus"]) < ALPHA
    table["testabil"] = holm(table["p_min"]) < ALPHA
    table["efect"] = table["cliff_delta"].map(effect_label)
    return table.drop(columns=["p_opus", "p_min"])


def valid_tests(table):
    valid = table["p_holm"].notna() if "p_holm" in table else pd.Series(True, index=table.index)
    if "testabil" in table:
        valid &= table["testabil"].astype(bool)
    return valid


def tally(*tables, column="semnificativ"):
    supported = tested = contradicted = 0
    for t in tables:
        if t.empty:
            continue
        valid = valid_tests(t)
        tested += int(valid.sum())
        supported += int((t[column].astype(bool) & valid).sum())
        if "opus" in t:
            contradicted += int((t["opus"].astype(bool) & valid).sum())
    return supported, tested, contradicted


def verdict(supported, tested, contradicted=0, contradictable=None):
    if tested == 0:
        return "neconcludenta (nu exista teste valide)"
    if contradicted and not supported:
        limit = tested if contradictable is None else contradictable
        return "infirmata" if contradicted >= limit else "nesustinuta (unele rezultate in sens opus)"
    if contradicted:
        return "partial sustinuta (rezultate in directii opuse)"
    if supported == tested:
        return "sustinuta"
    if supported == 0:
        return "nesustinuta"
    return "partial sustinuta"
