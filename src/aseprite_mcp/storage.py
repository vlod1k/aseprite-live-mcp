"""Workspace containment and atomic no-clobber publication."""

import os
import re
import shutil
import tempfile
from functools import cached_property
from pathlib import Path


class Workspace:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    @cached_property
    def staging(self):
        from .staging import Staging

        return Staging(self)

    def resolve(self, name: str) -> Path:
        if not name or ":" in name or name.startswith(("\\", "/")):
            raise ValueError("Only workspace-relative paths are allowed")
        parts = re.split(r"[/\\]", name)
        for part in parts:
            if part in ("", ".", "..") or part.endswith((" ", ".")):
                raise ValueError("Invalid path component")
            if re.fullmatch(r"(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?", part):
                raise ValueError("Reserved Windows path")
        path = self.root.joinpath(*parts).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("Path escapes workspace")
        return path

    def publish(self, data: bytes, name: str) -> Path:
        target = self.resolve(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, staging = tempfile.mkstemp(dir=target.parent, suffix=".staging")
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            # Windows rename refuses an existing destination; POSIX rename replaces it.
            if os.name == "nt":
                os.rename(staging, target)
            else:
                os.link(staging, target)
            return target
        finally:
            if os.path.exists(staging):
                os.unlink(staging)

    def publish_bundle(self, files: dict[str, bytes], name: str) -> Path:
        """Publish a complete new directory on this filesystem, never replacing a target."""
        target = self.resolve(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(dir=target.parent, prefix=".bundle-"))
        try:
            for filename, data in files.items():
                if Path(filename).name != filename or filename in (".", ".."):
                    raise ValueError("Bundle filenames must be plain names")
                with (staging / filename).open("xb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
            # Windows rename is no-clobber for files and directories. On POSIX,
            # atomically reserve target first; do not silently replace an empty dir.
            if os.name != "nt":
                raise ValueError("Atomic directory bundles currently require Windows")
            os.rename(staging, target)
            return target
        finally:
            if staging.exists():
                shutil.rmtree(staging)
