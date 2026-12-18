"""Release hygiene: version mirrors agree; tracked public files carry no machine paths or personal names; every file
the agent docs name ships in the release archive; the agent contract has one home."""
import importlib.util
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT

from mrforge import __version__


class Docs(unittest.TestCase):
    def test_version_mirrors(self):
        top = re.search(r"^## (\d+\.\d+\.\d+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M).group(1)
        self.assertEqual(top, __version__)
        skill = (ROOT / "skills" / "marvelrivals-forge" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn(f"version: {__version__}", skill)
        # the body heading names the version too: every "mrforge X.Y.Z" in the shipped skill follows the release
        self.assertEqual(set(re.findall(r"mrforge (\d+\.\d+\.\d+)", skill)) - {__version__}, set())
        self.assertIn(f"(mrforge {__version__})", skill)
        state =(ROOT / "STATE.md").read_text(encoding="utf-8")
        self.assertIn(__version__, state)

    def test_no_machine_paths_in_tracked_files(self):
        try:
            files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("not a git checkout")
        drive = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/](?!/)")
        # Generic home-path shapes; extra private tokens (names, handles other than the public one) come from the
        # environment so this public file never carries them itself.
        extra = [re.escape(t.strip()) for t in os.environ.get("MRFORGE_PRIVATE_TOKENS", "").split(",") if t.strip()]
        personal = re.compile("|".join([r"\\Users\\[A-Za-z]", r"/Users/[A-Za-z]", "SteamLibrary", "Vortex Mods"]
                                       + extra), re.I)
        bad = []
        for f in files:
            p = ROOT / f
            if p.suffix.lower() in (".png", ".zip", ".usmap") or not p.is_file() or f.startswith("tests/"):
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            for n, line in enumerate(text.splitlines(), 1):
                if drive.search(line) or personal.search(line):
                    bad.append(f"{f}:{n}: {line.strip()[:100]}")
        self.assertEqual(bad, [])

    def test_workflow_plain_scalars(self):
        """An unquoted `key: value` whose value holds ': ' is invalid YAML: GitHub then rejects the whole workflow."""
        bad = []
        for wf in (ROOT / ".github" / "workflows").glob("*.yml"):
            for n, line in enumerate(wf.read_text(encoding="utf-8").splitlines(), 1):
                m = re.match(r"\s*(?:- )?(name|run|shell|group): (?![|>'\"])(.*)$", line)
                if m and (": " in m.group(2) or m.group(2).rstrip().endswith(":")):
                    bad.append(f"{wf.name}:{n}: {line.strip()}")
        self.assertEqual(bad, [])

    def test_workflow_probes_follow_the_lock(self):
        """CI reads the expected probe versions from tools.lock.json, so a pin update cannot leave a stale copy."""
        import json
        lock = json.loads((ROOT / "src" / "mrforge" / "tools.lock.json").read_text(encoding="utf-8"))
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("tools.lock.json", ci)
        for t in lock["tools"]:
            for pinned in filter(None, (t.get("tag"), t.get("probe_expect"))):
                if any(c.isdigit() for c in pinned):
                    self.assertNotIn(pinned, ci, f"{t['name']}: ci.yml hard-codes {pinned!r}")

    def _builder(self):
        spec = importlib.util.spec_from_file_location("build_release", ROOT / "tools" / "build_release.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_documented_files_ship_in_the_release_archive(self):
        """Every repo file AGENTS.md, CLAUDE.md, README.md or the skill names is in the release archive's file list."""
        try:
            shipped = set(self._builder().tracked())
        except (OSError, subprocess.CalledProcessError, SystemExit):
            self.skipTest("not a git checkout")
        docs = ["AGENTS.md", "CLAUDE.md", "README.md", "skills/marvelrivals-forge/SKILL.md"]
        span = re.compile(r"`([^`\n]+)`")
        token = re.compile(r"(?<![\w/.<>-])([A-Za-z0-9_.\-/]+\.(?:py|md|ps1|cmd|bat|json|toml|yml))(?![\w/])")
        named = set()
        for doc in docs:
            for s in span.findall((ROOT / doc).read_text(encoding="utf-8")):
                for t in token.findall(s):
                    t = t.removeprefix("./")
                    top = "/" not in t and (t.endswith((".py", ".ps1", ".cmd", ".bat")) or t[:1].isupper())
                    if t.startswith(("tools/", "src/", "tests/", "docs/", "skills/", ".github/")) or top:
                        named.add(t)
        named.discard("LOCAL.md")  # private by design, git-ignored
        self.assertTrue({"forge_mcp.py", "Install.ps1", "tools/verify.py", "tools/build_release.py"} <= named, named)
        self.assertEqual(sorted(n for n in named if n not in shipped), [])

    def test_release_keeps_current_and_one_rollback_zip(self):
        b = self._builder()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            for v in ("1.8.0", "1.8.1", "1.8.2", "1.9.0", "2.0.0"):
                (out / f"MarvelRivals-Forge-{v}.zip").write_bytes(b"z")
            (out / "marvelrivals-forge-1.7.0.zip").write_bytes(b"z")  # not the builder's name: left alone
            self.assertEqual(b.prune(out, "1.9.0"), ["MarvelRivals-Forge-1.8.0.zip", "MarvelRivals-Forge-1.8.1.zip"])
            self.assertEqual(sorted(p.name for p in out.iterdir()),
                             ["MarvelRivals-Forge-1.8.2.zip", "MarvelRivals-Forge-1.9.0.zip",
                              "MarvelRivals-Forge-2.0.0.zip", "marvelrivals-forge-1.7.0.zip"])

    def test_agent_contract_has_one_home(self):
        """AGENTS.md holds the contract; CLAUDE.md only imports it; the skill points at the CLI instead of copying it."""
        self.assertEqual((ROOT / "CLAUDE.md").read_text(encoding="utf-8").strip(), "@AGENTS.md")
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertLess(len(agents.encode("utf-8")), 8192)
        skill = (ROOT / "skills" / "marvelrivals-forge" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("Agent contract (all forges)", skill)
        self.assertIn("mrforge capabilities", skill)
        self.assertNotIn("``mrforge", agents + skill)  # the stamped block's broken double-backtick markup
        for claim in ("--full", "error", "next", "capabilities"):
            self.assertIn(claim, agents)

    def test_every_error_has_a_fix(self):
        """An error without a fix leaves the caller guessing: every raise site passes one."""
        import ast
        bad = []
        for f in sorted((ROOT / "src" / "mrforge").glob("*.py")):
            for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                name = getattr(getattr(n, "func", None), "id", "") if isinstance(n, ast.Call) else ""
                if name not in ("ForgeError", "UsageError", "EnvError"):
                    continue
                need = 1 if name == "UsageError" else 2  # positional args before fix
                if not (len(n.args) > need or any(k.arg in ("fix", None) for k in n.keywords)
                        or any(isinstance(a, ast.Starred) for a in n.args)):
                    bad.append(f"{f.name}:{n.lineno}")
        self.assertEqual(bad, [])

