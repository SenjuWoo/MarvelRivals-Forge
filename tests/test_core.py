"""CLI contract, home, game discovery, tools lock resolution, sync."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path

from helpers import CL, ROOT, ForgeCase, make_game

from mrforge import __version__
from mrforge.util import ForgeError


class CliContract(ForgeCase):
    with_game = False

    def test_version_json(self):
        code, d = self.cli("version")
        self.assertEqual(code, 0)
        self.assertEqual(set(d), {"ok", "command", "version", "data", "errors", "warnings", "gaps"})
        self.assertEqual(d["data"]["version"], __version__)

    def test_interrupt_is_reported_with_a_fix(self):
        from unittest import mock
        with mock.patch("mrforge.cli.cmd_version", side_effect=KeyboardInterrupt):
            code, d = self.cli("version")
        self.assertEqual(code, 130)
        self.assertEqual(d["errors"][0]["code"], "INTERRUPTED")
        self.assertTrue(d["errors"][0]["fix"])

    def test_usage_error_exit_2(self):
        code, d = self.cli("tex", "hue")
        self.assertEqual(code, 2)
        self.assertEqual(d["errors"][0]["code"], "USAGE")

    def test_environment_error_exit_3(self):
        os.environ["MRFORGE_GAME"] = str(self.tmp / "nope")
        code, d = self.cli("game")
        self.assertEqual(code, 3)
        self.assertEqual(d["errors"][0]["code"], "GAME_NOT_FOUND")

    def test_global_options_anywhere(self):
        code, d = self.cli("--pretty", "version")
        self.assertEqual(code, 0)
        code, d = self.cli("game", "--game", str(self.tmp / "nope"))
        self.assertEqual(d["errors"][0]["code"], "GAME_NOT_FOUND")

    def test_capabilities_generated_from_parser(self):
        from mrforge.cli import _walk, parser
        code, d = self.cli("capabilities", "--offline")
        names = {c["command"] for c in d["data"]["commands"]}
        leaves = {c["command"] for c in _walk(parser(), "")}
        self.assertEqual(names, leaves)
        for must in ("build", "validate", "tex hue", "mat set", "deploy", "plan", "skin"):
            self.assertIn(must, names)
        src = (ROOT / "src" / "mrforge" / "cli.py").read_text(encoding="utf-8")
        self.assertNotIn('"tex hue", "tex tint"', src)  # no hand-kept command list

    def test_default_listings_stay_under_the_ceiling(self):
        from mrforge.cli import LISTING_CEILING
        for argv in (("capabilities", "--offline"), ("guide",), ("facts",), ("knowledge",), ("hero", "list"),
                     ("phys", "presets"), ("plan", "make the suit red", "--offline")):
            code, d = self.cli(*argv)
            self.assertEqual(code, 0, (argv, d))
            size = len(json.dumps(d, ensure_ascii=False).encode("utf-8"))
            self.assertLess(size, LISTING_CEILING, argv)
        code, d = self.cli("capabilities", "--offline")
        self.assertNotIn("args", d["data"]["commands"][0])
        self.assertIn("--full", d["data"]["next"])
        code, full = self.cli("capabilities", "--offline", "--full")
        self.assertEqual(code, 0)
        self.assertEqual({c["command"] for c in full["data"]["commands"]}, {c["command"] for c in d["data"]["commands"]})
        self.assertTrue(any(c["args"] for c in full["data"]["commands"]))
        code, d = self.cli("facts")
        self.assertEqual(set(d["data"]["facts"][0]), {"id", "tier"})
        code, d = self.cli("facts", "--grep", "usmap")
        self.assertIn("statement", d["data"]["facts"][0])
        code, d = self.cli("facts", "--full")
        self.assertIn("statement", d["data"]["facts"][0])

    def test_usage_error_envelope_names_the_next_command(self):
        for argv, nxt in ((("capabilities", "--brief"), "mrforge capabilities --help"),
                          (("doctr",), "mrforge doctor --help"),
                          (("no-such-command-xyz",), "mrforge capabilities"),
                          (("skin", "list"), "mrforge skin list --help"),
                          (("phys", "add-chain", "--host"), "mrforge phys add-chain --help")):
            code, d = self.cli(*argv)
            self.assertEqual(code, 2, (argv, d))
            self.assertEqual(d["next"], nxt, argv)
            self.assertTrue(d["error"] and d["fix"], argv)
            self.assertEqual(d["error"], d["errors"][0]["message"])
        code, d = self.cli("version")
        self.assertNotIn("next", d)
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        p = subprocess.run([sys.executable, "-m", "mrforge", "capabilities", "--brief", "--json"], capture_output=True,
                           env=env, stdin=subprocess.DEVNULL)
        self.assertEqual((p.returncode, p.stderr), (2, b""))
        self.assertEqual(json.loads(p.stdout)["next"], "mrforge capabilities --help")

    def test_usage_error_reads_argparse_suggestion_wording(self):
        # Python 3.15 argparse suggests by default: "invalid choice: 'x', maybe you meant 'y'? (choose from ...)".
        from mrforge.cli import Parser
        from mrforge.util import UsageError
        for msg in ("argument cmd: invalid choice: 'doctr' (choose from 'doctor', 'plan')",
                    "argument cmd: invalid choice: 'doctr', maybe you meant 'doctor'? (choose from 'doctor', 'plan')",
                    "argument cmd: invalid choice: 'doctr' (choose from doctor, plan)"):
            with self.assertRaises(UsageError) as cm:
                Parser(prog="mrforge").error(msg)
            self.assertEqual(cm.exception.next, "mrforge doctor --help", msg)
            self.assertIn("unknown command 'doctr'", str(cm.exception), msg)

    def test_runs_from_awkward_path(self):
        odd = self.tmp / "dir with space ! (x)"
        odd.mkdir()
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        p = subprocess.run([sys.executable, "-m", "mrforge", "version"], cwd=odd, capture_output=True, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["data"]["version"], __version__)

    def test_cmd_launcher_from_awkward_path(self):
        if os.name != "nt":
            self.skipTest("Windows launcher")
        odd = self.tmp / "forge copy ! (x)"
        shutil.copytree(ROOT / "src", odd / "src", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(ROOT / "mrforge.cmd", odd / "mrforge.cmd")
        p = subprocess.run([str(odd / "mrforge.cmd"), "version"], cwd=odd, capture_output=True,
                           env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(json.loads(p.stdout)["data"]["version"], __version__)
        p = subprocess.run([str(odd / "mrforge.cmd"), "knowledge", "no-such-topic"], cwd=odd, capture_output=True,
                           env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)

    def _installer(self, script, *args, localappdata):
        env = {k: v for k, v in os.environ.items() if k.upper() not in ("PYTHONPATH", "PSMODULEPATH")}  # 5.1 child of pwsh 7
        env["LOCALAPPDATA"] = str(localappdata)
        return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / script),
                               *args], capture_output=True, text=True, env=env, timeout=120)

    def test_installers_refuse_redirected_appdata(self):
        """An MSIX app (the Claude desktop app) redirects %LOCALAPPDATA% writes of the shells it starts into
        Packages/<app>/LocalCache/Local; the launcher then exists only inside that app (2026-12-01)."""
        if os.name != "nt" or not shutil.which("powershell"):
            self.skipTest("Windows PowerShell installer")
        boxed = self.tmp / "Packages" / "Claude_test" / "LocalCache" / "Local"
        boxed.mkdir(parents=True)
        for script, args in (("Install.ps1", ("-DryRun",)), ("Uninstall.ps1", ())):
            p = self._installer(script, *args, localappdata=boxed)
            self.assertEqual(p.returncode, 3, (script, p.stdout, p.stderr))
            self.assertIn("run this installer from a terminal the Claude desktop app did not start", p.stdout + p.stderr)
            self.assertFalse((boxed / "MarvelRivalsForge").exists(), script)
        plain = self.tmp / "plain-appdata"
        plain.mkdir()
        p = self._installer("Install.ps1", "-DryRun", localappdata=plain)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_cmd_launcher_keeps_exit_code_with_venv(self):
        # The .venv branch once ran inside a parenthesised block, where %ERRORLEVEL% is expanded before the
        # program runs, so every failure exited 0.
        if os.name != "nt":
            self.skipTest("Windows launcher")
        odd = self.tmp / "forge venv ! (x)"
        odd.mkdir()
        shutil.copyfile(ROOT / "mrforge.cmd", odd / "mrforge.cmd")
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(odd / ".venv")], check=True,
                       capture_output=True)
        (odd / ".venv" / "Lib" / "site-packages" / "mrforge-src.pth").write_text(str(ROOT / "src") + "\n",
                                                                               encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        p = subprocess.run([str(odd / "mrforge.cmd"), "version"], cwd=odd, capture_output=True, env=env)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        p = subprocess.run([str(odd / "mrforge.cmd"), "knowledge", "no-such-topic"], cwd=odd, capture_output=True,
                           env=env)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        p = subprocess.run([str(odd / "mrforge.cmd"), "no-such-command"], cwd=odd, capture_output=True, env=env)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)


class Home(ForgeCase):
    with_game = False

    def test_home_layout_and_config(self):
        from mrforge.home import config, home, save_config
        h = home()
        for s in ("tools", "cache/usmap", "cache/index", "logs", "receipts"):
            self.assertTrue((h / s).is_dir(), s)
        self.assertEqual(config()["deploy_prefix"], "000")
        save_config({"deploy_prefix": "ZZY"})
        self.assertEqual(config()["deploy_prefix"], "ZZY")

    def test_log_written(self):
        self.cli("version")
        from mrforge.home import home
        self.assertIn('"cli"', (home() / "logs" / "mrforge.log").read_text(encoding="utf-8"))


class Game(ForgeCase):
    with_game = False

    def _steam(self):
        steam = self.tmp / "steam"
        lib = self.tmp / "lib two"
        (steam / "steamapps").mkdir(parents=True)
        (lib / "steamapps" / "common").mkdir(parents=True)
        (steam / "steamapps" / "libraryfolders.vdf").write_text(
            '"libraryfolders"\n{\n "0"\n {\n  "path"  "%s"\n }\n "1"\n {\n  "path"  "%s"\n }\n}\n'
            % (str(steam).replace("\\", "\\\\"), str(lib).replace("\\", "\\\\")), encoding="utf-8")
        (lib / "steamapps" / "appmanifest_2767030.acf").write_text('"AppState"\n{\n "installdir" "MarvelRivals"\n}\n',
                                                                   encoding="utf-8")
        make_game(lib / "steamapps" / "common" / "MarvelRivals")
        return steam, lib

    def test_steam_discovery(self):
        from mrforge.game import find_in_steam
        steam, lib = self._steam()
        self.assertEqual(find_in_steam([steam]), lib / "steamapps" / "common" / "MarvelRivals")

    def test_order_and_layout(self):
        from mrforge import game as G
        g = make_game(self.tmp / "g")
        os.environ["MRFORGE_GAME"] = str(g)
        root, src = G.find_game()
        self.assertEqual(src, "MRFORGE_GAME")
        root, src = G.find_game(str(g))
        self.assertEqual(src, "--game")
        self.assertEqual(G.version(g), {"version": f"1.1.{CL}", "changelist": CL})
        ld = G.loader(g)
        self.assertTrue(ld["present"])
        (g / "x_loadOrder.json").write_text("{}", encoding="utf-8")
        self.assertTrue(G.mod_manager(g)["vortex"])

    def test_missing_loader_reported(self):
        from mrforge import game as G
        g = make_game(self.tmp / "g", loader=False)
        self.assertFalse(G.loader(g)["present"])


def _zip(path: Path, files: dict, top: str | None = None):
    with zipfile.ZipFile(path, "w") as zf:
        for n, data in files.items():
            zf.writestr(f"{top}/{n}" if top else n, data)


class Tools(ForgeCase):
    with_game = False

    def _lock(self, asset: Path, exe_bytes: bytes, url: str | None = None):
        return {"tools": [{"name": "demo", "repo": "x/y", "tag": "v1", "asset": asset.name,
                           "asset_sha256": hashlib.sha256(asset.read_bytes()).hexdigest(), "exe": "demo.exe",
                           "exe_sha256": hashlib.sha256(exe_bytes).hexdigest(), "probe": None, "probe_expect": None,
                           "url": url or asset.as_uri()}]}

    def setUp(self):
        super().setUp()
        os.environ.pop("MRFORGE_SHIM_DEMO", None)

    def test_download_good_hash_and_flatten(self):
        from mrforge.tools import exe_path, setup
        a = self.tmp / "demo.zip"
        _zip(a, {"demo.exe": b"EXE", "readme.txt": b"r"}, top="demo-win64")
        lk = self._lock(a, b"EXE")
        r = setup(lk=lk)
        self.assertEqual(r["errors"], [])
        self.assertEqual(r["tools"][0]["source"], "download")
        self.assertEqual(exe_path(lk["tools"][0]).read_bytes(), b"EXE")
        r2 = setup(lk=lk)
        self.assertEqual(r2["tools"][0]["source"], "installed")

    def test_bad_asset_hash(self):
        from mrforge.tools import setup
        a = self.tmp / "demo.zip"
        _zip(a, {"demo.exe": b"EXE"})
        lk = self._lock(a, b"EXE")
        lk["tools"][0]["asset_sha256"] = "0" * 64
        r = setup(lk=lk)
        self.assertEqual(r["errors"][0]["code"], "TOOL_ASSET_HASH_MISMATCH")

    def test_bad_exe_hash(self):
        from mrforge.tools import setup
        a = self.tmp / "demo.zip"
        _zip(a, {"demo.exe": b"EXE"})
        lk = self._lock(a, b"OTHER")
        self.assertEqual(setup(lk=lk)["errors"][0]["code"], "TOOL_EXE_HASH_MISMATCH")

    def test_offline_missing(self):
        from mrforge.tools import setup
        a = self.tmp / "demo.zip"
        _zip(a, {"demo.exe": b"EXE"})
        r = setup(lk=self._lock(a, b"EXE"), offline=True)
        self.assertEqual(r["errors"][0]["code"], "TOOL_UNAVAILABLE_OFFLINE")

    def test_adopt_from_folder(self):
        from mrforge.tools import setup
        a = self.tmp / "demo.zip"
        _zip(a, {"demo.exe": b"EXE"})
        coll = self.tmp / "collection" / "demo-copy"
        coll.mkdir(parents=True)
        (coll / "demo.exe").write_bytes(b"EXE")
        (coll / "extra.dll").write_bytes(b"D")
        lk = self._lock(a, b"EXE", url="file:///nonexistent")
        r = setup(lk=lk, from_dirs=[str(self.tmp / "collection")], offline=True)
        self.assertEqual(r["tools"][0]["source"], "from")

    def test_adopt_plugin_folder_only(self):
        """A lock exe under a plugin folder (Plugin/Binaries/...) adopts that folder, never its siblings (found
        2026-11-25: --from copied a whole 1.6 GB tool collection)."""
        from mrforge.tools import setup, tool_dir
        a = self.tmp / "demo.zip"
        _zip(a, {"Plug/Binaries/demo.dll": b"DLL"})
        coll = self.tmp / "collection"
        (coll / "Plug" / "Binaries").mkdir(parents=True)
        (coll / "Plug" / "Binaries" / "demo.dll").write_bytes(b"DLL")
        (coll / "Plug" / "Plug.uplugin").write_text("{}")
        (coll / "UnrelatedTool").mkdir()
        (coll / "UnrelatedTool" / "big.bin").write_bytes(b"X")
        lk = self._lock(a, b"DLL", url="file:///nonexistent")
        lk["tools"][0]["exe"] = "Plug/Binaries/demo.dll"
        r = setup(lk=lk, from_dirs=[str(coll)], offline=True)
        self.assertEqual(r["tools"][0]["source"], "from", r)
        d = tool_dir(lk["tools"][0])
        self.assertTrue((d / "Plug" / "Plug.uplugin").is_file())
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["Plug"])

    def test_force_from_own_tools_folder_keeps_the_copy(self):
        """--force --from <forge home>/tools must not delete the installed copy before copying it from itself
        (2026-12-01: the old tool collection was recycled, .mrforge/tools is the only copy)."""
        from mrforge.home import home
        from mrforge.tools import exe_path, setup
        a = self.tmp / "demo.zip"
        _zip(a, {"demo.exe": b"EXE"})
        lk = self._lock(a, b"EXE")
        setup(lk=lk)
        r = setup(lk=lk, from_dirs=[str(home() / "tools")], force=True, offline=True)
        self.assertEqual(r["errors"], [], r)
        self.assertEqual(r["tools"][0]["source"], "installed")
        self.assertEqual(exe_path(lk["tools"][0]).read_bytes(), b"EXE")

    def test_missing_from_folder_is_named(self):
        from mrforge.tools import setup
        a = self.tmp / "demo.zip"
        _zip(a, {"demo.exe": b"EXE"})
        r = setup(lk=self._lock(a, b"EXE"), from_dirs=[str(self.tmp / "recycled")])
        self.assertEqual(r["tools"][0]["source"], "download")
        self.assertTrue(any("recycled" in w for w in r["warnings"]), r)

    def test_unsafe_archive(self):
        from mrforge.tools import setup
        a = self.tmp / "demo.zip"
        _zip(a, {"../evil.exe": b"EXE", "demo.exe": b"EXE"})
        self.assertEqual(setup(lk=self._lock(a, b"EXE"))["errors"][0]["code"], "UNSAFE_ARCHIVE")

    def test_real_lock_is_complete(self):
        from mrforge.tools import lock
        for t in lock()["tools"]:
            for k in ("name", "repo", "tag", "asset", "asset_sha256", "exe", "exe_sha256", "license"):
                self.assertTrue(t.get(k), f"{t['name']} {k}")
            self.assertEqual(len(t["asset_sha256"]), 64)


class Sync(ForgeCase):
    with_game = False

    def _fetch(self, builds, key="0xSECRETKEY0123456789", size=2048):
        listing = json.dumps([{"name": f"5.3.2-{b}+++depot_marvel+S11.0_release-Marvel.usmap",
                               "download_url": f"https://x/{b}", "size": size} for b in builds]).encode()

        def fetch(url):
            if url.endswith("/usmap"):
                return listing
            if url.endswith("AES.json"):
                return json.dumps({"mainKey": key}).encode()
            return b"U" * 2048
        return fetch

    def test_exact_match(self):
        from mrforge.sync import sync, usmap_for
        r = sync(CL, fetch=self._fetch([CL - 5, CL, CL + 9]))
        self.assertTrue(r["exact"])
        self.assertEqual(r["build"], CL)
        self.assertIsNotNone(usmap_for(CL))

    def test_mismatch_names_nearest(self):
        from mrforge.sync import sync
        with self.assertRaises(ForgeError) as cm:
            sync(CL, fetch=self._fetch([CL - 5, CL - 50]))
        self.assertEqual(cm.exception.code, "USMAP_BUILD_MISMATCH")
        self.assertIn(str(CL - 5), cm.exception.message)
        r = sync(CL, fetch=self._fetch([CL - 5]), allow_nearest=True)
        self.assertFalse(r["exact"])

    def test_truncated_download_refused(self):
        from mrforge.sync import sync, usmap_for
        with self.assertRaises(ForgeError) as cm:
            sync(CL, fetch=self._fetch([CL], size=4096))
        self.assertEqual(cm.exception.code, "USMAP_DOWNLOAD_BAD")
        self.assertIsNone(usmap_for(CL))

    def test_offline_uses_cache(self):
        from mrforge.sync import sync
        sync(CL, fetch=self._fetch([CL]))
        r = sync(CL, offline=True)
        self.assertEqual(r["source"], "cache")
        with self.assertRaises(ForgeError):
            sync(CL + 1, offline=True)

    def test_bare_key_redacted_in_log_and_tails(self):
        """Tools take the key without 0x: that spelling must not reach the log, even when a tail cut splits it."""
        import sys
        from mrforge.home import home
        from mrforge.util import add_redaction, redact, run
        bare = "c0ffee" * 10 + "abcd"
        add_redaction("0x" + bare)
        self.assertNotIn(bare, redact(f"--aes {bare}"))
        run([sys.executable, "-c", f"import sys; print('x' * 590 + '{bare}'); sys.exit(3)", "--aes", bare])
        log = (home() / "logs" / "mrforge.log").read_text(encoding="utf-8")
        self.assertNotIn(bare, log)
        self.assertNotIn(bare[-20:], log)
        r = run([sys.executable, "-c", f"import sys; print('{bare}'); sys.stderr.write('{bare}')"])
        self.assertNotIn(bare[:20], r["stdout"] + r["stderr"])  # callers slice this text into error messages

    def test_key_never_printed(self):
        import mrforge.sync as S
        secret = "0xTOPSECRET99999"
        orig = S.default_fetch
        S.default_fetch = self._fetch([CL], key=secret)
        try:
            g = make_game(self.tmp / "g")
            code, d = self.cli("sync", "--game", str(g))
            self.assertEqual(code, 0)
            self.assertNotIn(secret, json.dumps(d))
            from mrforge.home import home
            self.assertNotIn(secret, (home() / "logs" / "mrforge.log").read_text(encoding="utf-8"))
            self.assertEqual(S.aes_key(), secret)
        finally:
            S.default_fetch = orig


def _pid_alive(pid: int) -> bool:
    r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True)
    return any(ln.split()[1:2] == [str(pid)] for ln in r.stdout.splitlines() if len(ln.split()) > 1)


def _wait_dead(pid: int, seconds: float = 6.0) -> bool:
    import time
    end = time.time() + seconds
    while time.time() < end:
        if not _pid_alive(pid):
            return True
        time.sleep(0.2)
    return not _pid_alive(pid)


_SLEEPER = "import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(180)"


class Helpers(ForgeCase):
    """Small shared helpers the 1.8.0 audit added or changed."""
    with_game = False

    def test_is_own_deploy(self):
        from mrforge.mods import is_own_deploy
        self.assertTrue(is_own_deploy("ZZZ-mrforge-x", "x"))
        self.assertTrue(is_own_deploy("sub/ZZZ-MRFORGE-X", "x"))
        self.assertFalse(is_own_deploy("ZZZ-mrforge-foo-x", "x"))  # another project whose id ends in -x
        self.assertFalse(is_own_deploy("ZZZ-mrforge-x2", "x"))
        self.assertFalse(is_own_deploy(".", "x"))

    def test_remembered_caches_ok_per_file_state(self):
        from mrforge.tools import remembered
        exe = self.tmp / "tool.exe"
        exe.write_bytes(b"v1")
        calls = []

        def ok():
            calls.append(1)
            return {"ok": True, "output": "v1"}
        self.assertEqual(remembered(exe, "t", ok)["output"], "v1")
        remembered(exe, "t", ok)
        self.assertEqual(len(calls), 1)  # second call from the cache
        exe.write_bytes(b"v2-longer")  # size changes: probed again
        remembered(exe, "t", ok)
        self.assertEqual(len(calls), 2)
        bad = []
        for _ in range(2):
            remembered(exe, "u", lambda: bad.append(1) or {"ok": False})
        self.assertEqual(len(bad), 2)  # a failing probe is never cached

    def test_save_json_leaves_no_temp_and_keeps_old_file_on_failure(self):
        from unittest import mock
        from mrforge.util import load_json, save_json
        f = self.tmp / "d" / "x.json"
        save_json(f, {"a": 1})
        save_json(f, {"a": 2})
        self.assertEqual(load_json(f), {"a": 2})
        with mock.patch("mrforge.util.os.replace", side_effect=OSError("locked")):
            with self.assertRaises(OSError):
                save_json(f, {"a": 3})
        self.assertEqual(load_json(f), {"a": 2})
        self.assertEqual(sorted(x.name for x in f.parent.iterdir()), ["x.json"])

    def test_save_json_retries_a_briefly_held_target(self):
        """A scanner holding the target for a moment made os.replace fail with PermissionError (Windows)."""
        from unittest import mock
        from mrforge.util import load_json, save_json
        f = self.tmp / "held.json"
        save_json(f, {"a": 1})
        real, calls = os.replace, []

        def flaky(src, dst):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError(5, "Access is denied")
            return real(src, dst)
        with mock.patch("mrforge.util.os.replace", side_effect=flaky):
            save_json(f, {"a": 2})
        self.assertEqual((load_json(f), len(calls)), ({"a": 2}, 3))
        with mock.patch("mrforge.util.os.replace", side_effect=PermissionError(5, "Access is denied")):
            with self.assertRaises(PermissionError):  # a lock that stays is still an error
                save_json(f, {"a": 3})
        self.assertEqual(load_json(f), {"a": 2})

    def test_download_goes_through_part_file(self):
        from mrforge.tools import _download
        dest = self.tmp / "asset.zip"
        _download("u", dest, fetch=lambda url: b"DATA")
        self.assertEqual(dest.read_bytes(), b"DATA")

        def broken(url):
            raise OSError("connection reset")
        dest2 = self.tmp / "other.zip"
        with self.assertRaises(OSError):
            _download("u", dest2, fetch=broken)
        self.assertEqual(sorted(x.name for x in self.tmp.glob("*.zip*")), ["asset.zip"])

    def test_write_zip_matches_the_1_7_writer(self):
        from mrforge.util import write_zip
        entries = [("M/a.pak", b"A" * 10), ("M/b.txt", b"hello" + bytes([10]))]
        old = self.tmp / "old.zip"
        with zipfile.ZipFile(old, "w", compression=zipfile.ZIP_STORED) as zf:  # package.py/variant.py up to 1.7.4
            for name, data in entries:
                zi = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                zi.compress_type = zipfile.ZIP_STORED
                zi.external_attr = 0o644 << 16
                zi.create_system = 0
                zf.writestr(zi, data)
        new = self.tmp / "out" / "new.zip"
        write_zip(new, entries)
        self.assertEqual(new.read_bytes(), old.read_bytes())
        self.assertFalse((self.tmp / "out" / "new.zip.tmp").exists())


class Clean(ForgeCase):
    """mrforge clean: old build caches, files of exited processes, unpinned tool folders; report first."""

    def test_report_then_apply_keeps_installed_newest_and_live(self):
        from mrforge.home import home
        from mrforge.tools import lock
        h = home()
        for b in (CL - 300, CL - 200, CL - 100, CL):
            (h / "cache" / "index" / f"{b}.json").write_text("{}", encoding="utf-8")
            (h / "cache" / "vanilla" / str(b)).mkdir(parents=True)
            (h / "cache" / "usmap" / f"5.3.2-{b}+++depot_marvel+S11.0_release-Marvel.usmap").write_bytes(b"U")
        (h / "cache" / "index" / f"{CL + 50}.json").write_text("{}", encoding="utf-8")  # newer than installed
        dead = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"], capture_output=True,
                              text=True).stdout.strip()
        fm = h / "cache" / "fmcp"
        fm.mkdir(parents=True)
        (fm / f"config-{dead}.json").write_text("{}", encoding="utf-8")
        (fm / f"config-{os.getpid()}.json").write_text("{}", encoding="utf-8")
        (h / "tools" / "old-tool").mkdir(parents=True)
        t = lock()["tools"][0]
        (h / "tools" / t["name"] / "v0.0.1").mkdir(parents=True)
        (h / "tools" / t["name"] / t["tag"]).mkdir(parents=True)
        code, d = self.cli("clean")
        self.assertEqual(code, 0, d)
        got = {Path(i["path"]).name for i in d["data"]["items"]}
        self.assertFalse(d["data"]["applied"])
        self.assertEqual(d["data"]["next"], "mrforge clean --apply")
        # keep 2 newest (CL+50, CL) and the installed build CL; CL-100 and older go
        self.assertIn(f"{CL - 100}.json", got)
        self.assertIn(str(CL - 300), got)
        self.assertNotIn(f"{CL}.json", got)
        self.assertNotIn(f"{CL + 50}.json", got)
        self.assertIn(f"config-{dead}.json", got)
        self.assertNotIn(f"config-{os.getpid()}.json", got)  # live process
        self.assertIn("old-tool", got)
        self.assertIn("v0.0.1", got)
        self.assertNotIn(t["tag"], got)
        self.assertTrue((h / "cache" / "index" / f"{CL - 100}.json").is_file())  # report only removed nothing
        code, d = self.cli("clean", "--apply")
        self.assertEqual((code, d["data"]["removed"], d["data"]["failed"]), (0, d["data"]["count"], []), d)
        self.assertFalse((h / "cache" / "index" / f"{CL - 100}.json").exists())
        self.assertTrue((h / "cache" / "index" / f"{CL}.json").is_file())
        self.assertTrue((h / "tools" / t["name"] / t["tag"]).is_dir())
        self.assertEqual(self.cli("clean")[1]["data"]["count"], 0)

    def test_unreal_cook_output_listed_plugin_cache_kept(self):
        import time
        from mrforge.home import home
        ue = home() / "ue" / "Marvel"
        for d in ("Saved/Cooked/Windows", "Saved/MaterialStats", "Saved/Logs", "Intermediate/Build/Win64"):
            (ue / d).mkdir(parents=True)
        (ue / "Saved" / "Cooked" / "Windows" / "a.uasset").write_bytes(b"C" * 100)
        (ue / "Intermediate" / "Build" / "Win64" / "p.obj").write_bytes(b"O" * 2_000_000)
        old, new = ue / "Saved" / "Logs" / "Marvel-backup.log", ue / "Saved" / "Logs" / "Marvel.log"
        old.write_text("old", encoding="utf-8")
        new.write_text("new", encoding="utf-8")
        os.utime(old, (time.time() - 100, time.time() - 100))
        code, d = self.cli("clean")
        self.assertEqual(code, 0, d)
        ue_items = {Path(i["path"]).name for i in d["data"]["items"] if i["kind"] == "ue-output"}
        self.assertEqual(ue_items, {"Cooked", "MaterialStats", "Marvel-backup.log"})
        self.assertEqual(d["data"]["by_kind"]["ue-output"]["count"], 3)
        self.assertEqual(d["data"]["kept"]["ue_intermediate_mb"], 2.0)
        self.assertNotIn("reason", d["data"]["items"][0])  # brief rows; reasons with --full
        self.assertIn("reason", self.cli("clean", "--full")[1]["data"]["items"][0])
        code, d = self.cli("clean", "--apply")
        self.assertEqual((code, d["data"]["failed"]), (0, []), d)
        self.assertFalse((ue / "Saved" / "Cooked").exists())
        self.assertTrue(new.is_file())
        self.assertTrue((ue / "Intermediate" / "Build" / "Win64" / "p.obj").is_file())

    def test_keep_must_be_positive(self):
        self.assertEqual(self.cli("clean", "--keep", "0")[0], 2)


@unittest.skipUnless(os.name == "nt", "Windows job-object lifetime")
class ProcessLifetime(ForgeCase):
    """A child of `run` must not outlive a hard-killed parent (orphaned UnrealEditor-Cmd burned CPU for ~90 min)."""

    with_game = False

    def test_child_dies_with_hard_killed_parent(self):
        pidfile = self.tmp / "child.pid"
        wrapper = self.tmp / "wrapper.py"
        wrapper.write_text(
            "import sys\n"
            f"sys.path.insert(0, {str(ROOT / 'src')!r})\n"
            "from mrforge.util import run\n"
            f"run([sys.executable, '-c', {_SLEEPER!r}, sys.argv[1]], timeout=300)\n", encoding="utf-8")
        proc = subprocess.Popen([sys.executable, str(wrapper), str(pidfile)],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        child = None
        try:
            import time
            for _ in range(100):
                if pidfile.is_file() and pidfile.read_text().strip():
                    child = int(pidfile.read_text().strip())
                    break
                time.sleep(0.1)
            self.assertIsNotNone(child, proc.stdout.read() if proc.poll() is not None else "wrapper never spawned")
            proc.kill()  # TerminateProcess: no finally in the wrapper can run
            proc.wait(timeout=10)
            self.assertTrue(_wait_dead(child), f"child {child} survived its hard-killed parent")
        finally:
            if proc.poll() is None:
                proc.kill()
            if proc.stdout:
                proc.stdout.close()
            if child:
                subprocess.run(["taskkill", "/F", "/PID", str(child)], capture_output=True)

    def test_timeout_kills_the_whole_tree(self):
        from mrforge.util import ForgeError, run
        started, pidfile = self.tmp / "gc.started", self.tmp / "gc.pid"
        spawner = (
            "import subprocess, sys, time\n"
            f"gc = subprocess.Popen([sys.executable, '-c', {_SLEEPER!r}, sys.argv[1]])\n"
            "open(sys.argv[2], 'w').write(str(gc.pid))\n"
            "time.sleep(180)\n")
        gc = None
        try:
            with self.assertRaises(ForgeError) as cm:
                run([sys.executable, "-c", spawner, str(started), str(pidfile)], timeout=3)
            self.assertEqual(cm.exception.code, "TOOL_TIMEOUT")
            gc = int(pidfile.read_text().strip())
            self.assertTrue(_wait_dead(gc), f"grandchild {gc} survived the timeout kill")
        finally:
            if gc:
                subprocess.run(["taskkill", "/F", "/PID", str(gc)], capture_output=True)


class Locks(ForgeCase):
    """Lesson: two projects' builds cooked in the shared Unreal project at once and broke each other's cook."""
    with_game = False

    def test_file_lock_waits_reenters_and_takes_over_dead_holders(self):
        import json as _j
        from mrforge.util import file_lock
        lock = self.tmp / "ue" / "Marvel.lock"
        with file_lock(lock, "a", 0, "BUSY", "fix"):
            with file_lock(lock, "a", 0, "BUSY", "fix"):  # re-entrant in one process
                self.assertTrue(lock.is_file())
            self.assertTrue(lock.is_file())
        self.assertFalse(lock.exists())
        # a live holder (this test's parent process): no wait -> BUSY naming the holder
        lock.write_text(_j.dumps({"pid": os.getppid(), "owner": "mrforge build other", "since": "x"}), encoding="utf-8")
        with self.assertRaises(ForgeError) as cm:
            with file_lock(lock, "a", 0, "BUSY", "fix", poll=0.01):
                pass
        self.assertEqual(cm.exception.code, "BUSY")
        self.assertIn("mrforge build other", cm.exception.message)
        # a holder that exited: taken over
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait()
        lock.write_text(_j.dumps({"pid": p.pid, "owner": "gone", "since": "x"}), encoding="utf-8")
        with file_lock(lock, "a", 0, "BUSY", "fix"):
            self.assertEqual(_j.loads(lock.read_text(encoding="utf-8"))["pid"], os.getpid())

    def test_reentrant_when_the_folder_is_new_and_the_path_relative(self):
        # CI (Windows): the key was str(path) before the folder existed and resolve() after, so a nested acquire
        # with a path that resolves differently (8.3 temp names, a relative path) waited on its own process.
        from mrforge.util import file_lock
        cwd = os.getcwd()
        os.chdir(self.tmp)
        try:
            lock = Path("fresh") / "Marvel.lock"
            with file_lock(lock, "a", 0, "BUSY", "fix"):
                with file_lock(lock, "a", 0, "BUSY", "fix"):
                    self.assertTrue(lock.is_file())
            self.assertFalse(lock.exists())
        finally:
            os.chdir(cwd)

    def test_takeover_keeps_a_lock_another_waiter_just_took(self):
        # Verifier: waiter A judges the holder dead, waiter B takes over first; A must not delete B's live lock.
        import json as _j
        from mrforge import util
        lock = self.tmp / "ue" / "Marvel.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait()
        lock.write_text(_j.dumps({"pid": p.pid, "owner": "gone", "since": "x"}), encoding="utf-8")
        live = {"pid": os.getppid(), "owner": "mrforge build other", "since": "y"}
        real = util.pid_alive

        def racing(pid):
            if pid == p.pid and _j.loads(lock.read_text(encoding="utf-8"))["pid"] == p.pid:
                lock.unlink()  # B renamed the dead lock away and created its own
                lock.write_text(_j.dumps(live), encoding="utf-8")
            return real(pid)
        util.pid_alive = racing
        try:
            with self.assertRaises(ForgeError) as cm:
                with util.file_lock(lock, "a", 0, "BUSY", "fix", poll=0.01):
                    pass
        finally:
            util.pid_alive = real
        self.assertIn("mrforge build other", cm.exception.message)
        self.assertEqual(_j.loads(lock.read_text(encoding="utf-8")), live)
        self.assertEqual(list(lock.parent.glob("*.stale-*")), [])

    def test_cook_takes_the_ue_project_lock(self):
        import json as _j
        from mrforge import uebuild
        from mrforge.home import home
        lock = home() / "ue" / "Marvel.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text(_j.dumps({"pid": os.getppid(), "owner": "mrforge build other", "since": "x"}), encoding="utf-8")
        os.environ["MRFORGE_UE_LOCK_WAIT"] = "0"
        with self.assertRaises(ForgeError) as cm:
            uebuild._cook_one(self.tmp, self.tmp, "x", self.tmp, self.tmp)
        self.assertEqual(cm.exception.code, "UE_PROJECT_BUSY")


class PackageReadme(unittest.TestCase):
    def test_hero_not_repeated(self):
        # Lesson: 'Skin: 1042001 Peni Parker Peni Parker (Default)'
        from mrforge.package import skin_line
        self.assertEqual(skin_line({"skin_id": "1042001", "hero": "Peni Parker", "skin": "Peni Parker (Default)"}),
                         "1042001 Peni Parker (Default)")
        self.assertEqual(skin_line({"skin_id": "1061303", "hero": "Black Widow", "skin": "Will of Galacta"}),
                         "1061303 Black Widow Will of Galacta")
        self.assertEqual(skin_line({"skin_id": "1"}), "1")
        # a skin title that only shares the hero's first letters keeps the hero
        self.assertEqual(skin_line({"skin_id": "2", "hero": "Thor", "skin": "Thorough"}), "2 Thor Thorough")
        self.assertEqual(skin_line({"skin_id": "3", "hero": "Thor", "skin": "Thor"}), "3 Thor")


class DepotRequest(unittest.TestCase):
    def test_the_token_goes_to_the_api_only_and_never_along_a_redirect(self):
        import os
        from unittest import mock

        from mrforge import sync as S
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "", "GH_TOKEN": " tok-for-this-test "}):
            self.assertEqual(S.api_token(), "tok-for-this-test")
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "two\nlines-for-this-test", "GH_TOKEN": ""}):
            self.assertIsNone(S.api_token())  # http.client would quote it in its error
        r = S.request(S.LIST_URL, "tok-for-this-test")
        self.assertEqual(r.unredirected_hdrs.get("Authorization"), "Bearer tok-for-this-test")
        self.assertNotIn("Authorization", r.headers)
        for url in (S.AES_URL, "https://api.github.com.example.org/x"):
            self.assertFalse(S.request(url, "tok-for-this-test").has_header("Authorization"))

    def test_expired_token_falls_back_and_a_used_up_limit_names_the_token(self):
        import io
        import os
        import urllib.error
        from unittest import mock

        from mrforge import sync as S
        seen = []

        def urlopen(req, timeout=0):
            seen.append(req.has_header("Authorization"))
            if seen[-1]:
                raise urllib.error.HTTPError(req.full_url, 401, "Bad credentials", None, None)
            return io.BytesIO(b"[]")
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "old-token-for-test"}), mock.patch("urllib.request.urlopen", urlopen):
            self.assertEqual(S.default_fetch(S.LIST_URL), b"[]")
        self.assertEqual(seen, [True, False])
        self.assertIn("GITHUB_TOKEN", S._listing_fix(urllib.error.HTTPError("u", 403, "rate limit exceeded", None, None)))
        self.assertIn("network", S._listing_fix(OSError("x")))


class NumberedNames(unittest.TestCase):
    def test_names_are_split_like_the_engine_does(self):
        from mrforge.util import ensure_name, fname_split, full_numbered_names
        for name, want in (("SK_1042_1042001", ("SK_1042", 1042002)), ("Bone_0", ("Bone", 1)), ("Tail_08", ("Tail_08", 0)),
                           ("Big_2147483647", ("Big_2147483647", 0)), ("Big_2147483646", ("Big", 2147483647)),
                           ("L_Breast_01_Jnt", ("L_Breast_01_Jnt", 0)), ("_5", ("_5", 0))):
            self.assertEqual(fname_split(name), want)
        d = {"NameMap": ["Known_7"], "v": ["Tail_3", "Known_7"]}
        for n in ("Tail_3", "Tail_4", "Known_7", "Plain"):
            ensure_name(d, n)
        self.assertEqual(d["NameMap"], ["Known_7", "Tail", "Plain"])
        self.assertEqual(full_numbered_names(d, ["Known_7"]), [])
        d["NameMap"].append("Tail_3")
        self.assertEqual(full_numbered_names(d, ["Known_7"]), ["Tail_3"])
