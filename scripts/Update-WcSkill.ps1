<#
.SYNOPSIS
  Refresh the skill after a WeaponCore or CoreParts update.
.DESCRIPTION
  1. Clones or fast-forwards WeaponCore, CoreParts and the Workshop fork (check_wc_sync.py --fetch).
  2. Rebuilds the field cache and the generated references (build_wc_cache.py).
  3. Runs the CoreParts audit on the upstream template as a smoke test.
  4. Checks SKILL.md stays under about 5,000 tokens.
  Then recheck references/quirks.md against the commits check_wc_sync.py listed, and bump VERSIONING.md.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts/Update-WcSkill.ps1
#>
[CmdletBinding()]
param(
    [string]$WeaponCore,
    [string]$CoreParts
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = if (Get-Command uv -ErrorAction SilentlyContinue) { @('uv', 'run', '--no-project', 'python') } else { @('python') }
$srcArgs = @()
if ($WeaponCore) { $srcArgs += @('--weaponcore', $WeaponCore) }
if ($CoreParts) { $srcArgs += @('--coreparts', $CoreParts) }

function Invoke-Py([string[]]$ScriptArgs) {
    $exe = $py[0]
    $rest = @($py | Select-Object -Skip 1) + $ScriptArgs
    & $exe @rest
    return $LASTEXITCODE
}

Push-Location $root
try {
    Write-Host '== Sync check (fetches upstream)'
    $drift = Invoke-Py (@('scripts/check_wc_sync.py', '--fetch') + $srcArgs)

    Write-Host '== Rebuild cache and references'
    $build = Invoke-Py (@('scripts/build_wc_cache.py') + $srcArgs)
    if ($build -ne 0) { throw "build_wc_cache.py failed ($build)" }

    Write-Host '== Audit smoke test on the CoreParts template'
    $cpRoot = if ($CoreParts) { $CoreParts } elseif ($env:COREPARTS_SRC) { $env:COREPARTS_SRC } else { Join-Path $HOME '.se-dev/weaponcore/CoreParts' }
    $null = Invoke-Py (@('scripts/audit_coreparts.py', '--path', (Join-Path $cpRoot 'Data/Scripts/CoreParts'), '--min', 'WARN') + $(if ($WeaponCore) { @('--weaponcore', $WeaponCore) } else { @() }))

    Write-Host '== SKILL.md size'
    $chars = (Get-Content -Raw -Encoding UTF8 'SKILL.md').Length
    $tokens = [math]::Round($chars / 4)
    if ($tokens -gt 5000) { Write-Warning "SKILL.md is about $tokens tokens; harnesses truncate past 5,000. Move detail to references/." }
    else { Write-Host "SKILL.md is about $tokens tokens." }

    if ($drift -ne 0) {
        Write-Host ''
        Write-Host 'Upstream moved. Next: read the commits listed above, recheck references/quirks.md (line numbers and fixed/unfixed state), update VERSIONING.md, commit.'
    }
}
finally {
    Pop-Location
}
