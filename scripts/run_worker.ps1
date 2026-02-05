$envFile = ".env"
if (Test-Path $envFile) {
    Get-Content $envFile | ForEach-Object {
        $line = $_.Trim()
        if ($line -eq "" -or $line.StartsWith("#")) { return }
        $parts = $line.Split("=", 2)
        if ($parts.Length -eq 2) {
            $name = $parts[0].Trim()
            $value = $parts[1].Trim()
            if ($name -ne "") {
                Set-Item -Path "Env:$name" -Value $value
            }
        }
    }
}

$provider = $env:AIES_PROVIDER
if (-not $provider) { $provider = "mock" }
$interval = $env:AIES_INTERVAL_SECONDS
if (-not $interval) { $interval = "300" }

python -m app.cli run-loop --interval $interval --provider $provider
