"""Windows Aseprite discovery and non-mutating preflight probes."""

import json
import os
import re
import socket
import subprocess
import tempfile
from pathlib import Path


def steam_libraries(root):
    root = Path(root)
    result = [root]
    vdf = root / "steamapps/libraryfolders.vdf"
    if vdf.is_file():
        text = vdf.read_text(encoding="utf-8-sig")
        for key, value in re.findall(r'"([^"\\]+)"\s*"((?:\\.|[^"\\])*)"', text):
            if key == "path" or key.isdigit():
                try:
                    value = json.loads('"' + value + '"')
                except json.JSONDecodeError:
                    continue
                path = Path(value)
                if path.is_absolute() and path not in result:
                    result.append(path)
    return result


def registry_paths():
    candidates = []
    steam = []
    if os.name != "nt":
        return candidates, steam
    import winreg

    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            for key, field, kind in (
                (r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Aseprite.exe", "", "exe"),
                (r"SOFTWARE\Valve\Steam", "SteamPath", "steam"),
                (r"SOFTWARE\Valve\Steam", "InstallPath", "steam"),
                (
                    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Steam App 431730",
                    "InstallLocation",
                    "directory",
                ),
            ):
                try:
                    with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as handle:
                        value = winreg.QueryValueEx(handle, field)[0]
                    path = Path(value)
                    if kind == "steam":
                        steam.append(path)
                    else:
                        candidates.append(path / "Aseprite.exe" if kind == "directory" else path)
                except OSError:
                    continue
    return candidates, steam


def discover(explicit=None, *, registry_candidates=None, steam_roots=None):
    if explicit is not None:
        path = Path(explicit).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError("ASEPRITE_NOT_FOUND: explicit executable missing")
        return path
    native, steam = (
        registry_paths() if registry_candidates is None or steam_roots is None else ([], [])
    )
    candidates = list(native if registry_candidates is None else registry_candidates)
    roots = list(steam if steam_roots is None else steam_roots)
    for env in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.environ.get(env):
            roots.append(Path(os.environ[env]) / "Steam")
    for root in roots:
        for library in steam_libraries(root):
            candidates.append(library / "steamapps/common/Aseprite/Aseprite.exe")
    for candidate in candidates:
        if Path(candidate).is_file():
            return Path(candidate).resolve()
    raise FileNotFoundError("ASEPRITE_NOT_FOUND: pass --aseprite-exe / -AsepriteExe")


def check_port(port):
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Port must be1..65535")
    try:
        with socket.socket() as sock:
            if os.name == "nt":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind(("127.0.0.1", port))
    except OSError as error:
        raise ValueError(
            f"PORT_IN_USE:127.0.0.1:{port}; stop the existing client or choose another port"
        ) from error


def probe(executable):
    with tempfile.TemporaryDirectory(prefix="aseprite-mcp-probe-") as directory:
        script = Path(directory) / "probe.lua"
        script.write_text(
            "print(json.encode{version=tostring(app.version),api=app.apiVersion,websocket=type(WebSocket),timer=type(Timer),ui=app.isUIAvailable})",
            encoding="utf-8",
        )
        result = subprocess.run(
            [str(executable), "-b", "--script", str(script)],
            env=dict(os.environ, ASEPRITE_USER_FOLDER=str(Path(directory) / "profile")),
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    for line in result.stdout.splitlines():
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and isinstance(data.get("api"), int):
            if (
                data["api"] < 41
                or data.get("websocket") != "function"
                or data.get("timer") != "function"
            ):
                raise ValueError("UNSUPPORTED_ASEPRITE_API: API41+ and WebSocket/Timer required")
            return dict(data, tested=data["version"] == "1.3.18.6" and data["api"] == 41)
    raise ValueError("ASEPRITE_PROBE_FAILED: executable did not return expected API capabilities")
