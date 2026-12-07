"""Dashboard (app/): rendered copy is current, the app reads only aggregate tables, R1 matches the analysis, and it runs.
The AppTest tests need streamlit (app/requirements.txt, not in uv.lock); CI skips them, run locally with
`uv run --with-requirements app/requirements.txt pytest -q tests/test_app.py`."""
import builtins
import io
import json
import re
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
sys.path.insert(0, str(APP))


def test_rendered_copy_is_current():
    from render_copy import rendered
    out = rendered()
    assert out, "no app/*.tmpl.md found"
    for path, text in out.items():
        assert path.exists() and path.read_text(encoding="utf-8") == text, (
            f"{path.relative_to(ROOT)} is stale: run `PYTHONPATH=src uv run python app/render_copy.py`")


def test_app_source_has_no_row_level_paths():
    """Cheap static guard; the runtime whitelist in test_app_reads_only_aggregates is the real check."""
    src = (APP / "streamlit_app.py").read_text(encoding="utf-8")
    assert not re.search(r"data/(raw|interim)|\"raw\"|\"interim\"|parquet|outputs|import crs|from crs", src)


# Runtime whitelist -------------------------------------------------------------------------------------------
ALLOWED = [lambda r: r.startswith("app/data/agg/") and r.endswith(".csv"),
           lambda r: r in ("app/summary.md", "app/summary_zh.md"),
           lambda r: re.fullmatch(r"config/[a-z_]+\.yaml", r) is not None,
           lambda r: r == ".streamlit/config.toml"]  # theme only, read by streamlit itself


def run_recording(script, monkeypatch):
    """Run the app with AppTest and record every file under the repo it opens (pandas, pathlib, open)."""
    from streamlit.testing.v1 import AppTest
    opened = set()

    def note(p):
        try:
            r = Path(p).resolve().relative_to(ROOT).as_posix()
        except (TypeError, ValueError):
            return
        if r.startswith(".venv/"):  # library internals (package metadata), not app data
            return
        if r != script.relative_to(ROOT).as_posix():  # AppTest reads the script itself
            opened.add(r)

    def wrap(fn, arg=0):
        def inner(*a, **kw):
            target = a[arg] if len(a) > arg else None
            if isinstance(target, (str, Path)):
                note(target)
            return fn(*a, **kw)
        return inner

    monkeypatch.setattr(builtins, "open", wrap(builtins.open))
    monkeypatch.setattr(io, "open", wrap(io.open))
    monkeypatch.setattr(pd, "read_csv", wrap(pd.read_csv))
    monkeypatch.setattr(pd, "read_parquet", wrap(pd.read_parquet))
    for name in ("read_text", "read_bytes", "open"):
        monkeypatch.setattr(Path, name, wrap(getattr(Path, name)))
    at = AppTest.from_file(str(script), default_timeout=60).run()
    return at, opened


def bad(opened):
    return sorted(r for r in opened if not any(ok(r) for ok in ALLOWED))


def test_app_reads_only_aggregates(monkeypatch):
    pytest.importorskip("streamlit")
    at, opened = run_recording(APP / "streamlit_app.py", monkeypatch)
    assert not at.exception
    assert any(r.startswith("app/data/agg/") for r in opened)
    assert not bad(opened), f"app opened files outside the whitelist: {bad(opened)}"


def test_whitelist_catches_path_built_in_a_variable(monkeypatch):
    """Red test: a read hidden behind a variable-built path must be caught."""
    pytest.importorskip("streamlit")
    script = APP / "_tmp_bad_app.py"
    script.write_text((APP / "streamlit_app.py").read_text(encoding="utf-8") +
                      '\n_p = ROOT / "da" "ta" / ("in" + "terim") / "model_frame.parquet"\n'
                      'try:\n    pd.read_parquet(_p)\nexcept Exception:\n    pass\n', encoding="utf-8")
    try:
        _, opened = run_recording(script, monkeypatch)
    finally:
        script.unlink()
    assert "data/interim/model_frame.parquet" in bad(opened)


# R1 rule matches the analysis --------------------------------------------------------------------------------
def test_r1_matches_stability_json():
    """Runs in CI too (no streamlit needed): the app's R1 copy must flag the quarters the analysis flagged."""
    import yaml
    src = (APP / "streamlit_app.py").read_text(encoding="utf-8")
    ns = {}
    exec(src[src.index("def r1_fires"):src.index("\n\n\ndef ", src.index("def r1_fires"))], ns)
    q = pd.read_csv(APP / "data" / "agg" / "quarterly.csv")
    stab = json.loads((ROOT / "outputs" / "stability.json").read_text())
    cfg = yaml.safe_load((ROOT / "config" / "stability.yaml").read_text())
    act, k = stab["psi_thresholds"][1], cfg["rules"]["consecutive_quarters"]
    for m in ("scorecard", "lightgbm"):
        got = [q.quarter[i] for i in range(len(q)) if ns["r1_fires"](q, i, f"psi_ref_rolling_{m}", act, k)]
        assert got == stab["rules"][m]["ref_rolling_fired_act"], m


def test_app_runs():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(APP / "streamlit_app.py"), default_timeout=60).run()
    assert not at.exception
    assert len(at.metric) == 6  # 5 stability cards + approval rate (MULT-418)
    at.radio[0].set_value("lightgbm").run()
    at.select_slider[0].set_value("2020Q4").run()
    assert not at.exception
    at.radio[0].set_value("scorecard").run()
    at.select_slider[0].set_value("2019Q4").run()
    assert not at.exception and at.error, "2019Q4 scorecard should show the R1 alert"
    assert at.title[0].value == "贷前风控模型稳定性监控"  # Chinese-first UI (design doc), English summary in a tab
    assert [t.label for t in at.tabs][:2] == ["中文摘要", "English summary"]
