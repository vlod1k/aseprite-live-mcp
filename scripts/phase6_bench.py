"""Reproducible real-GUI SDK benchmark; only a dedicated test profile is launched."""

import argparse
import asyncio
import ctypes
import json
import math
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parents[1]
EXE = Path(
    os.environ.get(
        "ASEPRITE_EXE", r"C:\Program Files (x86)\Steam\steamapps\common\Aseprite\Aseprite.exe"
    )
)
WORK = ROOT / ".runtime/phase6"


def prepare(label, port=9897, revision_trace=False):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", label):
        raise ValueError("Label must be a simple lowercase name")
    base = WORK / label
    if base.exists():
        raise ValueError("Benchmark label exists; choose a fresh label")
    profile = base / "profile"
    extension = profile / "extensions/aseprite-live-mcp"
    extension.mkdir(parents=True)
    assets = base / "assets"
    assets.mkdir()
    token = secrets.token_hex(32)
    (assets / ".bridge.json").write_text(json.dumps({"token": token}))
    for path in (ROOT / "extension").iterdir():
        if path.is_file():
            shutil.copyfile(path, extension / path.name)
    if revision_trace:
        path = extension / "operations.lua"
        code = path.read_text()
        code = code.replace("old={key=key,n=0}", "old={key=key,n=0,parts=fingerprint}")
        code = code.replace(
            "elseif old.key ~= key then old.key=key;old.n=old.n+1 end",
            "elseif old.key ~= key then for i,v in ipairs(fingerprint) do if old.parts[i]~=v then print('DREV',s.id,i,tostring(old.parts[i]),tostring(v)) end end;old.parts=fingerprint;old.key=key;old.n=old.n+1 end",
        )
        path.write_text(code)
    (extension / "config.lua").write_text(
        f"return {{token={json.dumps(token)},port={port},root={json.dumps(assets.as_posix())}}}\n"
    )
    startup = base / "owned.lua"
    startup.write_text("local s=Sprite(4,4);s.layers[1].name='phase6-owned-editor'\n")
    env = dict(os.environ, ASEPRITE_USER_FOLDER=str(profile))
    log = (base / "editor.log").open("wb")
    process = subprocess.Popen(
        [str(EXE), "--script", str(startup)], env=env, stdout=log, stderr=subprocess.STDOUT
    )
    (base / "editor.json").write_text(
        json.dumps(
            {
                "pid": process.pid,
                "exe": str(EXE),
                "profile": str(profile),
                "startup": str(startup),
                "port": port,
            }
        )
    )
    return base, process


class Memory(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
        (name, ctypes.c_size_t)
        for name in (
            "PeakWorkingSetSize",
            "WorkingSetSize",
            "QuotaPeakPagedPoolUsage",
            "QuotaPagedPoolUsage",
            "QuotaPeakNonPagedPoolUsage",
            "QuotaNonPagedPoolUsage",
            "PagefileUsage",
            "PeakPagefileUsage",
        )
    ]


def memory(pid):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.K32GetProcessMemoryInfo.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(Memory),
        ctypes.c_ulong,
    ]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x410, False, pid)
    if not handle:
        return {"unavailable": ctypes.get_last_error()}
    try:
        info = Memory()
        info.cb = ctypes.sizeof(info)
        if not kernel.K32GetProcessMemoryInfo(handle, ctypes.byref(info), info.cb):
            return {"unavailable": ctypes.get_last_error()}
        return {
            "rss_bytes": info.WorkingSetSize,
            "cumulative_peak_rss_bytes": info.PeakWorkingSetSize,
            "private_commit_bytes": info.PagefileUsage,
        }
    finally:
        kernel.CloseHandle(handle)


def server_pid(port):
    result = subprocess.check_output(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            f"(Get-NetTCPConnection -LocalPort {port} -State Listen).OwningProcess | Select-Object -First 1",
        ],
        text=True,
    )
    return int(result.strip())


def stats(values):
    ordered = sorted(values)
    return {
        "samples": len(values),
        "p50_ms": ordered[math.ceil(len(values) * 0.5) - 1],
        "p95_ms": ordered[math.ceil(len(values) * 0.95) - 1],
        "min_ms": ordered[0],
        "max_ms": ordered[-1],
    }


