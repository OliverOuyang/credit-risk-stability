"""Shared check library for data / model / business-conclusion projects (skill data-model-workflow, MULT-581).

Copy this file into a project as checks/dmw.py; do not edit the copy, change it in oliver-agent-kit and copy again.
Needs PyYAML. Five pieces:
  1. tri-state results: a check exits 0 ok / 1 problem / 3 not checked (skip() + finish()).
  2. check record: `run` runs every check; `run --write-record` (local, real data) writes outputs/data_check_record.json;
     elsewhere (CI) a not-checked item passes only if that record covers it with matching fingerprints.
  3. provenance: result files carry data manifest, config, code and lock hashes, commit, seed and run count.
  4. protected list: files whose change needs the owner's confirmation; read from the base ref, so a PR can't loosen it.
  5. number provenance: every number in a report must come from a result file or config.

    python -m checks.dmw run [--write-record] [--config checks/checks.yaml]
    python -m checks.dmw verify-manifest data/manifest.sha256 data/raw
    python -m checks.dmw protected --base origin/main [--list checks/protected.txt]
"""
import argparse
import datetime
import fnmatch
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

import yaml

OK, FAIL, NOT_CHECKED = 0, 1, 3
STATUS = {OK: "ok", FAIL: "fail", NOT_CHECKED: "not_checked"}
_skipped = []


# 1. tri-state ---------------------------------------------------------------------------------------------
def skip(what, key=None):
    """Record a part of a check that could not run (missing data, missing secret file...). Never silent.
    key: short stable id; accepted_gaps in checks.yaml accept gaps per key, not per whole check."""
    _skipped.append((key or what, what))
    print(f"  not checked: {what}", file=sys.stderr)


def finish(name, violations):
    """Print the result and exit 0 (ok), 1 (problems) or 3 (no problems found, but some parts not checked)."""
    for v in violations:
        print(f"[{name}] {v}", file=sys.stderr)
    skipped = list(_skipped)
    _skipped.clear()
    if violations:
        print(f"[{name}] FAIL {len(violations)}")
        sys.exit(FAIL)
    if skipped:
        print(f"[{name}] NOT CHECKED {len(skipped)}: " + "; ".join(w for _, w in skipped))
        for k, _ in skipped:
            print(f"DMW-SKIP {k}")   # read by run_checks
        sys.exit(NOT_CHECKED)
    print(f"[{name}] ok")
    sys.exit(OK)


# 3. provenance (also the record's fingerprint) ------------------------------------------------------------
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def config_hash(root, names=None, config_dir="config"):
    """Hash of the parsed yaml (comments and key order don't count). names=None: every file in config_dir."""
    d = Path(root) / config_dir
    names = sorted(names or [p.stem for p in d.glob("*.yaml")])
    parsed = {n: yaml.safe_load((d / f"{n}.yaml").read_text()) for n in names}
    return hashlib.sha256(json.dumps(parsed, sort_keys=True, default=str).encode()).hexdigest()


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout.strip()


