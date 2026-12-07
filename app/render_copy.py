"""Render app/*.tmpl.md -> app/*.md with the same placeholders as reports (crs.report).
Run after `make stability` / `make report`:  PYTHONPATH=src uv run python app/render_copy.py
The dashboard reads only the rendered .md files and app/data/agg/*.csv."""
import json
from pathlib import Path

from crs.report import render
from crs.target import ROOT

APP = Path(__file__).resolve().parent


def english(t, text):
    """Chinese copy (*_zh.tmpl.md) keeps the list separator; English copy gets commas."""
    return text if t.name.endswith("_zh.tmpl.md") else text.replace("、", ", ")


def rendered():
    metrics = {k: json.loads((ROOT / "outputs" / f"{k}.json").read_text()) for k in ("metrics", "stability", "business")}
    return {t.with_name(t.name.replace(".tmpl", "")): english(t, render(t.read_text(encoding="utf-8"), metrics))
            for t in sorted(APP.glob("*.tmpl.md"))}


if __name__ == "__main__":
    for path, text in rendered().items():
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {path.relative_to(ROOT)}")
