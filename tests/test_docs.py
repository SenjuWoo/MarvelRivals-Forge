"""Release hygiene: version mirrors agree; tracked public files carry no machine paths or personal names."""
import re
import subprocess
import unittest

from helpers import ROOT

from mrforge import __version__


class Docs(unittest.TestCase):
    def test_version_mirrors(self):
        top = re.search(r"^## (\d+\.\d+\.\d+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M).group(1)
        self.assertEqual(top, __version__)
        skill = (ROOT / "skills" / "marvelrivals-forge" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn(f"version: {__version__}", skill)
        state = (ROOT / "STATE.md").read_text(encoding="utf-8")
        self.assertIn(__version__, state)

    def test_no_machine_paths_in_tracked_files(self):
        try:
            files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("not a git checkout")
        drive = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/](?!/)")
        personal = re.compile(r"private-name|\\Users\\[A-Za-z]|/Users/[A-Za-z]|SteamLibrary|Vortex Mods", re.I)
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

