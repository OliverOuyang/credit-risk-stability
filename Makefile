.PHONY: setup manifest verify-raw bad-counts frame stability-frame model stability business report test check check-record all

setup:
	uv sync
	git config core.hooksPath .githooks

# sha256 of every raw file; raw files themselves never leave this machine.
manifest:
	cd data/raw && find . -type f ! -name '.*' | sort | xargs shasum -a 256 > ../manifest.sha256

# Re-hash local raw files; fails if they drifted from the committed manifest (frame.py runs the same check).
verify-raw:
	uv run python -m checks.dmw verify-manifest data/manifest.sha256 data/raw

bad-counts:
	PYTHONPATH=src uv run python -m crs.target data/raw > docs/bad_counts_raw.md

# Needs data/raw. frame -> data/interim/model_frame.parquet; model -> outputs/metrics.json + figure.
frame:
	PYTHONPATH=src uv run python -m crs.frame

# Every labelled vintage incl. gap years -> data/interim/stability_frame.parquet (not committed).
stability-frame:
	PYTHONPATH=src uv run python -m crs.frame --all

model:
	PYTHONPATH=src uv run python -m crs.model

# Needs both frames and outputs/metrics.json -> outputs/stability.json, app/data/agg/*.csv, figures.
stability:
	PYTHONPATH=src uv run python -m crs.stability

# Needs both frames and outputs/metrics.json -> outputs/business.json, app/data/agg/approval_quarterly.csv, figures.
business:
	PYTHONPATH=src uv run python -m crs.business

report:
	PYTHONPATH=src uv run python -m crs.report
	PYTHONPATH=src uv run python reports/overview/stability_overview.py
	PYTHONPATH=src uv run python reports/overview/business_overview.py

test:
	uv run pytest -q

# Runs every check in checks/checks.yaml (no early stop). Fails on any problem, and on any "not checked"
# item that outputs/data_check_record.json does not cover.
check: test
	PYTHONPATH=src uv run python -m checks.dmw run

# On the machine with data: every check must really run; writes outputs/data_check_record.json (commit it).
# Rebuilds the frames first so the record never vouches for tables built by older code.
check-record: frame stability-frame test
	PYTHONPATH=src uv run python -m checks.dmw run --write-record

all: verify-raw bad-counts frame stability-frame model stability business report check-record
