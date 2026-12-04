param([string]$Workspace = (Join-Path $PSScriptRoot '..\.runtime\assets'), [int]$Port = 9876)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $repo '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Run uv sync first' }
$env:PYTHONPATH = Join-Path $repo 'src'
$env:ASEPRITE_MCP_ROOT = [IO.Path]::GetFullPath($Workspace)
$env:ASEPRITE_MCP_PORT = "$Port"
& $python -m aseprite_mcp.install
if ($LASTEXITCODE -ne 0) { throw 'Extension install failed' }
& codex mcp add aseprite_live --env "ASEPRITE_MCP_ROOT=$env:ASEPRITE_MCP_ROOT" --env "ASEPRITE_MCP_PORT=$Port" --env "PYTHONPATH=$env:PYTHONPATH" -- $python -m aseprite_mcp.server
if ($LASTEXITCODE -ne 0) { throw 'Codex registration failed' }
Write-Output 'Installed. Start/restart Aseprite; open a new Codex chat to discover tools.'
