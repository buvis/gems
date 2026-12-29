"""Disposable macOS experiment; never updates an app/core or touches live homes."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import IO

HERE = Path(__file__).resolve().parent


def require(condition: object, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def install_mod(app_home: Path) -> None:
    mod = app_home / "mods" / "update-probe"
    mod.mkdir(parents=True)
    for name in ("main.js", "mod.json"):
        shutil.copy2(HERE / name, mod / name)
    (app_home / "layouts").mkdir()


def copy_apps(root: Path) -> tuple[Path, Path]:
    app_bundle = root / "Probe.app"
    app = app_bundle / "Contents/MacOS/Herdr"
    # Preserve signed bundle metadata. A name other than Herdr.app prevents
    # startup from repointing the user's CLI link (core_bin/cli_link.rs).
    shutil.copytree("/Applications/Herdr.app", app_bundle, symlinks=True)
    core_source = Path(shutil.which("hc") or str(Path.home() / ".local/bin/hc"))
    core_source = core_source.resolve(strict=True)
    core_bundle = root / "Core.app"
    require(
        core_source.parent.name == "MacOS" and core_source.parent.parent.name == "Contents",
        f"core is not inside an app bundle: {core_source}",
    )
    shutil.copytree(core_source.parents[2], core_bundle, symlinks=True)
    core = core_bundle / "Contents/MacOS" / core_source.name
    # Fail before GUI startup if the disposable copies cannot execute.
    for executable in (app, core):
        subprocess.run(["/usr/bin/codesign", "--verify", str(executable)], check=True, capture_output=True, text=True)
        subprocess.run([str(executable), "--version"], check=True, capture_output=True, text=True, timeout=5)
    return app, core


def isolated_env(root: Path, app_home: Path) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("HC_")}
    session = "hb-" + uuid.uuid4().hex[:12]
    env.update(
        {
            "HC_SESSION": session,
            "HERDR_APP_HOME": str(app_home),
            "HERDR_CORE_DIRS": str(root),
            "XDG_CONFIG_HOME": str(root / "config"),
            "XDG_STATE_HOME": str(root / "state"),
            "XDG_CACHE_HOME": str(root / "cache"),
            "XDG_RUNTIME_DIR": str(root / "run"),
            "TMPDIR": str(root / "tmp"),
            "DO_NOT_TRACK": "1",
            "HERDR_APP_NO_SOUND": "1",
        }
    )
    env.pop("HERDR_RELEASES_URL", None)
    for key in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR", "TMPDIR"):
        Path(env[key]).mkdir()
    return env


def write_app_config(app_home: Path, core: Path) -> None:
    (app_home / "settings.json").write_text(json.dumps({"core": str(core), "telemetry": False}))
    (app_home / "shared.json").write_text(json.dumps({"layout": "probe", "frame.welcomed": "skipped"}))
    block = {"type": "block", "id": "probe", "content": {"mod": "update-probe"}}
    (app_home / "layouts/probe.json").write_text(json.dumps(block))
    (app_home / "layouts/empty.json").write_text(json.dumps({"type": "column", "children": []}))


def write_sandbox_profile(root: Path) -> list[str]:
    """Write the Seatbelt profile and return the command prefix that applies it."""
    profile = root / "isolation.sb"
    writable = " ".join(
        f"(subpath {json.dumps(path)})" for path in (str(root), "/private/tmp", "/private/var/folders", "/dev")
    )
    hidden = " ".join(
        f"(subpath {json.dumps(str(Path.home() / path))})" for path in (".config/herdr-app", ".local/state/herdr-core")
    )
    profile.write_text(
        "\n".join(
            [
                "(version 1)",
                "(allow default)",
                "(deny file-write*)",
                f"(allow file-write* {writable})",
                '(deny network-outbound (remote ip "*:*"))',
                f"(deny file-read* {hidden})",
            ]
        )
    )
    return ["/usr/bin/sandbox-exec", "-f", str(profile)]


class IsolatedApp:
    def __init__(self, prefix: list[str], app: Path, app_home: Path, env: dict[str, str]) -> None:
        self.prefix = prefix
        self.app = app
        self.app_home = app_home
        self.env = env
        self.process: subprocess.Popen[bytes] | None = None

    def cli(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        command = [*self.prefix, str(self.app), *args]
        result = subprocess.run(command, env=self.env, capture_output=True, text=True, timeout=8)
        if check and result.returncode:
            raise RuntimeError(f"{args}: {result.stdout} {result.stderr}")
        return result

    def start(self, log: IO[bytes]) -> None:
        command = [*self.prefix, str(self.app)]
        proc = subprocess.Popen(command, env=self.env, stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"isolated app exited {proc.returncode}")
                if self.cli("status", check=False).returncode == 0:
                    self.process = proc
                    return
                time.sleep(0.15)
            raise RuntimeError("isolated app did not become ready")
        except BaseException:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)
            raise

    def quit(self) -> None:
        self.cli("do", "app.quit")
        if self.process is not None:
            self.process.wait(timeout=10)
        self.process = None

    def probe(self) -> dict[str, object]:
        nonce = uuid.uuid4().hex
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            status = json.loads(self.cli("status").stdout)
            if status.get("errors"):
                raise RuntimeError(f"isolated window errors: {status['errors']}")
            accepted = self.cli("do", f"update-probe.probe-{nonce}", check=False)
            if accepted.returncode == 0:
                break
            if "unknown command" not in accepted.stdout + accepted.stderr:
                raise RuntimeError(accepted.stdout + accepted.stderr)
            time.sleep(0.05)
        while time.monotonic() < deadline:
            try:
                response = json.loads((self.app_home / "shared.json").read_text()).get("sysup.update-probe", {})
                if response.get("schema") == 1 and response.get("nonce") == nonce:
                    return response
            except (OSError, ValueError):
                pass
            time.sleep(0.05)
        raise RuntimeError("no matching persisted probe response within 5s")

    def stop(self) -> None:
        if self.process is None or self.process.poll() is not None:
            return
        self.cli("do", "app.quit", check=False)
        try:
            self.process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            self.process.wait(timeout=5)


def check_restart(isolated: IsolatedApp, log: IO[bytes], report: dict, observations: list[str]) -> None:
    isolated.start(log)
    first = isolated.probe()
    observations.append("loaded mod delivered fresh update state through shared.json")
    report["first_state"] = first["state"]
    screenshot = isolated.app_home.parent / "native.png"
    isolated.cli("shot", str(screenshot))
    shutil.copy2(screenshot, HERE / "native.png")
    isolated.quit()
    stale = json.loads((isolated.app_home / "shared.json").read_text())["sysup.update-probe"]
    require(stale["nonce"] == first["nonce"], "persisted reply changed after quit")
    isolated.start(log)
    second = isolated.probe()
    require(second["nonce"] != stale["nonce"], "relaunch returned the old persisted reply")
    observations.append("fresh reply after real isolated app quit/relaunch; old persisted reply ignored")


def check_layout_switch(isolated: IsolatedApp, observations: list[str]) -> None:
    isolated.cli("do", "layout.switch", '{"name":"empty"}')
    time.sleep(0.5)
    missing = isolated.cli("do", "update-probe.probe-" + uuid.uuid4().hex, check=False)
    require(missing.returncode != 0, missing.stdout)
    require("unknown command" in missing.stderr + missing.stdout, "bridge answered from a layout without it")
    observations.append("layout without bridge returns unknown command instead of cached success")
    isolated.cli("do", "layout.switch", '{"name":"probe"}')
    time.sleep(0.5)
    isolated.probe()
    observations.append("probe recovers after switching back to its layout")


def stop_core(isolated: IsolatedApp, core: Path, report: dict) -> None:
    command = [*isolated.prefix, str(core), "server", "stop"]
    try:
        stopped = subprocess.run(command, env=isolated.env, capture_output=True, text=True, timeout=10)
        report["core_stop_code"] = stopped.returncode
        report["core_stop_output"] = stopped.stdout + stopped.stderr
    except subprocess.TimeoutExpired:
        report["core_stop_code"] = "timeout"


def run_probe(root: Path, report: dict) -> None:
    observations: list[str] = []
    app_home = root / "app-home"
    install_mod(app_home)
    app, core = copy_apps(root)
    env = isolated_env(root, app_home)
    write_app_config(app_home, core)
    isolated = IsolatedApp(write_sandbox_profile(root), app, app_home, env)
    log_path = root / "app.log"
    try:
        # A syntax failure here cannot launch the GUI or any core.
        subprocess.run([*isolated.prefix, "/usr/bin/true"], check=True, capture_output=True, text=True)
        with log_path.open("wb") as log:
            check_restart(isolated, log, report, observations)
            check_layout_switch(isolated, observations)
            report["completed"] = True
    except Exception as exc:
        report["error"] = str(exc) + (f": {exc.stderr}" if isinstance(exc, subprocess.CalledProcessError) else "")
    finally:
        isolated.stop()
        stop_core(isolated, core, report)
        report["observations"] = observations
        report["app_log_tail"] = log_path.read_text(errors="replace")[-10000:] if log_path.exists() else ""
        (HERE / "native-result.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps({key: value for key, value in report.items() if key != "app_log_tail"}, indent=2))


def main() -> None:
    report: dict[str, object] = {"completed": False, "observations": []}
    # Darwin Unix-domain socket paths are short; the default /var/folders
    # temporary prefix can leave insufficient room for app/core socket names.
    with tempfile.TemporaryDirectory(prefix="hbridge-", dir="/private/tmp") as directory:
        run_probe(Path(directory).resolve(), report)
    if not report["completed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
