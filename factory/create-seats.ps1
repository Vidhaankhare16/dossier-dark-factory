# Create the band's seats as Band-owned headless runtimes. Run with -DryRun first.
# Usage: .\create-seats.ps1 -Repo C:\sfb\band-work\<name> -Prefix <unique session prefix> [-DryRun]
# Reads <Repo>\factory\seats.json:
#   { "<seat>": { "harness": "Claude Code", "model": "<id>", "effort": "<level>", "compactAt": <tokens> }, ... }
# Claude Code seats get the mandate as live-linked owner instructions. Kiro seats cannot receive
# instructions over ACP; their mandate is loaded from the workspace steering file instead.
param(
  [Parameter(Mandatory)] [string] $Repo,
  [Parameter(Mandatory)] [string] $Prefix,
  [switch] $DryRun
)
$ErrorActionPreference = "Stop"
$band = "$env:LOCALAPPDATA\Band\band.exe"
$kiro = "$env:LOCALAPPDATA\Kiro-Cli\kiro-cli.exe"
$seats = Get-Content -Raw "$Repo\factory\seats.json" | ConvertFrom-Json

# Grants a seat never needs (posting as the owner, creating or administering agents).
$deny = @("send_as_owner", "create_hosted_agents", "manage_agent_runtimes", "manage_teams",
          "manage_folders", "delete_folders", "integrations", "provider_programs", "routines",
          "manage_chat_people")

foreach ($p in $seats.PSObject.Properties) {
  $seat = $p.Name; $s = $p.Value
  $session = "$Prefix-$seat"
  $mandate = "$Repo\mandates\$seat.md"
  if ($s.harness -eq "Claude Code") {
    $args = @("agent", "create", "--session", $session, "--name", $seat, "--cwd", $Repo,
      "--transport", "claude-code-cli", "--runtime-auth", "subscription",
      "--runtime-model", $s.model, "--runtime-effort", $s.effort,
      "--claude-permission-mode", $s.permissionMode,
      "--claude-context-mode", "local_config", "--claude-strict-mcp-config")
    if (-not $DryRun) { $args += @("--instructions-file", $mandate) }
  } else {
    $args = @("agent", "create", "--session", $session, "--name", $seat, "--cwd", $Repo,
      "--transport", "acp", "--spawn-command", $kiro,
      "--spawn-arg=acp", "--spawn-arg=--model", "--spawn-arg=$($s.model)",
      "--spawn-arg=--effort", "--spawn-arg=$($s.effort)",
      "--spawn-arg=--trust-all-tools", "--spawn-arg=--agent-engine", "--spawn-arg=v2")
  }
  if ($DryRun) { $args += "--dry-run" } else { $args += "--json" }
  Write-Host "== $seat ($($s.harness), $($s.model), $($s.effort))"
  & $band @args
  if ($LASTEXITCODE -ne 0) { throw "creating $seat failed" }
  if (-not $DryRun) {
    $grants = @(); foreach ($g in $deny) { $grants += @("--grant", "$g=off") }
    & $band agent access set --session $session @grants --chats own | Out-Null
    & $band agent access show --session $session | Select-String "send_as_owner|create_hosted|chat_access"
  }
}
& $band list