def code_hash(root, paths):
    """Hash of every file under `paths` (path + content; __pycache__ ignored): a code change makes results stale."""
    h = hashlib.sha256()
    for d in sorted(paths):
        for f in sorted(p for p in (Path(root) / d).rglob("*") if p.is_file() and "__pycache__" not in p.parts):
            h.update(f.relative_to(root).as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


def fingerprint(root, manifest="data/manifest.sha256", config_names=None, lock="uv.lock", code=()):
    root = Path(root)
    return {"data_manifest": sha256(root / manifest), "config": config_hash(root, config_names),
            "config_names": sorted(config_names) if config_names else "all", "lock": sha256(root / lock),
            "code": code_hash(root, code), "code_paths": sorted(code)}


FINGERPRINT_KEYS = ("data_manifest", "config", "lock", "code")


def provenance(root, seed, runs, config_names=None, code=(), manifest="data/manifest.sha256", lock="uv.lock"):
    """Block to store under "provenance" in a result file. code: dirs whose files produce the result (e.g. ["src"]).
    `runs`: how many runs the reported numbers cover (report all of them or their range, never the best one).
    dirty ignores outputs/: writing the first result file must not mark the second one dirty."""
    dirty = git(root, "status", "--porcelain", "--untracked-files=no", "--", ".", ":!outputs")
    return {**fingerprint(root, manifest, config_names, lock, code), "commit": git(root, "rev-parse", "HEAD"),
            "dirty": bool(dirty), "seed": seed, "runs": runs}


def stale(recorded, root, manifest="data/manifest.sha256", lock="uv.lock"):
    """Fingerprint keys whose current value differs from the recorded one ([] = still current)."""
    if not recorded:
        return ["provenance block missing (rerun the producer)"]
    names = recorded.get("config_names")
    now = fingerprint(root, manifest, None if names in (None, "all") else names, lock, recorded.get("code_paths", ()))
    return [f"{k} changed since the result was produced" for k in FINGERPRINT_KEYS if recorded.get(k) != now[k]]


def verify_manifest(manifest, data_dir):
    """Re-hash data files against a `shasum -a 256` manifest. Returns problems ([] = data unchanged)."""
    want = {}
    for line in Path(manifest).read_text().splitlines():
        h, f = line.split(maxsplit=1)
        want[f.strip().removeprefix("./")] = h
    d = Path(data_dir)
    have = {p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file() and not p.name.startswith(".")}
    v = [f"{f}: in manifest, missing on disk" for f in sorted(set(want) - have)]
    v += [f"{f}: on disk, not in manifest" for f in sorted(have - set(want))]
    v += [f"{f}: hash differs from manifest" for f in sorted(set(want) & have) if sha256(d / f) != want[f]]
    return v


# 2. check record ------------------------------------------------------------------------------------------
def run_checks(root, checks, record_path, write=False, accepted=None, env=None, code=()):
    """Run `python -m <module>` for every check, then judge. Returns (exit code, report lines).
    accepted: {check: {skip key: reason}} gaps allowed to stay not checked; printed every run.
    code: dirs (e.g. src, checks) whose change makes the record stale, like data and config."""
    root, accepted = Path(root), accepted or {}
    status, keys = {}, {}
    for name, module in checks.items():
        r = subprocess.run([sys.executable, "-m", module], cwd=root, env=env, capture_output=True, text=True)
        sys.stdout.write(r.stdout)
        sys.stderr.write(r.stderr)
        status[name] = STATUS.get(r.returncode, "fail")
        keys[name] = [ln.split(" ", 1)[1] for ln in r.stdout.splitlines() if ln.startswith("DMW-SKIP ")]
    is_accepted = lambda n: bool(keys[n]) and all(k in (accepted.get(n) or {}) for k in keys[n])
    rec_path = root / record_path
    out, bad = [], False
    if write:
        gaps = [n for n, s in status.items() if s == "not_checked" and not is_accepted(n)]
        failed = [n for n, s in status.items() if s == "fail"]
        if failed or gaps:
            return 1, [f"record not written: failed {failed}, not checked {gaps}"]
        rec = {"fingerprint": fingerprint(root, code=code), "commit": git(root, "rev-parse", "HEAD"),
               "date": datetime.date.today().isoformat(), "results": status}
        rec_path.parent.mkdir(parents=True, exist_ok=True)
        rec_path.write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")
        return 0, [f"record written: {record_path} ({len(status)} checks)"]
    rec = json.loads(rec_path.read_text()) if rec_path.exists() else None
    drift = [] if rec is None else [k for k, x in fingerprint(root, code=code).items() if rec["fingerprint"].get(k) != x]
    for name, s in status.items():
        if s == "fail":
            bad = True
            out.append(f"{name}: FAIL")
        elif s == "not_checked":
            if rec and not drift and rec["results"].get(name) == "ok":
                out.append(f"{name}: not checked here, covered by {record_path} (commit {rec['commit'][:8]}, {rec['date']})")
            elif is_accepted(name):
                out += [f"{name}: NOT CHECKED, accepted gap {k}: {accepted[name][k]}" for k in keys[name]]
            else:
                bad = True
                why = "no record" if rec is None else (f"record stale: {', '.join(drift)} changed" if drift
                                                       else f"record has {rec['results'].get(name)}")
                out.append(f"{name}: NOT CHECKED and not covered ({why}); run `make check-record` locally with data")
    n = sum(s == "not_checked" for s in status.values())
    out.append(f"{n} of {len(status)} checks not checked here" + (" (see above)" if n else ""))
    return (1 if bad else 0), out


# 4. protected list ----------------------------------------------------------------------------------------
def protected_changes(root, base, list_path):
    """Changed files (base...HEAD) matching the protected list as it is on `base`. Lines: glob or dir/ prefix.
    No list on base yet (the PR that adds it): every changed file counts as protected."""
    changed = git(root, "diff", "--name-only", f"{base}...HEAD").splitlines()
    try:
        listed = git(root, "show", f"{base}:{list_path}")
    except subprocess.CalledProcessError:
        print(f"{base} has no {list_path}: every changed file counts as protected")
        return changed
    pats = [ln.strip() for ln in listed.splitlines() if ln.strip() and not ln.startswith("#")]
    hit = lambda f, p: f.startswith(p) if p.endswith("/") else fnmatch.fnmatch(f, p)
    return [f for f in changed if any(hit(f, p) for p in pats)]


# 5. number provenance -------------------------------------------------------------------------------------
NUM = re.compile(r"(?<![A-Za-z0-9_.])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(%?)")
YEAR_AFTER = re.compile(r"\s*[年Q\-–—/~]")
YEAR_BEFORE = re.compile(r"[\-–—/~至到]\s*$")
HTML = re.compile(r"<(script|style)\b.*?</\1>|<[^>]+>", re.S | re.I)
STRIP = [re.compile(p) for p in (r"\{\{.*?\}\}", r"`[^`]*`", r"\]\([^)]*\)", r"https?://\S+")]


def source_values(root, result_files, config_dir="config"):
    """Every number in the result files (minus their provenance block: hashes are not sources) and config."""
    vals = set()

    def walk(x):
        if isinstance(x, bool):
            return
        if isinstance(x, (int, float)):
            vals.add(abs(float(x)))
        elif isinstance(x, str):
            vals.update(float(m) for m in re.findall(r"\d+(?:\.\d+)?", x))
        elif isinstance(x, dict):
            [walk(v) for k, v in x.items() if k != "provenance"]
        elif isinstance(x, list):
            [walk(i) for i in x]

    for name in result_files:
        p = Path(root) / name
        if p.exists():
            walk(json.loads(p.read_text()))
    for p in sorted((Path(root) / config_dir).glob("*.yaml")):
        walk(yaml.safe_load(p.read_text()))
    return vals


def matches(value, decimals, percent, vals):
    cands = [(value, decimals)] + ([(value / 100, decimals + 2)] if percent else [])
    return any(abs(round(s, k) - c) < 1e-9 for c, k in cands for s in vals)


def scan_text(text, rel, vals):
    v, fence = [], False
    for no, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        line = re.sub(r"^\s*#+\s*[\d.]*\s*", "", line)      # heading numbers
        line = re.sub(r"^\s*\d+[.)、]\s+", "", line)           # list numbers
        for p in STRIP:
            line = p.sub(" ", line)
        for m in NUM.finditer(line):
            whole, frac, pct = m.group(1).replace(",", ""), m.group(2) or "", m.group(3)
            if not frac and len(whole) == 4 and 1900 <= int(whole) <= 2099 and (
                    YEAR_AFTER.match(line, m.end()) or YEAR_BEFORE.search(line[:m.start()])):
                continue
            if not matches(float(whole + frac), max(len(frac) - 1, 0), bool(pct), vals):
                v.append(f"{rel}:{no}: {m.group(0)} has no source (result files / config)")
    return v


def numbers_check(root, scan_globs, result_files, config_dir="config"):
    root = Path(root)
    vals = source_values(root, result_files, config_dir)
    v = []
    for p in sorted({p for g in scan_globs for p in root.glob(g) if p.is_file()}):
        text = p.read_text()
        if p.suffix == ".html":  # drop tags/scripts, keep line numbers
            text = HTML.sub(lambda m: "\n" * m.group(0).count("\n"), text)
        v += scan_text(text, p.relative_to(root), vals)
    return v


# CLI ------------------------------------------------------------------------------------------------------
def cli(argv=None, root="."):
    ap = argparse.ArgumentParser(prog="dmw")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--config", default="checks/checks.yaml")
    r.add_argument("--write-record", action="store_true")
    m = sub.add_parser("verify-manifest")
    m.add_argument("manifest")
    m.add_argument("data_dir")
    p = sub.add_parser("protected")
    p.add_argument("--base", required=True)
    p.add_argument("--list", default="checks/protected.txt")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        cfg = yaml.safe_load((Path(root) / a.config).read_text())
        code, lines = run_checks(root, cfg["checks"], cfg["record"], a.write_record, cfg.get("accepted_gaps"),
                                 code=cfg.get("code", ()))
        print("\n".join(lines))
        return code
    if a.cmd == "verify-manifest":
        v = verify_manifest(a.manifest, a.data_dir)
        print("\n".join(v) or "data matches manifest")
        return 1 if v else 0
    hits = protected_changes(root, a.base, a.list)
    if hits:
        print(f"{len(hits)} protected file(s) changed; needs the owner's confirmation before merge:")
        print("\n".join(f"  {f}" for f in hits))
    else:
        print("no protected file changed")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(cli())
