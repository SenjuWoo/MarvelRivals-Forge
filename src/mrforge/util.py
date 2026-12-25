"""Shared helpers: named errors, JSON files, hashing, subprocesses, names."""
from __future__ import annotations

import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent
KNOWLEDGE_DIR = PKG_DIR / "knowledge"


class ForgeError(Exception):
    """An expected failure with a stable name and a fix. Exit 1 (or 3 for environment problems)."""

    def __init__(self, code: str, message: str, fix: str = "", exit_code: int = 1, data: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.fix = fix
        self.exit_code = exit_code
        self.data = data or {}

    def as_dict(self) -> dict:
        d = {"code": self.code, "message": self.message}
        if self.fix:
            d["fix"] = self.fix
        return d


class EnvError(ForgeError):
    """Something outside the forge is missing or wrong (game, tool, mapping). Exit 3."""

    def __init__(self, code: str, message: str, fix: str = "", data: dict | None = None):
        super().__init__(code, message, fix, 3, data)


class UsageError(ForgeError):
    def __init__(self, message: str, fix: str = ""):
        super().__init__("USAGE", message, fix, 2)


def load_json(path: Path, default=None):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        if default is not None:
            return default
        raise


def replace_retry(src, dst, tries: int = 20, wait: float = 0.05) -> None:
    """os.replace that retries briefly on PermissionError: on Windows a reader (a virus scanner, the indexer, another
    forge process) holding the target for a moment makes the rename fail."""
    import time
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(wait)


def save_json(path: Path, value) -> None:
    """Atomic write: a crash never leaves a half-written JSON file behind."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # A unique temp name per writer: two processes saving the same cache must not write into one .tmp file.
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    if os.name != "nt":  # mkstemp makes 0600; keep the umask default a plain open() gave
        um = os.umask(0)
        os.umask(um)
        os.chmod(tmp, 0o666 & ~um)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(value, f, indent=2, ensure_ascii=False)
            f.write("\n")
        replace_retry(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


ZIP_TIME = (1980, 1, 1, 0, 0, 0)


def write_zip(out: Path, entries: list[tuple[str, bytes]]) -> None:
    """Deterministic zip: entries in the given order, fixed timestamps and attributes, stored (identical bytes on every
    OS and zlib build; game containers are already Oodle-compressed). Written to a temp name, then renamed."""
    import zipfile
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_STORED) as zf:
        for name, data in entries:
            zi = zipfile.ZipInfo(name, date_time=ZIP_TIME)
            zi.compress_type = zipfile.ZIP_STORED
            zi.external_attr = 0o644 << 16
            zi.create_system = 0
            zf.writestr(zi, data)
    replace_retry(tmp, out)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fwd(path) -> str:
    """Absolute path with forward slashes. UAssetTool rejects some relative output paths."""
    return str(Path(path).resolve()).replace("\\", "/")


def slugify(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", name.strip()).strip("-").lower()
    return s or "mod"


def pak_name(name: str) -> str:
    """Container base name: letters, digits and underscores only (retoc appends _9999999_P)."""
    parts = re.findall(r"[A-Za-z0-9]+", name)
    s = "".join(p[:1].upper() + p[1:] for p in parts)
    return s or "Mod"


def iter_files(root: Path):
    root = Path(root)
    if not root.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for n in sorted(filenames):
            yield Path(dirpath) / n


def rel(path: Path, root: Path) -> str:
    try:
        return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return Path(path).as_posix()


_REDACT: list[str] = []


_NUMBERED = re.compile(r"(.+)_(0|[1-9][0-9]{0,9})", re.S)


def fname_split(name: str) -> tuple[str, int]:
    """How the engine stores a name: 'SK_1042_1042001' is base 'SK_1042' and number 1042002 (the digits + 1).

    Trailing _<digits> is a number unless it has a leading zero ('_08' stays text) or reaches 2^31 - 1. The same text
    stored whole with number 0 prints alike but is another name: the game finds no asset, bone or parameter by it."""
    m = _NUMBERED.fullmatch(name)
    if m and int(m.group(2)) < 0x7FFFFFFF:
        return m.group(1), int(m.group(2)) + 1
    return name, 0


def ensure_name(doc: dict, name: str) -> None:
    """Make `name` writable by `uassettool from_json`: the tool splits a numbered name only when its base is in
    NameMap, and otherwise adds the full text with number 0. So the base goes in, never the full string."""
    names = doc.setdefault("NameMap", [])
    base = fname_split(name)[0]
    if name not in names and base not in names:
        names.append(base)


def full_numbered_names(doc: dict, known) -> list[str]:
    """Name-map entries of an edited package that are missing in `known` (its vanilla NameMap), end in _<number> and
    are used as a whole value: names the tool stored in full (fname_split). A base such as 'SK_1042' may itself end in
    digits, so the entry text alone does not tell. Names of imported objects do not count: an extract writes those whole
    for the game's own packages too, and the packed form refers to them by hash."""
    imported = {x.get("ObjectName") for x in doc.get("Imports") or [] if isinstance(x, dict)}
    values: set[str] = set()
    todo = [v for k, v in doc.items() if k != "NameMap"]
    while todo:
        x = todo.pop()
        if isinstance(x, dict):
            todo += x.values()
        elif isinstance(x, list):
            todo += x
        elif isinstance(x, str):
            values.add(x)
    known = set(known)
    return sorted(n for n in doc.get("NameMap", []) if n not in known and fname_split(n)[1] and n in values
                  and n not in imported)


def add_redaction(secret: str) -> None:
    """Register a secret that must never reach output or logs."""
    # Both spellings: tools take the key without its 0x prefix, the depot stores it with one.
    if not secret:
        return
    bare = secret.removeprefix("0x").removeprefix("0X")
    for s in (secret, bare if len(bare) >= 16 else ""):  # a short bare form would blank ordinary words
        if s and s not in _REDACT:
            _REDACT.append(s)


def redact(text: str) -> str:
    for s in _REDACT:
        text = text.replace(s, "<redacted>")
    return text


# --- process lifetime -----------------------------------------------------------
# A child must not outlive this process: an orphaned UnrealEditor-Cmd from a failed build burned ~90 min of CPU
# with its parent dead (2026-12-05). On Windows the child goes into a job with KILL_ON_JOB_CLOSE: the kernel
# closes our handle however this process dies (crash, Ctrl-C, taskkill /F -- no finally gets to run), and the
# job takes the child's whole tree with it. Any failure to set that up degrades to the old behaviour (the
# timeout/interrupt paths below still kill the tree), never to a failed run.

if os.name == "nt":
    import ctypes as _ctypes

    class _JobBasic(_ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", _ctypes.c_int64), ("PerJobUserTimeLimit", _ctypes.c_int64),
                    ("LimitFlags", _ctypes.c_ulong), ("MinimumWorkingSetSize", _ctypes.c_size_t),
                    ("MaximumWorkingSetSize", _ctypes.c_size_t), ("ActiveProcessLimit", _ctypes.c_ulong),
                    ("Affinity", _ctypes.c_size_t), ("PriorityClass", _ctypes.c_ulong),
                    ("SchedulingClass", _ctypes.c_ulong)]

    class _JobIo(_ctypes.Structure):
        _fields_ = [(n, _ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount",
                     "OtherOperationCount", "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class _JobExtended(_ctypes.Structure):
        _fields_ = [("BasicLimitInformation", _JobBasic), ("IoInfo", _JobIo),
                    ("ProcessMemoryLimit", _ctypes.c_size_t), ("JobMemoryLimit", _ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", _ctypes.c_size_t), ("PeakJobMemoryUsed", _ctypes.c_size_t)]


def job_handle(pid: int):
    """A Windows job holding pid, killed when the last handle closes; None when unavailable (non-Windows)."""
    if os.name != "nt":
        return None
    handle = None
    try:
        k = _ctypes.windll.kernel32
        k.CreateJobObjectW.restype = _ctypes.c_void_p
        k.CreateJobObjectW.argtypes = [_ctypes.c_void_p, _ctypes.c_wchar_p]
        k.SetInformationJobObject.argtypes = [_ctypes.c_void_p, _ctypes.c_int, _ctypes.c_void_p, _ctypes.c_ulong]
        k.AssignProcessToJobObject.argtypes = [_ctypes.c_void_p, _ctypes.c_void_p]
        k.OpenProcess.restype = _ctypes.c_void_p
        k.OpenProcess.argtypes = [_ctypes.c_ulong, _ctypes.c_int, _ctypes.c_ulong]
        k.CloseHandle.argtypes = [_ctypes.c_void_p]
        handle = k.CreateJobObjectW(None, None)
        if not handle:
            return None
        info = _JobExtended()
        info.BasicLimitInformation.LimitFlags = 0x00002000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        ph = k.OpenProcess(0x0101, False, pid)  # PROCESS_TERMINATE|PROCESS_SET_QUOTA: what assign needs
        ok = bool(ph) and bool(k.SetInformationJobObject(handle, 9, _ctypes.byref(info), _ctypes.sizeof(info))) \
            and bool(k.AssignProcessToJobObject(handle, ph))
        if ph:
            k.CloseHandle(ph)
        if not ok:
            k.CloseHandle(handle)
            return None
        return handle
    except Exception:
        if handle:
            try:
                _ctypes.windll.kernel32.CloseHandle(handle)
            except Exception:
                pass
        return None


def pid_alive(pid: int) -> bool:
    """True while a process with this id runs. Windows: OpenProcess + exit code (os.kill(pid, 0) would send Ctrl+C
    there, signal 0 being CTRL_C_EVENT). Unknown (no permission to ask) counts as alive, so nothing is removed."""
    if pid <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True
    k = _ctypes.windll.kernel32
    k.OpenProcess.restype = _ctypes.c_void_p
    k.OpenProcess.argtypes = [_ctypes.c_ulong, _ctypes.c_int, _ctypes.c_ulong]
    k.GetExitCodeProcess.argtypes = [_ctypes.c_void_p, _ctypes.POINTER(_ctypes.c_ulong)]
    k.CloseHandle.argtypes = [_ctypes.c_void_p]
    ph = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not ph:
        return k.GetLastError() == 5  # access denied: it exists but is not ours to ask
    try:
        code = _ctypes.c_ulong()
        return bool(k.GetExitCodeProcess(ph, _ctypes.byref(code))) and code.value == 259  # STILL_ACTIVE
    finally:
        k.CloseHandle(ph)


def close_job(handle) -> None:
    if handle and os.name == "nt":
        try:
            _ctypes.windll.kernel32.CloseHandle(handle)
        except Exception:
            pass


_HELD: dict[str, int] = {}


def _take_over(path: Path, judged: dict, age: float) -> None:
    """Remove a dead holder's lock. It is renamed aside first and checked there: when another waiter took over
    between our read and the rename, the file moved is its live lock, which goes back instead of being deleted."""
    tmp = path.with_name(f"{path.name}.stale-{os.getpid()}")
    try:
        os.replace(path, tmp)
    except OSError:
        return
    try:
        moved = load_json(tmp, {})
        moved_age = time.time() - tmp.stat().st_mtime
    except (OSError, ValueError):
        moved, moved_age = {}, 0.0
    moved = moved if isinstance(moved, dict) else {}
    if moved.get("pid") != judged.get("pid") or moved_age + 1 < age:
        try:
            os.link(tmp, path)  # back in place unless a newer lock already sits there
        except OSError:
            if os.name == "nt":
                try:
                    os.rename(tmp, path)  # refuses an existing target on Windows
                except OSError:
                    pass
    tmp.unlink(missing_ok=True)


@contextmanager
def file_lock(path: Path, owner: str, wait: float, code: str, fix: str, poll: float = 2.0):
    """Cross-process exclusive lock: a lock file created atomically (O_EXCL) holding {pid, owner, since}.

    Re-entrant within one process. A lock whose holder process has exited is taken over. Waits up to `wait` seconds
    for a live holder, then raises ForgeError(code) naming the holder."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    key = os.path.normcase(str(path.resolve()))  # one key however the caller spelled the path
    if _HELD.get(key):
        _HELD[key] += 1
        try:
            yield
        finally:
            _HELD[key] -= 1
        return
    deadline = time.time() + max(0.0, wait)
    holder: dict = {}
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                holder = load_json(path, {})
            except (OSError, ValueError):
                holder = {}  # being written right now, or junk: judged by age below
            holder = holder if isinstance(holder, dict) else {}
            pid = holder.get("pid")
            try:
                age = time.time() - path.stat().st_mtime
            except OSError:
                continue  # released between the two calls
            dead = (isinstance(pid, int) and not pid_alive(pid)) or (not pid and age > 600)
            if dead:
                _take_over(path, holder, age)
                continue
            if time.time() >= deadline:
                raise ForgeError(code, f"held by {holder.get('owner', '?')} (pid {pid}, since {holder.get('since', '?')})",
                                 fix, data={"holder": holder})
            time.sleep(poll)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"pid": os.getpid(), "owner": owner, "since": time.strftime("%Y-%m-%dT%H:%M:%S")}, fh)
        break
    _HELD[key] = 1
    try:
        yield
    finally:
        _HELD.pop(key, None)
        try:
            if load_json(path, {}).get("pid") == os.getpid():
                path.unlink()
        except (OSError, ValueError):
            pass


def kill_tree(pid: int) -> None:
    """Terminate pid and its descendants (taskkill /T on Windows; the process alone elsewhere)."""
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, timeout=30)
            return
        except Exception:
            pass
    try:
        os.kill(pid, signal.SIGKILL)
    except (OSError, ProcessLookupError):
        pass


def run(argv: list, cwd=None, timeout: float | None = 1800, env: dict | None = None) -> dict:
    """Run a process from an argv list (never a shell string). Returns rc, stdout, stderr, seconds."""
    argv = [str(a) for a in argv]
    t = time.time()
    full_env = None
    if env:
        full_env = dict(os.environ)
        full_env.update(env)
    try:
        p = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             stdin=subprocess.DEVNULL, env=full_env)
    except FileNotFoundError as e:
        raise EnvError("TOOL_NOT_RUNNABLE", f"cannot start {argv[0]}: {e}", "run: mrforge setup") from e
    job = job_handle(p.pid)
    try:
        try:
            out_b, err_b = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as e:
            # The partial output says where the tool hung (stdout/stderr are bytes here, or None when it printed nothing).
            tails = [f"{name}: {redact(s.decode('utf-8', errors='replace')).strip()[-300:]}"
                     for name, s in (("stderr", e.stderr), ("stdout", e.stdout)) if s and s.strip()]
            kill_tree(p.pid)
            try:
                p.communicate(timeout=30)  # reap; the partial output above is the report
            except Exception:
                pass
            raise ForgeError("TOOL_TIMEOUT", f"{Path(argv[0]).name} did not finish in {timeout}s"
                             + (f"; last output: {' | '.join(tails)}" if tails else "; it printed nothing"),
                             "retry; if it repeats, run the same step with fewer files") from e
        except BaseException:
            kill_tree(p.pid)  # Ctrl-C and friends: the tree goes with us
            try:
                p.communicate(timeout=30)
            except Exception:
                pass
            raise
    finally:
        close_job(job)
    # Redacted here, once: callers cut this text into messages, and a key cut in half no longer matches.
    out = redact(out_b.decode("utf-8", errors="replace"))
    err = redact(err_b.decode("utf-8", errors="replace"))
    res = {"rc": p.returncode, "stdout": out, "stderr": err, "seconds": round(time.time() - t, 2),
           "argv": [redact(a) for a in argv]}
    try:
        from .home import log_line
        rec = {"argv": res["argv"], "rc": p.returncode, "seconds": res["seconds"]}
        if p.returncode != 0:
            rec["tail"] = (out + err).strip()[-600:]
        log_line("proc", rec)
    except Exception:  # logging must never break a build
        pass
    return res


def python_exe() -> str:
    return sys.executable
