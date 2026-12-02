"""Dashboard (app/): rendered copy is current, the app reads only aggregate tables, and it runs."""
import re
import sys
from pathlib import Path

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


def test_app_reads_only_aggregates():
    """Every file the app opens must be an aggregate table, the rendered copy or a config file."""
    src = (APP / "streamlit_app.py").read_text(encoding="utf-8")
    assert not re.search(r"data/(raw|interim)|parquet|outputs/", src)
    opened = re.findall(r'\(\s*(AGG|APP|ROOT)\s*/\s*"([^"]+)"', src)
    assert opened
    for base, name in opened:
        assert (base == "AGG" and name.endswith(".csv")) or (base == "APP" and name == "summary.md") or (
            base == "ROOT" and name == "config"), f"app opens {base}/{name}"


def test_app_runs():
    pytest.importorskip("streamlit")  # not in uv.lock; installed from app/requirements.txt
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(APP / "streamlit_app.py"), default_timeout=60).run()
    assert not at.exception
    assert len(at.metric) == 5
    at.radio[0].set_value("lightgbm").run()
    at.select_slider[0].set_value("2020Q4").run()
    assert not at.exception
