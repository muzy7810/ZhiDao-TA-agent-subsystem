param([ValidateSet('Start','Import','Status','Stop')][string]$Mode = 'Start')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Docker is missing. Install and start Docker Desktop (Linux containers), then retry.'
}
docker info --format '{{.ServerVersion}}' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop and wait for its engine to be ready.' }
if (-not (Test-Path -LiteralPath '.env.prod')) { throw 'Create .env.prod from .env.prod.example and fill its secrets first.' }
$configuration = @{}
Get-Content -LiteralPath '.env.prod' | ForEach-Object {
    if ($_ -match '^([A-Z_]+)=(.*)$') { $configuration[$Matches[1]] = $Matches[2].Trim().Trim([char]34).Trim([char]39) }
}
if ($configuration['APP_ENV_FILE'] -ne '.env.prod') { throw 'Set APP_ENV_FILE=.env.prod in .env.prod.' }
if ($configuration['SECRET_KEY'].Length -lt 32 -or $configuration['SECRET_KEY'] -match '^REPLACE_') { throw 'Set a random SECRET_KEY of at least 32 characters.' }
if ($configuration['POSTGRES_PASSWORD'].Length -lt 16 -or $configuration['POSTGRES_PASSWORD'] -match '^REPLACE_') { throw 'Set a random URL-safe POSTGRES_PASSWORD of at least 16 characters.' }
$compose = @('compose','-p','zhidao-prod','-f','docker-compose.yml','-f','docker-compose.prod.yml','--env-file','.env.prod')
function Invoke-Compose {
    param([string[]]$Arguments)
    & docker @compose @Arguments
    if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; see output above. Existing volumes are preserved.' }
}
Invoke-Compose -Arguments @('config','--quiet')
switch ($Mode) {
    'Start' { Invoke-Compose -Arguments @('up','-d','--build','--wait') }
    'Import' {
        if (-not (Test-Path -LiteralPath '.local-transfer/preview.db')) { throw 'No preview backup exists in .local-transfer.' }
        Invoke-Compose -Arguments @('up','-d','--wait','db')
        Invoke-Compose -Arguments @('build','api')
        $transferPath = (Join-Path $PSScriptRoot '.local-transfer').Replace('\','/')
        Invoke-Compose -Arguments @('run','--rm','--no-deps','--volume',"${transferPath}:/transfer:ro",'api','python','scripts/import_preview.py','--source','/transfer/preview.db','--archives','/transfer/archives')
        Invoke-Compose -Arguments @('up','-d','--build','--wait')
    }
    'Status' { Invoke-Compose -Arguments @('ps') }
    'Stop' { Invoke-Compose -Arguments @('stop') }
}
if ($Mode -in @('Start','Import')) {
    Write-Host 'Ready: http://localhost/ (default port 80). Other PCs use this server IP.'
}
