import ast
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import pandas as pd
from radon.complexity import cc_visit
from radon.metrics import mi_visit
from radon.raw import analyze

from . import config as cfg

SCENARIO_INFO = {
    "S1": ("regula noua de validare la inscriere (o singura participare simultana)", "Chain of Responsibility", "reverse"),
    "S2": ("al doilea algoritm de calcul al Trust Score-ului", "Strategy", "reverse"),
    "S3": ("stare noua de eveniment: anulat", "State", "forward"),
    "S4": ("redenumirea coloanei events.location in events.venue", "Repository", "forward"),
}
DATA_MODULES = {"events", "participants", "users", "friendships", "feedback", "messages"}
IO_HELPERS = {f"{prefix}io_{verb}" for prefix in ("", "_") for verb in ("get", "post", "put", "patch", "delete")}
COMPLEX_CC = 10


def is_test(path):
    return "/tests/" in f"/{path}" or Path(path).name.startswith("test_")


def deploy_unit(variant, path):
    parts = Path(path).parts
    if parts[0] == "services":
        return parts[1] if cfg.VARIANTS[variant]["kind"] == "ms" else "monolith"
    if parts[0] == "infrastructure" and len(parts) > 1:
        return parts[1]
    return "compose"


def patch_path(scenario, variant):
    return cfg.SCENARIOS / scenario / f"{variant}.patch"


def git_apply(directory, *args, check=False):
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(Path(directory).parent))
    return subprocess.run(["git", "apply", *args], cwd=directory, env=env, check=check, capture_output=True, text=True)


def numstat(scenario, variant):
    out = git_apply(cfg.ROOT / variant, "--numstat", str(patch_path(scenario, variant)), check=True).stdout
    rows = []
    for line in out.strip().splitlines():
        added, deleted, path = line.split("\t")
        rows.append({"path": path, "added": int(added), "deleted": int(deleted)})
    return rows


def hunks_per_file(scenario, variant):
    counts, old, current = defaultdict(int), None, None
    for line in patch_path(scenario, variant).read_text().splitlines():
        if line.startswith("diff --git"):
            old = current = None
        elif line.startswith("--- "):
            old = line[6:] if line.startswith("--- a/") else None
        elif line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else old
        elif line.startswith("@@") and current:
            counts[current] += 1
    return counts


def check_patch(scenario, variant):
    reverse = SCENARIO_INFO[scenario][2] == "reverse"
    args = ["--check"] + (["-R"] if reverse else []) + [str(patch_path(scenario, variant))]
    return git_apply(cfg.ROOT / variant, *args).returncode == 0


def scenario_effort():
    rows = []
    for scenario in SCENARIO_INFO:
        for variant in cfg.ORDER:
            files = numstat(scenario, variant)
            hunks = hunks_per_file(scenario, variant)
            prod = [f for f in files if not is_test(f["path"])]
            tests = [f for f in files if is_test(f["path"])]
            units = sorted({deploy_unit(variant, f["path"]) for f in prod} - {"compose"}) or ["compose"]
            rows.append({
                "scenariu": scenario, "variant": variant,
                "fisiere": len(prod),
                "linii": sum(f["added"] + f["deleted"] for f in prod),
                "linii_adaugate": sum(f["added"] for f in prod),
                "linii_sterse": sum(f["deleted"] for f in prod),
                "locuri_editate": sum(hunks.get(f["path"], 0) for f in prod),
                "fisiere_teste": len(tests),
                "linii_teste": sum(f["added"] + f["deleted"] for f in tests),
                "unitati_deploy": ", ".join(units),
                "nr_unitati_deploy": len(units),
                "patch_valid": check_patch(scenario, variant),
            })
    return pd.DataFrame(rows)


