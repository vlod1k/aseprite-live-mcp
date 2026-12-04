import json

import pytest


def files():
    return {"document.aseprite": b"\x00" * 4 + b"\xe0\xa5" + b"\x00" * 122, "preview.png": b"png"}


def test_checkpoints_integrity_retention_restart_and_no_clobber(tmp_path):
    from aseprite_mcp.checkpoints import Checkpoints
    from aseprite_mcp.storage import Workspace

    storage = Workspace(tmp_path)
    store = Checkpoints(storage, max_count=2)
    meta = {
        "document": {"revision": 1},
        "active_frame": 1,
        "active_layer_path": [1],
        "selection": {"x": 0, "y": 0, "width": 0, "height": 0, "rows": []},
    }
    a = store.publish(files(), meta)
    b = store.publish(files(), meta)
    c = store.publish(files(), meta)
    assert c["evicted"] == [a["checkpoint_id"]]
    assert len(Checkpoints(storage, max_count=2).list()["checkpoints"]) == 2
    _, loaded = store.load(b["checkpoint_id"])
    assert loaded["document"]["revision"] == 1
    path = storage.resolve(f".checkpoints/{b['checkpoint_id']}/selection.json")
    path.write_text(json.dumps({"broken": True}))
    with pytest.raises(ValueError, match="integrity"):
        store.load(b["checkpoint_id"])
    assert store.list()["invalid"]
    with pytest.raises(ValueError):
        store.load("../bad")


def test_oversize_checkpoint_does_not_evict_existing(tmp_path):
    from aseprite_mcp.checkpoints import Checkpoints
    from aseprite_mcp.storage import Workspace

    store = Checkpoints(Workspace(tmp_path), max_bytes=20000)
    meta = {"selection": {"x": 0, "y": 0, "width": 0, "height": 0, "rows": []}}
    first = store.publish(files(), meta)
    with pytest.raises(ValueError):
        store.publish(dict(files(), preview_png=b"x" * 30000), meta)
    assert store.load(first["checkpoint_id"])


def test_byte_retention_preserves_unmanaged_files(tmp_path):
    from aseprite_mcp.checkpoints import Checkpoints
    from aseprite_mcp.storage import Workspace

    store = Checkpoints(Workspace(tmp_path), max_count=8, max_bytes=20000)
    meta = {"selection": {"x": 0, "y": 0, "width": 0, "height": 0, "rows": []}}
    payload = files()
    payload["preview.png"] = b"fixture" * 1500
    first = store.publish(payload, meta)
    (store.directory / "my-art.png").write_bytes(b"keep")
    second = store.publish(payload, meta)
    assert second["evicted"] == [first["checkpoint_id"]]
    assert (store.directory / "my-art.png").read_bytes() == b"keep"


def test_managed_checkpoint_alias_cannot_escape_checkpoint_directory(tmp_path):
    from aseprite_mcp.checkpoints import Checkpoints
    from aseprite_mcp.storage import Workspace

    store = Checkpoints(Workspace(tmp_path))
    cp = store.publish(
        files(), {"selection": {"x": 0, "y": 0, "width": 0, "height": 0, "rows": []}}
    )
    original = store.directory / cp["checkpoint_id"]
    outside = tmp_path / "outside-managed"
    original.rename(outside)
    try:
        original.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Windows symlink privilege unavailable")
    with pytest.raises(ValueError):
        store.load(cp["checkpoint_id"])
    assert (outside / "document.aseprite").is_file()


@pytest.mark.parametrize(
    "bad_field,bad_value",
    [
        (None, []),
        (None, None),
        (None, 17),
        ("sha256", []),
        ("sha256", None),
        ("document", None),
        ("document", []),
        ("animation", None),
    ],
)
def test_corrupt_json_shapes_are_recovery_errors_not_inventory_crashes(
    tmp_path, bad_field, bad_value
):
    from aseprite_mcp.checkpoints import Checkpoints
    from aseprite_mcp.storage import Workspace

    store = Checkpoints(Workspace(tmp_path))
    meta = {
        "document": {"revision": 1},
        "selection": {"x": 0, "y": 0, "width": 0, "height": 0, "rows": []},
    }
    record = store.publish(files(), meta)
    path = store.path(record["checkpoint_id"]) / "metadata.json"
    corrupt = json.loads(path.read_text())
    if bad_field:
        corrupt[bad_field] = bad_value
    else:
        corrupt = bad_value
    path.write_text(json.dumps(corrupt), encoding="utf-8")
    with pytest.raises(ValueError, match="integrity"):
        store.load(record["checkpoint_id"])
    inventory = store.list()
    assert len(inventory["invalid"]) == 1 and not inventory["checkpoints"]
    with pytest.raises(ValueError, match="recovery"):
        store.publish(files(), meta)
    assert path.is_file(), "corrupt recovery material must be preserved"
