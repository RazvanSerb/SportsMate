import json
import subprocess
import sys
import types
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

from tests.synthetic import synthetic_requests, synthetic_runs

ROOT = Path(__file__).resolve().parents[1]


def write_data(directory):
    directory.mkdir()
    synthetic_runs({"microservices": 1.3}, concurrency=(10, 50)).to_csv(directory / "runs.csv", index=False)
    synthetic_requests().to_csv(directory / "requests.csv", index=False)


def test_command_line_generates_report(tmp_path):
    write_data(tmp_path / "data")
    subprocess.run(
        [sys.executable, "run_analysis.py", "--data", str(tmp_path / "data"), "--out", str(tmp_path / "results")],
        cwd=ROOT, check=True, capture_output=True,
    )
    results = tmp_path / "results"
    report = (results / "report.md").read_text(encoding="utf-8")
    assert "## 2. Impactul global" in report
    for name in ("descriptive", "assumptions", "omnibus", "factorial", "contrasts", "overall", "design"):
        assert (results / "tables" / f"{name}.csv").exists()
    assert (results / "figures" / "efecte_latency_p95_ms.png").exists()
    assert (results / "figures" / "ecdf_latenta.png").exists()
    for line in report.splitlines():
        if line.startswith("!["):
            assert (results / line.split("(")[1].rstrip(")")).exists()


def test_notebook_runs_end_to_end(tmp_path, monkeypatch):
    write_data(tmp_path / "data")
    monkeypatch.setenv("SPORTSMATE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SPORTSMATE_RESULTS_DIR", str(tmp_path / "results"))
    stub_ipython = False
    try:
        import IPython.display  # noqa: F401
    except ImportError:
        stub_ipython = True
        display = types.ModuleType("IPython.display")
        display.display = lambda *args: None
        display.Markdown = str
        monkeypatch.setitem(sys.modules, "IPython", types.ModuleType("IPython"))
        monkeypatch.setitem(sys.modules, "IPython.display", display)

    notebook = json.loads((ROOT / "analysis.ipynb").read_text(encoding="utf-8"))
    namespace = {"__name__": "__main__"}
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            exec(compile("".join(cell["source"]), "analysis.ipynb", "exec"), namespace)
            if stub_ipython:
                sys.modules.pop("IPython", None)
                sys.modules.pop("IPython.display", None)
    assert namespace["report_path"].exists()
    assert not namespace["results"]["contrasts"].empty
