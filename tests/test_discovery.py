import socket

import pytest


def test_explicit_and_steam_library_discovery_precedence(tmp_path):
    from aseprite_mcp.discovery import discover, steam_libraries

    primary = tmp_path / "Steam"
    other = tmp_path / "Games with spaces"
    (primary / "steamapps").mkdir(parents=True)
    exe = other / "steamapps/common/Aseprite/Aseprite.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"fixture")
    escaped = str(other).replace("\\", "\\\\")
    (primary / "steamapps/libraryfolders.vdf").write_text(
        f'"libraryfolders" {{ "1" {{ "path" "{escaped}" }} }}'
    )
    assert other in steam_libraries(primary)
    assert discover(steam_roots=[primary], registry_candidates=[]) == exe.resolve()
    explicit = tmp_path / "explicit.exe"
    explicit.write_bytes(b"fixture")
    assert (
        discover(explicit, steam_roots=[primary], registry_candidates=[exe]) == explicit.resolve()
    )
    with pytest.raises(FileNotFoundError):
        discover(tmp_path / "missing.exe", steam_roots=[primary], registry_candidates=[exe])


def test_occupied_port_rejected_without_writing_configuration():
    from aseprite_mcp.discovery import check_port

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        with pytest.raises(ValueError, match="PORT_IN_USE"):
            check_port(listener.getsockname()[1])
    for port in (0, -1, 65536, True):
        with pytest.raises(ValueError):
            check_port(port)
