"""The forge's own gate: every check a maintainer and CI run, one JSON report, a `failures` list at the end.

    python tools/verify.py            # everything offline: tests, CLI contract, wheel contents, reproducible release
    python tools/verify.py --quick    # tests + CLI contract only (what to run while iterating)
    python tools/verify.py --live     # also the real toolchain against the installed game (doctor + selftests)

Output: {ok, mode, checks[{check, status, seconds, detail}], skipped[], failures[{check, file, cause}]}.
Exit 0 when `failures` is empty, else 1. Progress goes nowhere: stdout is the report, stderr stays empty.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "utf-8"}
for _k in ("MRFORGE_HOME", "MRFORGE_GAME", "MRFORGE_ROOT"):
    ENV.pop(_k, None)


def sh(argv, cwd=ROOT, env=ENV, timeout=1800):
    p = subprocess.run([str(a) for a in argv], cwd=cwd, env=env, capture_output=True, timeout=timeout,
                       stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def cli(*args, env=ENV):
    return sh([sys.executable, "-m", "mrforge", *args], env=env)


class Report:
    def __init__(self):
        self.checks, self.failures, self.skipped = [], [], []

    def run(self, name, fn):
        t = time.time()
        before = len(self.failures)
        try:
            detail = fn(lambda file, cause: self.failures.append({"check": name, "file": file, "cause": cause[:300]}))
        except Exception as e:  # a check that cannot run is a failure, never a pass
            self.failures.append({"check": name, "file": "tools/verify.py", "cause": f"{type(e).__name__}: {e}"[:300]})
            detail = None
        self.checks.append({"check": name, "status": "fail" if len(self.failures) > before else "pass",
                            "seconds": round(time.time() - t, 1), "detail": detail})


def check_tests(fail):
    """Each test module in its own process, side by side (they share nothing: temp homes, shims, env)."""
    mods = sorted(p.stem for p in (ROOT / "tests").glob("test_*.py"))
    env = {**ENV, "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), str(ROOT / "tests")])}

    def one(mod):
        rc, _, err = sh([sys.executable, "-m", "unittest", mod], cwd=ROOT / "tests", env=env)
        ran = re.search(r"Ran (\d+) tests?", err)
        return mod, rc, int(ran.group(1)) if ran else 0, err

    total = 0
    with ThreadPoolExecutor(max_workers=min(8, len(mods))) as ex:
        for mod, rc, n, err in ex.map(one, mods):
            total += n
            bad = re.findall(r"^(?:FAIL|ERROR): (\S+) \((\S+?)\)", err, re.M)
            # Each failure block ends with the exception line ("AssertionError: ..."): keep it, so the gate says why.
            whys = []
            for blk in re.split(r"^={50,}$", err.replace(chr(13), ""), flags=re.M)[1:]:
                parts = re.split(r"^-{50,}$", blk, flags=re.M)  # header, traceback, [summary of the last block]
                lines = [ln for ln in (parts[1] if len(parts) > 1 else "").splitlines() if ln.strip()]
                whys.append(lines[-1].strip() if lines else "")
            for i, (test, where) in enumerate(bad):
                name = f"{where}.{test}" if not where.endswith(test) else where
                why = whys[i] if i < len(whys) else ""
                fail(f"tests/{mod}.py", f"{name}: {why}" if why else name)
            if rc != 0 and not bad:
                fail(f"tests/{mod}.py", (err.strip().splitlines() or ["no output"])[-1])
            if rc == 0 and n == 0:
                fail(f"tests/{mod}.py", "ran no tests")
    return f"{total} tests in {len(mods)} modules"


def check_cli_contract(fail):
    """Every command answers with one JSON object on stdout, nothing on stderr, and the documented exit code."""
    home = tempfile.mkdtemp(prefix="mrf-verify-")
    env = {**ENV, "MRFORGE_HOME": home}
    cases = [(("version",), 0), (("capabilities", "--offline"), 0), (("guide",), 0), (("knowledge",), 0),
             (("facts",), 0), (("facts", "--grep", "usmap"), 0), (("plan", "make the suit red", "--offline"), 0),
             (("phys", "presets"), 0), (("capabilities", "--brief"), 2),
             (("hero", "list"), 0), (("skin", "find", "storm"), 0),
             (("no-such-command",), 2), (("skin", "list"), 2), (("knowledge", "no-such-doc"), 1)]
    slowest = 0.0
    for args, want in cases:
        t = time.time()
        rc, out, err = cli(*args, env=env)
        slowest = max(slowest, time.time() - t)
        label = "mrforge " + " ".join(args)
        try:
            d = json.loads(out)
        except ValueError:
            fail("src/mrforge/cli.py", f"{label}: stdout is not one JSON object")
            continue
        if rc != want:
            fail("src/mrforge/cli.py", f"{label}: exit {rc}, expected {want}")
        if err.strip():
            fail("src/mrforge/cli.py", f"{label}: wrote to stderr: {err.strip()[:120]}")
        keys = {"ok", "command", "version", "data", "errors", "warnings", "gaps"} | (
            {"error", "fix", "next"} if want == 2 else set())  # a usage error also says what to run next
        if d.get("ok") != (want == 0) or set(d) != keys:
            fail("src/mrforge/cli.py", f"{label}: envelope/ok mismatch")
        if want == 2 and not str(d.get("next", "")).startswith("mrforge "):
            fail("src/mrforge/cli.py", f"{label}: usage error without a `next` command")
        if len(out.encode("utf-8")) > 8000 and args[0] in ("capabilities", "guide", "facts", "doctor", "hero"):
            fail("src/mrforge/cli.py", f"{label}: default listing is {len(out.encode('utf-8'))} bytes (ceiling 8000)")
        if want and not all(e.get("code") and e.get("message") and e.get("fix") for e in d.get("errors", [{}])):
            fail("src/mrforge/cli.py", f"{label}: an error has no code, message or fix")
    rc, out, _ = cli("capabilities", "--offline", env=env)
    n = len(json.loads(out)["data"]["commands"]) if rc == 0 else 0
    return f"{len(cases)} calls, {n} commands listed, slowest {slowest:.2f} s"


def check_wheel(fail):
    """A plain install (pip / uv tool install) must carry the tool pins, the knowledge data and the Unreal plugin."""
    with tempfile.TemporaryDirectory(prefix="mrf-wheel-") as tmp:
        src = Path(tmp) / "src"
        tracked_all = [f for f in sh(["git", "ls-files", "-z"])[1].split("\0") if f]
        if not tracked_all:
            fail("pyproject.toml", "git ls-files returned nothing (not a git checkout?)")
            return None
        for f in tracked_all:  # tracked files as they are in the working tree: what the next commit would ship
            if (ROOT / f).is_file():
                (src / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / f, src / f)
        rc, out, err = sh([sys.executable, "-m", "pip", "wheel", str(src), "--no-deps", "-q", "-w", tmp,
                           "--disable-pip-version-check"])
        wheels = list(Path(tmp).glob("*.whl"))
        if rc != 0 or not wheels:
            fail("pyproject.toml", f"pip wheel failed: {(out + err).strip()[-200:]}")
            return None
        names = set(zipfile.ZipFile(wheels[0]).namelist())
        tracked = sh(["git", "ls-files", "src/mrforge"])[1].split("\n")
        missing = sorted(f[len("src/"):] for f in tracked if f and f[len("src/"):] not in names)
        for m in missing:
            fail("pyproject.toml", f"tracked package file not in the wheel: {m}")
        return f"{wheels[0].name}: {len(names)} files, every tracked package file present"


def check_release(fail):
    """Release archive: built twice from tracked files, identical bytes, file list equal to git ls-files."""
    sums = []
    for _ in range(2):
        rc, out, err = sh([sys.executable, "tools/build_release.py"])
        if rc != 0:
            fail("tools/build_release.py", (out + err).strip()[-200:])
            return None
        sums.append((ROOT / "artifacts" / "SHA256SUMS").read_text(encoding="utf-8"))
    if sums[0] != sums[1]:
        fail("tools/build_release.py", "two builds differ: the archive is not reproducible")
    man = json.loads((ROOT / "artifacts" / "manifest.json").read_text(encoding="utf-8"))
    tracked = sorted(f for f in sh(["git", "ls-files", "-z"])[1].split("\0") if f)
    if sorted(f["path"] for f in man["files"]) != tracked:
        fail("tools/build_release.py", "archive file list differs from git ls-files")
    return sums[0].strip()


def check_live(fail):
    """The real tools against the installed game. Never deploys; nothing is written into the game folder."""
    rc, out, _ = sh([sys.executable, "-m", "mrforge", "doctor"], env=os.environ | {"PYTHONPATH": str(ROOT / "src")})
    d = json.loads(out)
    for e in d["errors"]:
        fail("mrforge doctor", f"{e['code']}: {e['message']} -> {e.get('fix', '')}")
    done = [f"doctor build {(d['data'].get('game') or {}).get('changelist')}"]
    if d["ok"]:
        for route in ("texture", "physics", "sound"):
            rc, out, _ = sh([sys.executable, "-m", "mrforge", "selftest", route],
                            env=os.environ | {"PYTHONPATH": str(ROOT / "src")})
            s = json.loads(out)
            for e in s["errors"]:
                fail(f"mrforge selftest {route}", f"{e.get('code')}: {e.get('message')}")
            done.append(f"selftest {route} {(s['data'] or {}).get('seconds')} s")
    return "; ".join(done)


def main(argv: list[str]) -> int:
    quick, live = "--quick" in argv, "--live" in argv
    bad = [a for a in argv if a not in ("--quick", "--live")]
    if bad:
        print(json.dumps({"ok": False, "failures": [{"check": "usage", "file": "tools/verify.py",
                                                     "cause": f"unknown option {bad[0]}; use --quick and/or --live"}]}))
        return 2
    r = Report()
    r.run("tests", check_tests)
    r.run("cli-contract", check_cli_contract)
    if quick:
        r.skipped += ["wheel (--quick)", "release (--quick)"]
    else:
        r.run("wheel", check_wheel)
        r.run("release", check_release)
    if live:
        r.run("live", check_live)
    else:
        r.skipped.append("live: real toolchain against the installed game (--live); mesh/UE cook: mrforge selftest mesh --lobby")
    r.skipped.append("load and gameplay tiers: proven only by a look in game (mrforge check-load --confirm)")
    ok = not r.failures
    print(json.dumps({"ok": ok, "mode": "quick" if quick else "full", "checks": r.checks, "skipped": r.skipped,
                      "failures": r.failures}, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
