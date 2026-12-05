"""Install only this extension; never touch images or other extensions."""

import json
import os
import shutil
import subprocess
from pathlib import Path

from .config import load_config


def main():
    root, token, port = load_config()
    destination = Path(os.environ["APPDATA"]) / "Aseprite" / "extensions" / "aseprite-live-mcp"
    destination.mkdir(parents=True, exist_ok=True)
    source = Path(__file__).resolve().parents[2] / "extension"
    for name in [
        "main.lua",
        "operations.lua",
        "document.lua",
        "advanced.lua",
        "palette_ops.lua",
        "animation.lua",
        "visual.lua",
        "transport.lua",
        "compact.lua",
        "package.json",
    ]:
        shutil.copyfile(source / name, destination / name)
    # JSON string quoting is valid for these hex/forward-slashed Lua strings.
    (destination / "config.lua").write_text(
        f"return {{token={json.dumps(token)},port={port},root={json.dumps(root.as_posix())}}}\n",
        encoding="utf-8",
    )
    if os.name == "nt":
        account = subprocess.check_output(["whoami"], text=True).strip()
        for path in [root / ".bridge.json", destination / "config.lua"]:
            subprocess.run(
                ["icacls", str(path), "/inheritance:r", "/grant:r", f"{account}:(F)"],
                check=True,
                capture_output=True,
            )
    print(f"Extension installed: {destination}")


if __name__ == "__main__":
    main()
