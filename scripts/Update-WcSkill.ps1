<#
.SYNOPSIS
  Refresh the skill after a WeaponCore or CoreParts update.
.DESCRIPTION
  1. Clones or fast-forwards WeaponCore, CoreParts, the WeaponCore wiki and the Workshop fork (check_wc_sync.py --fetch).
  2. Rebuilds the field cache and the generated references (build_wc_cache.py); its [DOCS] lines name the
     CoreParts comments and wiki pages that changed.
  3. Runs the CoreParts audit on the upstream template as a smoke test.
  4. Runs the unit tests and tools/check_skill.py (size budgets, paths, section references); fails on any breach.
  Then recheck references/quirks.md against the commits check_wc_sync.py listed, recheck the
  references/docs-vs-source.md rows the [DOCS] lines name, and bump VERSIONING.md.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts/Update-WcSkill.ps1
#>
[CmdletBinding()]
param(
    [string]$WeaponCore,
    [string]$CoreParts,
    [string]$Wiki
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = if (Get-Command uv -ErrorAction SilentlyContinue) { @('uv', 'run', '--no-project', 'python') } else { @('python') }
$srcArgs = @()
if ($WeaponCore) { $srcArgs += @('--weaponcore', $WeaponCore) }
if ($CoreParts) { $srcArgs += @('--coreparts', $CoreParts) }
if ($Wiki) { $srcArgs += @('--wiki', $Wiki) }

function Invoke-Py([string[]]$ScriptArgs) {
    $exe = $py[0]
    $rest = @($py | Select-Object -Skip 1) + $ScriptArgs
    & $exe @rest | Out-Host  # print, so the function returns only the exit code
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

    Write-Host '== Unit tests'
    $tests = Invoke-Py @('-m', 'unittest', 'discover', 'tests')
    if ($tests -ne 0) { throw "unit tests failed ($tests)" }

    Write-Host '== Skill check (sizes, paths, section references)'
    $check = Invoke-Py @('tools/check_skill.py', '--sizes')
    if ($check -ne 0) { throw "tools/check_skill.py found problems ($check); split or fix the files it names" }

    if ($drift -ne 0) {
        Write-Host ''
        Write-Host 'Upstream moved. Next: read the commits listed above, recheck references/quirks.md (line numbers and fixed/unfixed state) and the docs-vs-source rows named by [DOCS] lines, update VERSIONING.md, commit.'
    }
}
finally {
    Pop-Location
}
