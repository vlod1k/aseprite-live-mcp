"""Private staging leases. Unknown writers survive cleanup and server restart."""

import json
import re
import uuid

from .bridge import BridgeError

MiB = 1024 * 1024
KINDS = {
    "preview": (16 * MiB, {"preview.png"}),
    "save": (256 * MiB, {"document.aseprite"}),
    "restore": (256 * MiB, {"document.aseprite"}),
    "checkpoint": (256 * MiB, {"document.aseprite", "preview.png"}),
    "animation": (80 * MiB, {f"{i}.png" for i in range(1, 257)}),
    "tileset": (80 * MiB, {"sheet.png", "aseprite.json"}),
}


def linked(path):
    return path.is_symlink() or path.is_junction()


class Staging:
    def __init__(self, storage, max_jobs=32, max_bytes=512 * MiB):
        self.storage = storage
        self.root = storage.root / ".staging" / "managed"
        self.max_jobs, self.max_bytes = max_jobs, max_bytes
        self.check_root()
        self.root.mkdir(parents=True, exist_ok=True)

    def check_root(self):
        if any(linked(p) for p in (self.root.parent, self.root)):
            raise ValueError("STAGING: linked staging root rejected")
        if self.root.resolve() != self.root:
            raise ValueError("STAGING: staging root moved")

    def inspect(self, path):
        self.check_root()
        if linked(path) or not path.is_dir() or path.parent != self.root:
            raise ValueError("STAGING: invalid job directory")
        lease = path / ".lease.json"
        if linked(lease) or lease.stat().st_size > 4096:
            raise ValueError("STAGING: invalid lease")
        meta = json.loads(lease.read_text())
        if not isinstance(meta, dict):
            raise TypeError("STAGING: corrupt lease shape")
        kind = meta.get("kind")
        if (
            kind not in KINDS
            or meta.get("schema") != 1
            or meta.get("reserved") != KINDS[kind][0]
            or meta.get("state") not in ("local", "unknown", "finished")
            or any(
                meta.get(k) is not None and not isinstance(meta[k], str)
                for k in ("request_id", "client_id", "editor_session")
            )
        ):
            raise ValueError("STAGING: corrupt lease")
        files = list(path.iterdir())
        if any(
            linked(p) or not p.is_file() or p.name not in KINDS[kind][1] | {".lease.json"}
            for p in files
        ):
            raise ValueError("STAGING: foreign or linked content preserved")
        return meta, sum(p.stat().st_size for p in files)

    def status(self):
        self.check_root()
        jobs, invalid = [], []
        for path in self.root.iterdir():
            if not re.fullmatch(r"j-[0-9a-f]{32}", path.name):
                invalid.append(path.name)
                continue
            try:
                meta, size = self.inspect(path)
                jobs.append(dict(meta, id=path.name, bytes=size))
            except (ValueError, OSError, TypeError):
                invalid.append(path.name)
        return {
            "jobs": jobs,
            "invalid": invalid,
            "max_jobs": self.max_jobs,
            "max_bytes": self.max_bytes,
            "admitted_bytes": sum(max(j["reserved"], j["bytes"]) for j in jobs),
        }

    def stage(self, bridge, kind):
        return Job(self, bridge, kind)

    def remove(self, path):
        self.inspect(path)  # Reject foreign content; never recursively delete.
        for item in path.iterdir():
            if item.name != ".lease.json":
                item.unlink()
        (path / ".lease.json").unlink()
        path.rmdir()

    async def cleanup(self, bridge):
        removed = []
        for record in self.status()["jobs"]:
            if record["state"] == "unknown":
                if (
                    not bridge.connected
                    or bridge.session != record["editor_session"]
                    or not record["request_id"]
                ):
                    continue
                result = await bridge.call(
                    "request_status",
                    {"request_id": record["request_id"], "client_id": record["client_id"]},
                )
                response = result.get("response")
                if (
                    result.get("found") is not True
                    or not isinstance(response, dict)
                    or response.get("id") != record["request_id"]
                    or type(response.get("ok")) is not bool
                    or (response["ok"] and not isinstance(response.get("result"), dict))
                    or (not response["ok"] and not isinstance(response.get("error"), str))
                ):
                    continue
            # A local lease might belong to another still-running server. Only a
            # finished lease, or a cache-proven completed writer, can be removed.
            elif record["state"] != "finished":
                continue
            self.remove(self.root / record["id"])
            removed.append(record["id"])
        return dict(self.status(), removed=removed)


class Job:
    def __init__(self, manager, bridge, kind):
        self.manager, self.bridge, self.kind = manager, bridge, kind
        self.directory = manager.root / ("j-" + uuid.uuid4().hex)
        self.unknown = False
        self.meta = {
            "schema": 1,
            "kind": kind,
            "reserved": KINDS[kind][0],
            "state": "local",
            "request_id": None,
            "client_id": None,
            "editor_session": None,
        }

    def write(self):
        # Only this newly created lease is overwritten, never a user asset.
        self.manager.check_root()
        if linked(self.directory) or self.directory.resolve().parent != self.manager.root:
            raise ValueError("STAGING: linked job rejected")
        lease = self.directory / ".lease.json"
        if linked(lease):
            raise ValueError("STAGING: linked lease rejected")
        lease.write_text(json.dumps(self.meta))

    def __enter__(self):
        status = self.manager.status()
        if (
            status["invalid"]
            or len(status["jobs"]) >= self.manager.max_jobs
            or status["admitted_bytes"] + self.meta["reserved"] > self.manager.max_bytes
        ):
            raise ValueError("STAGING: quota or invalid lease blocks new jobs")
        self.directory.mkdir()
        self.write()
        return self

    def file(self, name):
        if name not in KINDS[self.kind][1]:
            raise ValueError("STAGING: unexpected filename")
        self.manager.inspect(self.directory)
        return self.directory / name

    async def call(self, operation, args, target=None, revision=None):
        def submitted(request_id):
            self.unknown = True
            self.meta.update(
                state="unknown",
                request_id=request_id,
                client_id=self.bridge.client_id,
                editor_session=self.bridge.session,
            )
            self.write()

        try:
            result = await self.bridge.call(operation, args, target, revision, on_submit=submitted)
        except BridgeError as error:
            if not str(error).startswith("OUTCOME_UNKNOWN"):
                self.unknown = False
            raise
        else:
            self.unknown = False
            return result

    def __exit__(self, *exc):
        if not self.unknown:
            try:
                self.manager.inspect(self.directory)
                self.meta["state"] = "finished"
                self.write()
                self.manager.remove(self.directory)
            except (ValueError, OSError):
                # Preserve suspicious/foreign content; status reports the issue.
                pass