def args_for(mode, size, x, y, tile, color):
    if mode == "grid":
        return "draw_grid", {"x": x, "y": y, "rows": ["r" * tile] * tile, "legend": {"r": color}}
    if mode == "raw":
        return "draw_pixels", {
            "pixels": [[px, py, color] for py in range(y, y + tile) for px in range(x, x + tile)]
        }
    if mode == "rle":
        return "batch_draw", {
            "operations": [
                {
                    "kind": "runs",
                    "x": 0,
                    "y": 0,
                    "runs": [[x, py, tile] for py in range(y, y + tile)],
                    "color": color,
                }
            ]
        }
    return "batch_draw", {
        "operations": [
            {"kind": "rectangle", "x": x, "y": y, "width": tile, "height": tile, "color": color}
        ]
    }


async def benchmark(
    label,
    base,
    port,
    pid,
    samples,
    sizes=(32, 64, 256, 1024),
    modes=("grid", "rle", "raw", "batch"),
    preview=True,
):
    env = dict(
        os.environ,
        PYTHONPATH=os.environ.get("ASEPRITE_BENCH_SOURCE", str(ROOT / "src")),
        ASEPRITE_MCP_ROOT=str(base / "assets"),
        ASEPRITE_MCP_PORT=str(port),
    )
    reports = []
    cold = []
    args = (
        [str(ROOT / "scripts/phase6_diagnose.py"), "--stdio"]
        if os.environ.get("ASEPRITE_BENCH_DIAGNOSTIC")
        else ["-m", "aseprite_mcp.server"]
    )
    params = StdioServerParameters(command=sys.executable, args=args, env=env)
    for n in range(3):
        began = time.perf_counter()
        async with Client(params, read_timeout_seconds=45) as c:
            for attempt in range(300):
                result = await c.call_tool("ping", {})
                if result.is_error:
                    raise RuntimeError(str(result.content))
                if result.structured_content["connected"]:
                    break
                await asyncio.sleep(0.1)
            else:
                raise RuntimeError("No isolated GUI handshake")
            cold.append((time.perf_counter() - began) * 1000)
        print(f"cold startup {n + 1}/3 complete", flush=True)
    async with Client(params, read_timeout_seconds=45) as c:
        for _ in range(80):
            if (await c.call_tool("ping", {})).structured_content["connected"]:
                break
            await asyncio.sleep(0.1)
        server = server_pid(port)

        async def measured(name, arguments):
            began = time.perf_counter()
            r = await c.call_tool(name, arguments)
            ms = (time.perf_counter() - began) * 1000
            inbound = len(
                json.dumps({"name": name, "arguments": arguments}, separators=(",", ":")).encode()
            )
            outbound = len(r.model_dump_json(by_alias=True).encode())
            if r.is_error:
                (base / "failure.json").write_text(
                    json.dumps(
                        {
                            "operation": name,
                            "elapsed_ms": ms,
                            "error": [item.text for item in r.content if hasattr(item, "text")],
                            "no_retry": True,
                        },
                        indent=2,
                    )
                )
                raise RuntimeError(f"{name}: {r.content}")
            return r, ms, inbound, outbound

        for tool in ("ping", "get_editor_state"):
            times = []
            incoming = outgoing = 0
            for _ in range(max(samples, 20)):
                _, ms, ib, ob = await measured(tool, {})
                times.append(ms)
                incoming += ib
                outgoing += ob
            reports.append(
                dict(
                    operation=tool,
                    **stats(times),
                    calls=len(times),
                    input_json_bytes=incoming,
                    output_json_bytes=outgoing,
                    server_memory=memory(server),
                    editor_memory=memory(pid),
                )
            )
        for size in sizes:
            for mode in modes:
                doc = (
                    await c.call_tool("create_sprite", {"width": size, "height": size})
                ).structured_content
                sid, revision = doc["id"], doc["revision"]
                times = []
                incoming = outgoing = calls = 0
                revision_refreshes = 0
                # Large images are explicitly tiled; budgets/Undo granularity are not bypassed.
                tile = min(size, 256)
                repeats = max(samples, 20) if size == 64 else samples
                for sample in range(repeats + 1):
                    total = 0
                    for y in range(0, size, tile):
                        for x in range(0, size, tile):
                            tool, arguments = args_for(
                                mode, size, x, y, tile, "#3a8bcdff" if sample % 2 else "#987345ff"
                            )
                            # Sample current preconditions after constructing large
                            # arguments. No rejected mutation is resubmitted.
                            fresh = await c.call_tool("get_editor_state", {})
                            if fresh.is_error:
                                raise RuntimeError("Preflight state read failed")
                            observed = next(
                                d for d in fresh.structured_content["sprites"] if d["id"] == sid
                            )["revision"]
                            revision_refreshes += observed != revision
                            revision = observed
                            result, ms, ib, ob = await measured(
                                tool, dict(arguments, sprite_id=sid, expected_revision=revision)
                            )
                            revision = result.structured_content["document"]["revision"]
                            total += ms
                            if sample:
                                incoming += ib
                                outgoing += ob
                                calls += 1
                    if sample:
                        times.append(total)
                reports.append(
                    dict(
                        operation=mode,
                        size=size,
                        tile_size=tile,
                        undo_steps_per_sample=(size // tile) ** 2,
                        preflight_state_calls=(repeats + 1) * (size // tile) ** 2,
                        revision_refreshes=revision_refreshes,
                        **stats(times),
                        calls=calls,
                        input_json_bytes=incoming,
                        output_json_bytes=outgoing,
                        server_memory=memory(server),
                        editor_memory=memory(pid),
                    )
                )
                # Read back both corners; timing an empty wire payload is invalid evidence.
                for px, py in ((0, 0), (size - 1, size - 1)):
                    check = await c.call_tool(
                        "get_pixel_data",
                        {"sprite_id": sid, "x": px, "y": py, "width": 1, "height": 1},
                    )
                    expected = "#3a8bcdff" if repeats % 2 else "#987345ff"
                    if check.is_error or check.structured_content["rows"] != [[expected]]:
                        raise RuntimeError(f"Pixel readback failed: {mode}{size}")
                reports[-1]["corner_readback"] = "passed"
                (base / "measurements.json").write_text(
                    json.dumps(
                        {"label": label, "rows": reports, "cold_startup": stats(cold)}, indent=2
                    )
                )
                print(f"{label}: {mode}{size} p95={stats(times)['p95_ms']:.1f}ms", flush=True)
                if size == 64 and mode == "grid" and preview:
                    for kind in ("uncached", "cached"):
                        times = []
                        for i in range(max(samples, 20)):
                            if kind == "uncached":
                                change = await c.call_tool(
                                    "draw_pixels",
                                    {
                                        "sprite_id": sid,
                                        "expected_revision": revision,
                                        "pixels": [[0, 0, "#000000ff" if i % 2 else "#ffffffff"]],
                                    },
                                )
                                if change.is_error:
                                    raise RuntimeError(str(change.content))
                                revision = change.structured_content["document"]["revision"]
                            _, ms, _, _ = await measured(
                                "get_canvas_preview",
                                {"sprite_id": sid, "frame": 1, "scale": 1, "background": "alpha"},
                            )
                            times.append(ms)
                        reports.append(
                            dict(operation="preview64_" + kind, **stats(times), calls=len(times))
                        )
        report = {
            "label": label,
            "config": {
                "os": platform.platform(),
                "python": sys.version,
                "cpu": platform.processor(),
                "logical_cpus": os.cpu_count(),
                "aseprite": (
                    await asyncio.to_thread(
                        subprocess.check_output, [str(EXE), "--version"], text=True
                    )
                ).strip(),
                "samples": samples,
                "port": port,
                "editor_profile": "isolated ASEPRITE_USER_FOLDER",
            },
            "definitions": {
                "latency": "SDK command roundtrip; large samples sum tile calls; preparation, preflight state reads, JSON byte accounting and memory sampling excluded",
                "preflight": "preflight_state_calls and revision_refreshes include warmup; measured mutation calls exclude warmup. Fresh preconditions for each NEW command; rejected commands never resubmitted",
                "percentile": "nearest-rank; small samples are exploratory, not statistical certification",
                "bytes": "serialized tool name/arguments + SDK result, excludes JSON-RPC envelope/framing",
                "memory": "OS RSS/private commit, cumulative process peak (not per-operation peak)",
                "cold": "new stdio server initialize to first connected ping, includes editor reconnect;3 starts",
            },
            "cold_startup": stats(cold),
            "rows": reports,
        }
        (base / "measurements.json").write_text(json.dumps(report, indent=2))
        return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--label", required=True)
    p.add_argument("--port", type=int, default=9897)
    p.add_argument("--samples", type=int, default=5)
    p.add_argument("--revision-trace", action="store_true")
    p.add_argument("--sizes", default="32,64,256,1024")
    p.add_argument("--modes", default="grid,rle,raw,batch")
    p.add_argument("--skip-preview", action="store_true")
    a = p.parse_args()
    base, proc = prepare(a.label, a.port, a.revision_trace)
    asyncio.run(
        benchmark(
            a.label,
            base,
            a.port,
            proc.pid,
            a.samples,
            tuple(map(int, a.sizes.split(","))),
            tuple(a.modes.split(",")),
            not a.skip_preview,
        )
    )