def test_commands(variant):
    if cfg.VARIANTS[variant]["kind"] == "ms":
        return [(Path("services") / s, [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]) for s in cfg.MS_SERVICES]
    return [(Path("services"), [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"])]


def run_tests(directory, variant):
    env = {k: v for k, v in os.environ.items() if k not in ("JWT_SECRET", "REFRESH_SECRET", "DATABASE_URL")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    passed = failed = broken = 0
    for sub, command in test_commands(variant):
        result = subprocess.run(command, cwd=directory / sub, capture_output=True, text=True, env=env)
        tail = result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""
        ran = sum(int(n) for n in re.findall(r"(\d+) passed", tail))
        passed += ran
        failed += sum(int(n) for n in re.findall(r"(\d+) (?:failed|error)", tail))
        broken += result.returncode not in (0, 1) or ran == 0
    return passed, failed, broken


def test_report(result):
    passed, failed, broken = result
    return f"{passed} trec, {failed} pica" + (f", {broken} suite nerulate" if broken else "")


def verify_scenario(scenario, variant):
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / variant
        shutil.copytree(cfg.ROOT / variant, copy, ignore=shutil.ignore_patterns("__pycache__", "node_modules", ".venv"))
        before = run_tests(copy, variant)
        reverse = SCENARIO_INFO[scenario][2] == "reverse"
        git_apply(copy, *(["-R"] if reverse else []), str(patch_path(scenario, variant)), check=True)
        after = run_tests(copy, variant)
    if reverse:
        before, after = after, before
    return {"scenariu": scenario, "variant": variant, "teste_fara_schimbare": test_report(before),
            "teste_cu_schimbare": test_report(after), "ok": not any(before[1:] + after[1:])}


def source_files(variant):
    base = cfg.ROOT / variant / "services"
    return sorted(p for p in base.rglob("*.py") if not is_test(str(p.relative_to(base))) and "__pycache__" not in p.parts)


def module_of(variant, path):
    rel = path.relative_to(cfg.ROOT / variant / "services")
    name = rel.as_posix()
    if cfg.VARIANTS[variant]["kind"] == "ms":
        service = rel.parts[0].replace("-service", "")
        if service == "io":
            return "date"
        if rel.name == "repository.py":
            return "date"
        return service
    if rel.parts[0] == "data" or rel.name in ("database.py", "event_repository.py", "trust_repository.py"):
        return "date"
    for prefix, module in (("auth", "auth"), ("event", "event"), ("trust", "trust"), ("social", "social"),
                           ("states", "event"), ("join_validators", "event"), ("circuit_breaker", "event"), ("scoring", "trust")):
        if name.startswith(prefix):
            return module
    return "aplicatie"


def flatten(blocks):
    found = []
    for block in blocks:
        if hasattr(block, "methods"):
            continue
        found.append(block)
        found += flatten(getattr(block, "closures", []))
    return found


def file_metrics():
    rows, functions = [], []
    for variant in cfg.ORDER:
        for path in source_files(variant):
            code = path.read_text()
            raw = analyze(code)
            blocks = flatten(cc_visit(code))
            module = module_of(variant, path)
            rows.append({
                "variant": variant, "fisier": path.relative_to(cfg.ROOT / variant).as_posix(), "modul": module,
                "sloc": raw.sloc, "mi": mi_visit(code, multi=True),
                "functii": len(blocks), "cc_max": max((b.complexity for b in blocks), default=0),
            })
            for block in blocks:
                functions.append({"variant": variant, "modul": module, "functie": block.fullname,
                                  "cc": block.complexity, "fisier": rows[-1]["fisier"]})
    return pd.DataFrame(rows), pd.DataFrame(functions)


def static_summary(files, functions):
    out = files.groupby("variant").agg(fisiere=("fisier", "count"), sloc=("sloc", "sum"))
    out = out.join(functions.groupby("variant").agg(functii=("cc", "size"), cc_total=("cc", "sum"),
                                                    cc_median=("cc", "median"), cc_max=("cc", "max")))
    complex_ = functions[functions["cc"] > COMPLEX_CC].groupby("variant").size()
    out["functii_complexe"] = complex_.reindex(out.index).fillna(0).astype(int)
    out["cc_la_100_sloc"] = 100 * out["cc_total"] / out["sloc"]
    return out


def normalized_lines(path):
    lines = []
    for number, line in enumerate(path.read_text().splitlines(), 1):
        text = line.strip()
        if not text or text.startswith("#") or text.startswith(("import ", "from ")):
            continue
        lines.append((number, re.sub(r"\s+", " ", text)))
    return lines


def duplication(window=6):
    rows = []
    for variant in cfg.ORDER:
        seen, files = defaultdict(list), {}
        for path in source_files(variant):
            lines = normalized_lines(path)
            files[path] = lines
            for i in range(len(lines) - window + 1):
                key = hashlib.sha1("\n".join(t for _, t in lines[i:i + window]).encode()).hexdigest()
                seen[key].append((path, i))
        duplicated = defaultdict(set)
        for places in seen.values():
            if len(places) > 1:
                for path, i in places:
                    duplicated[path].update(range(i, i + window))
        total = sum(len(v) for v in files.values())
        dup = sum(len(v) for v in duplicated.values())
        rows.append({"variant": variant, "linii_normalizate": total, "linii_duplicate": dup,
                     "duplicare_pct": 100 * dup / total if total else 0.0})
    return pd.DataFrame(rows)


def data_access_calls(variant, path):
    tree = ast.parse(path.read_text())
    aliases = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "data":
            aliases.update(a.asname or a.name for a in node.names if a.name in DATA_MODULES)

    def visit(node, inside_helper):
        count = 0
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in IO_HELPERS:
            inside_helper = True
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in IO_HELPERS:
                count += 1
            elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                if func.value.id in aliases:
                    count += 1
                elif (func.value.id == "requests" and not inside_helper and node.args
                      and "io_base_url" in ast.unparse(node.args[0])):
                    count += 1
        return count + sum(visit(child, inside_helper) for child in ast.iter_child_nodes(node))

    return visit(tree, False)


def http_services(path):
    return set(re.findall(r'os\.environ\.get\("(\w+)_BASE_URL"', path.read_text()))


def resolve_import(root, name):
    base = root.joinpath(*name.split("."))
    for candidate in (base.with_suffix(".py"), base / "__init__.py"):
        if candidate.exists():
            return candidate
    return None


def repository_owner(variant, path):
    rel = path.relative_to(cfg.ROOT / variant / "services")
    if rel.name == "repository.py":
        return rel.parts[0].replace("-service", "")
    if rel.name.endswith("_repository.py"):
        return rel.name.removesuffix("_repository.py")
    return None


def module_dependencies(variant, path):
    base = cfg.ROOT / variant / "services"
    root = base / path.relative_to(base).parts[0] if cfg.VARIANTS[variant]["kind"] == "ms" else base
    names = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{a.name}" for a in node.names)
    imported = {resolve_import(root, name) for name in names} - {None, path}
    found = {module_of(variant, f) for f in imported}
    found |= {"date" if service == "IO" else service.lower() for service in http_services(path)}
    return found


def coupling():
    rows = []
    for variant in cfg.ORDER:
        for path in source_files(variant):
            module = module_of(variant, path)
            if module == "date":
                continue
            rows.append({
                "variant": variant, "fisier": path.relative_to(cfg.ROOT / variant).as_posix(), "modul": module,
                "acces_direct_date": data_access_calls(variant, path),
            })
    return pd.DataFrame(rows)


def dependencies():
    rows = []
    for variant in cfg.ORDER:
        found = defaultdict(set)
        for path in source_files(variant):
            module = repository_owner(variant, path) or module_of(variant, path)
            if module != "date":
                found[module] |= module_dependencies(variant, path) - {module}
        rows += [{"variant": variant, "modul": module, "dependente": ", ".join(sorted(deps)), "nr_dependente": len(deps)}
                 for module, deps in found.items()]
    return pd.DataFrame(rows)


def common_mi(files, pairs):
    values = {}
    for _, base, dp in pairs:
        name = files["fisier"].str.replace("-service/", "/", regex=False)
        shared = set(name[files["variant"] == base]) & set(name[files["variant"] == dp])
        for variant in (base, dp):
            part = files[(files["variant"] == variant) & name.isin(shared)]
            values[variant] = (part["mi"] * part["sloc"]).sum() / part["sloc"].sum()
    return pd.Series(values)
