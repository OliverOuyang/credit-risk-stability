"""Number provenance: every number in finished reports must come from metrics.json, stability.json, config/ or the
constants allowlist. Reports should use placeholders ({{metrics.x}}, {{stability.x}}, {{config.x}}) rendered from those.
The scanner lives in checks/dmw.py (shared, skill data-model-workflow)."""
from checks import dmw
from checks.common import ROOT

SCAN = ["reports/**/*.md", "docs/site/**/*.md", "docs/site/**/*.html", "app/**/*.md"]
RESULTS = ["outputs/metrics.json", "outputs/stability.json"]


def run(root=ROOT):
    return dmw.numbers_check(root, SCAN, RESULTS)


if __name__ == "__main__":
    dmw.finish("numbers", run())
