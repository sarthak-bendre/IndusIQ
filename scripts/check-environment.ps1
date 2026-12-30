# Checks that this PC has what IndusIQ needs. Changes nothing.
# Run: powershell -ExecutionPolicy Bypass -File scripts\check-environment.ps1

$script:failed = $false

function Write-Check([string]$Name, [bool]$Ok, [string]$Detail) {
    if ($Ok) {
        Write-Host ("[ OK ] {0,-15} {1}" -f $Name, $Detail) -ForegroundColor Green
    } else {
        Write-Host ("[FAIL] {0,-15} {1}" -f $Name, $Detail) -ForegroundColor Red
        $script:failed = $true
    }
}

function Test-Tool([string]$Name, [string]$Command, [version]$Minimum) {
    if (-not (Get-Command $Command -ErrorAction SilentlyContinue)) {
        Write-Check $Name $false "not found on PATH; need $Minimum or newer"
        return
    }
    $text = (& $Command --version | Out-String)
    if ($text -match '(\d+\.\d+(\.\d+)?)') {
        $found = [version]$Matches[1]
        Write-Check $Name ($found -ge $Minimum) "$found (need $Minimum or newer)"
    } else {
        Write-Check $Name $false "could not read its version"
    }
}

Test-Tool 'Python' 'python' '3.12'
Test-Tool 'Node.js' 'node' '22.12'
Test-Tool 'npm' 'npm.cmd' '10.0'
Test-Tool 'Git' 'git' '2.40'
Test-Tool 'Docker' 'docker' '24.0'

$engine = $null
if (Get-Command docker -ErrorAction SilentlyContinue) {
    # cmd hides Docker's error text; PowerShell 5.1 would print it as a script error.
    $engine = cmd /c "docker version --format {{.Server.Version}} 2>nul"
}
if ($engine) {
    Write-Check 'Docker engine' $true "$engine is running"
} else {
    Write-Check 'Docker engine' $false 'not running; start Docker Desktop and wait until it is ready'
}

# The port comes from .env when that file exists.
$port = 1521
$envFile = Join-Path $PSScriptRoot '..\.env'
if (Test-Path $envFile) {
    $line = Select-String -Path $envFile -Pattern '^ORACLE_PORT=(\d+)' | Select-Object -First 1
    if ($line) { $port = [int]$line.Matches[0].Groups[1].Value }
}
$ours = $null
if ($engine) { $ours = cmd /c "docker ps --quiet --filter name=^indusiq-oracle$ 2>nul" }
if ($ours) {
    Write-Check 'Oracle port' $true "$port is used by indusiq-oracle"
} else {
    $busy = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
    if ($busy) {
        Write-Check 'Oracle port' $false "$port is taken; change ORACLE_PORT in .env and the port in DB_DSN in backend\.env"
    } else {
        Write-Check 'Oracle port' $true "$port is free"
    }
}

if ($script:failed) { exit 1 }
Write-Host 'Everything needed is installed.'
exit 0
