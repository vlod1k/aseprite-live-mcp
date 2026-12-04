"""Durable, integrity-checked checkpoint bundles with explicit bounded retention."""

import hashlib
import json
import re
import shutil
import time
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SelectionMask(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    x: int = Field(ge=-32768, le=32767)
    y: int = Field(ge=-32768, le=32767)
    width: int = Field(ge=0, le=2048)
    height: int = Field(ge=0, le=2048)
    rows: list[str] = Field(max_length=2048)

    @model_validator(mode="after")
    def mask(self):
        if (
            self.width * self.height > 262144
            or len(self.rows) != self.height
            or any(len(row) != self.width or re.search("[^x.]", row) for row in self.rows)
        ):
            raise ValueError("Invalid selection mask")
        return self


def encoded(value):
    return json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Checkpoints:
    names = frozenset({"document.aseprite", "preview.png", "selection.json", "metadata.json"})

    def __init__(self, storage, max_count=8, max_bytes=128 * 1024 * 1024):
        self.storage = storage
        self.max_count = max_count
        self.max_bytes = max_bytes
        self.directory = storage.resolve(".checkpoints")
        self.directory.mkdir(parents=True, exist_ok=True)

    def path(self, checkpoint_id):
        if not re.fullmatch(r"cp-[0-9a-f]{32}", checkpoint_id):
            raise ValueError("Invalid checkpoint ID")
        raw = self.directory / checkpoint_id
        if raw.is_symlink() or raw.is_junction():
            raise ValueError("Checkpoint links rejected")
        path = self.storage.resolve(f".checkpoints/{checkpoint_id}")
        if path.parent != self.directory:
            raise ValueError("Checkpoint escapes managed directory")
        return path

    def load(self, checkpoint_id):
        path = self.path(checkpoint_id)
        if {p.name for p in path.iterdir()} != self.names:
            raise ValueError("Checkpoint integrity: unexpected files")
        sizes = {name: (path / name).stat().st_size for name in self.names}
        if (
            sum(sizes.values()) > self.max_bytes
            or sizes["metadata.json"] > 2 * 1024 * 1024
            or sizes["selection.json"] > 1024 * 1024
        ):
            raise ValueError("Checkpoint integrity: size budget exceeded")
        if any((path / name).is_symlink() or not (path / name).is_file() for name in self.names):
            raise ValueError("Checkpoint integrity: invalid files")
        files = {name: (path / name).read_bytes() for name in self.names}
        meta = json.loads(files["metadata.json"])
        if (
            not isinstance(meta, dict)
            or not isinstance(meta.get("sha256"), dict)
            or not isinstance(meta.get("document", {}), dict)
            or not isinstance(meta.get("animation", {}), dict)
            or meta.get("schema") != "aseprite-live.checkpoint.v1"
            or meta.get("checkpoint_id") != checkpoint_id
            or type(meta.get("created_ns")) is not int
        ):
            raise ValueError("Checkpoint integrity: schema mismatch")
        for name in self.names - {"metadata.json"}:
            if meta.get("sha256", {}).get(name) != digest(files[name]):
                raise ValueError("Checkpoint integrity: hash mismatch")
        selection = SelectionMask.model_validate(json.loads(files["selection.json"])).model_dump()
        meta["selection"] = selection
        data = files["document.aseprite"]
        if len(data) < 128 or data[4:6] != b"\xe0\xa5":
            raise ValueError("Checkpoint integrity: invalid Aseprite header")
        return files, meta

    def list(self):
        records = []
        invalid = []
        for path in self.directory.iterdir():
            if not re.fullmatch(r"cp-[0-9a-f]{32}", path.name):
                continue
            try:
                files, meta = self.load(path.name)
                records.append(
                    {
                        "checkpoint_id": path.name,
                        "created_ns": meta["created_ns"],
                        "bytes": sum(map(len, files.values())),
                        "source_revision": meta.get("document", {}).get("revision"),
                        "active_frame": meta.get("active_frame"),
                    }
                )
            except (ValueError, OSError, TypeError, KeyError) as error:
                invalid.append({"checkpoint_id": path.name, "error": str(error)[:200]})
        return {
            "checkpoints": sorted(records, key=lambda item: item["created_ns"]),
            "invalid": invalid,
            "quota": {"max_count": self.max_count, "max_bytes": self.max_bytes},
            "recovery": "Invalid bundles are preserved; inspect integrity errors. Restore creates a fresh document, not Undo history.",
        }

    def publish(self, files, metadata):
        files = dict(files)
        if set(files) != {"document.aseprite", "preview.png"}:
            raise ValueError("Invalid checkpoint files")
        selection = SelectionMask.model_validate(metadata["selection"]).model_dump()
        files["selection.json"] = encoded(selection)
        checkpoint_id = "cp-" + uuid.uuid4().hex
        meta = {k: v for k, v in metadata.items() if k != "selection"}
        meta.update(
            schema="aseprite-live.checkpoint.v1",
            checkpoint_id=checkpoint_id,
            created_ns=time.time_ns(),
            sha256={name: digest(data) for name, data in files.items()},
            undo_history_saved=False,
        )
        files["metadata.json"] = encoded(meta)
        total = sum(map(len, files.values()))
        if total > self.max_bytes:
            raise ValueError("Checkpoint exceeds byte quota")
        inventory = self.list()
        if inventory["invalid"]:
            raise ValueError(
                "Checkpoint recovery required: invalid bundles preserved; refusing retention deletion"
            )
        self.storage.publish_bundle(files, f".checkpoints/{checkpoint_id}")
        records = inventory["checkpoints"] + [
            {"checkpoint_id": checkpoint_id, "created_ns": meta["created_ns"], "bytes": total}
        ]
        evicted = []
        while (
            len(records) > self.max_count or sum(item["bytes"] for item in records) > self.max_bytes
        ):
            old = records.pop(0)
            path = self.path(old["checkpoint_id"])
            # Resolve and validate again immediately before deleting only this owned bundle.
            self.load(old["checkpoint_id"])
            shutil.rmtree(path)
            evicted.append(old["checkpoint_id"])
        return {
            "checkpoint_id": checkpoint_id,
            "bytes": total,
            "source_revision": meta.get("document", {}).get("revision"),
            "preview_path": str(self.path(checkpoint_id) / "preview.png"),
            "evicted": evicted,
            "quota": inventory["quota"],
        }
