import json


def test_missing_manifest_doctor_is_read_only_and_actionable(tmp_path):
    from aseprite_mcp.doctor import inspect_install

    absent = tmp_path / "missing/install.json"
    report = inspect_install(absent, check_executable=False)
    assert report["status"] == "failed"
    assert not absent.parent.exists()
    assert any(c["check"] == "manifest" and c["status"] == "failed" for c in report["checks"])


def test_doctor_checks_hashes_config_and_registration_without_leaking_token(tmp_path):
    from test_deployment import Registration, options

    from aseprite_mcp.deployment import deploy
    from aseprite_mcp.doctor import inspect_install

    args = options(tmp_path)
    registration = Registration()
    deploy(**args, registration=registration)
    before = {
        str(p.relative_to(tmp_path)): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()
    }
    report = inspect_install(args["manifest"], registration=registration, check_executable=False)
    assert report["status"] == "passed", report
    token = json.loads((args["workspace"] / ".bridge.json").read_text())["token"]
    assert token not in json.dumps(report)
    assert before == {
        str(p.relative_to(tmp_path)): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()
    }
    (args["profile"] / "extensions/aseprite-live-mcp/main.lua").write_text("changed")
    assert (
        inspect_install(args["manifest"], registration=registration, check_executable=False)[
            "status"
        ]
        == "failed"
    )


def test_malformed_token_is_diagnostic_not_exception_or_secret_output(tmp_path):
    from test_deployment import options

    from aseprite_mcp.deployment import deploy
    from aseprite_mcp.doctor import inspect_install

    args = options(tmp_path)
    deploy(**args)
    (args["workspace"] / ".bridge.json").write_text("private malformed secret")
    report = inspect_install(args["manifest"], check_executable=False)
    assert report["status"] == "failed" and "private malformed secret" not in json.dumps(report)


async def test_live_png_uses_decoded_dimensions_not_nonexistent_native_metadata(
    tmp_path, monkeypatch
):
    import asyncio
    from io import BytesIO

    from PIL import Image
    from test_deployment import options

    from aseprite_mcp import bridge, doctor, visual
    from aseprite_mcp.deployment import deploy

    args = options(tmp_path)
    deploy(**args)

    class Peer:
        def __init__(self, *args, **kwargs):
            self.ready = asyncio.Event()
            self.ready.set()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def call(self, name, args):
            if name == "ping":
                return {"version": "1.3.18.6", "api_version": 41}
            return {"active_id": 1, "sprites": [{"id": 1, "revision": 0}]}

    class Preview:
        def __init__(self, *args):
            pass

        async def preview(self, *args, **kwargs):
            output = BytesIO()
            Image.new("RGBA", (2, 3)).save(output, format="PNG")
            return output.getvalue(), {"crop": {"width": 2, "height": 3}, "frame": 1}

    monkeypatch.setattr(bridge, "Bridge", Peer)
    monkeypatch.setattr(visual, "VisualService", Preview)
    monkeypatch.setattr(doctor, "check_port", lambda port: None)
    checks = await doctor.live_check(args["manifest"], preview=True)
    png = next(c for c in checks if c["check"] == "native_png")
    assert (
        png["status"] == "passed" and png["detail"]["width"] == 2 and png["detail"]["height"] == 3
    )
