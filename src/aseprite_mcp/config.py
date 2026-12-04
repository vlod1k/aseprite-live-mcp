import json
import os
import secrets
from pathlib import Path


def load_config():
    root = Path(os.environ.get("ASEPRITE_MCP_ROOT", ".runtime/assets")).resolve()
    root.mkdir(parents=True, exist_ok=True)
    config_path = root / ".bridge.json"
    if not config_path.exists():
        try:
            with config_path.open("x", encoding="utf-8") as stream:
                json.dump({"token": secrets.token_hex(32)}, stream)
        except FileExistsError:
            pass
    token = json.loads(config_path.read_text(encoding="utf-8"))["token"]
    if not isinstance(token, str) or len(token) != 64:
        raise ValueError("Invalid bridge token file")
    return root, token, int(os.environ.get("ASEPRITE_MCP_PORT", "9876"))
