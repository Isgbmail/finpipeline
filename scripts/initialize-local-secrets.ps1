$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$envPath = Join-Path $root ".env"
$examplePath = Join-Path $root ".env.example"

if (-not (Test-Path -LiteralPath $envPath)) {
    Copy-Item -LiteralPath $examplePath -Destination $envPath
}

$lines = @(Get-Content -LiteralPath $envPath)
$values = @{}
foreach ($line in $lines) {
    if ($line -match '^\s*([^#=\s]+)\s*=\s*(.*)$') {
        $values[$Matches[1]] = $Matches[2].Trim().Trim('"', "'")
    }
}

function New-UrlSafeSecret {
    param([int]$ByteCount = 48)

    $bytes = New-Object byte[] $ByteCount
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $generator.GetBytes($bytes)
    }
    finally {
        $generator.Dispose()
    }

    return [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
}

function New-FernetKey {
    $bytes = New-Object byte[] 32
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $generator.GetBytes($bytes)
    }
    finally {
        $generator.Dispose()
    }

    return [Convert]::ToBase64String($bytes).Replace('+', '-').Replace('/', '_')
}

$defaults = [ordered]@{
    POSTGRES_USER = "fin"
    POSTGRES_DB = "warehouse"
    POSTGRES_PORT = "5433"
    DASHBOARD_DB_USER = "dashboard_reader"
    S3_ENDPOINT = "localhost:9000"
    KAFKA_BOOTSTRAP_SERVERS = "localhost:9094"
    KAFKA_TOPIC = "prices.raw"
    KAFKA_SILVER_TOPIC = "prices.silver"
    KAFKA_GOLD_TOPIC = "prices.gold"
    AIRFLOW_UID = "50000"
    _AIRFLOW_WWW_USER_USERNAME = "admin"
}

$generated = @{
    POSTGRES_PASSWORD = { New-UrlSafeSecret }
    DASHBOARD_DB_PASSWORD = { New-UrlSafeSecret }
    S3_USER = { New-UrlSafeSecret -ByteCount 18 }
    S3_PASSWORD = { New-UrlSafeSecret }
    AIRFLOW_DB_PASSWORD = { New-UrlSafeSecret }
    FERNET_KEY = { New-FernetKey }
    AIRFLOW_JWT_SECRET = { New-UrlSafeSecret }
    _AIRFLOW_WWW_USER_PASSWORD = { New-UrlSafeSecret }
}

$requiredKeys = @($defaults.Keys) + @($generated.Keys)
$updated = @{}
foreach ($key in $requiredKeys) {
    $current = [string]$values[$key]
    if ([string]::IsNullOrWhiteSpace($current) -or $current -in @("airflow", "rustfsadmin", "change_me_please", "password", "postgres", "admin", "123456", "123456789")) {
        if ($generated.ContainsKey($key)) {
            $values[$key] = & ($generated[$key])
        }
        elseif ($defaults.Contains($key)) {
            $values[$key] = $defaults[$key]
        }
        $updated[$key] = $values[$key]
    }
}

$written = @{}
$result = foreach ($line in $lines) {
    if ($line -match '^\s*([^#=\s]+)\s*=') {
        $key = $Matches[1]
        if ($updated.ContainsKey($key)) {
            $written[$key] = $true
            "$key=$($updated[$key])"
            continue
        }
    }
    $line
}

foreach ($key in $updated.Keys) {
    if (-not $written.ContainsKey($key)) {
        $result += "$key=$($updated[$key])"
    }
}

$utf8WithoutBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllLines($envPath, [string[]]$result, $utf8WithoutBom)
Write-Output "Local configuration prepared in .env. Secret values were not displayed."
