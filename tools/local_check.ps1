param(
    [string]$UsageUrl = "https://www.odido.nl/my",
    [switch]$SaveHtml,
    [switch]$Browser
)

$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

$codexPython = Join-Path $env:USERPROFILE ".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
$pythonExe = $null

if (Test-Path -LiteralPath $codexPython) {
    $pythonExe = $codexPython
} else {
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCommand -and $pythonCommand.Source -notlike "*\Microsoft\WindowsApps\*") {
        $pythonExe = $pythonCommand.Source
    }
}

if (-not $pythonExe) {
    Write-Error "Geen werkende Python-installatie gevonden. Installeer Python 3.11 of nieuwer vanaf https://www.python.org/downloads/windows/ en vink 'Add Python to PATH' aan."
    exit 1
}

$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $venvPython)) {
    Write-Host "Virtuele Python-omgeving aanmaken..."
    & $pythonExe -m venv (Join-Path $projectRoot ".venv")
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "Lokale afhankelijkheden controleren..."
& $venvPython -m pip install -r (Join-Path $projectRoot "requirements-local.txt")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$checkerArgs = @(
    (Join-Path $projectRoot "tools\local_check.py"),
    "--usage-url",
    $UsageUrl
)
if ($SaveHtml) {
    $checkerArgs += "--save-html"
}
if ($Browser) {
    $checkerArgs += "--browser"
}

& $venvPython @checkerArgs
exit $LASTEXITCODE
