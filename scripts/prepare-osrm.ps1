# Prepare a reproducible local OSRM graph without starting the service.
param(
    [switch]$RefreshMap,
    [ValidateSet('Catalonia', 'Peninsula')][string]$Region = 'Catalonia'
)

$ErrorActionPreference = 'Stop'
$repository = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$dataRoot = Join-Path $repository '.osrm-local'
$maps = Join-Path $dataRoot 'maps'
$graphs = Join-Path $dataRoot 'graphs'
$mapRecord = Join-Path $dataRoot 'map.json'
$sourceUrl = 'https://download.geofabrik.de/europe/spain/cataluna-latest.osm.pbf'
$bbox = '1.90,41.30,3.00,42.15' # west, south, east, north
$osrmImage = 'ghcr.io/project-osrm/osrm-backend:v6.0.0'
$clipImage = 'debian:bookworm-slim'
$memoryLimit = '2304m'
$cpuLimit = '4'
$mapName = 'cataluna'
$downloadLimit = 360000000
$minDisk = 4GB
$minDockerMemory = 3GB
$memoryMiB = 2304
$polygon = $null
$clipOptions = "-b=$bbox --complete-ways --hash-memory=1450"
if ($Region -eq 'Peninsula') {
    $sourceUrl = 'https://download.geofabrik.de/europe/spain/spain-latest.osm.pbf'
    $mapName = 'spain'
    $mapRecord = Join-Path $dataRoot 'map-peninsula.json'
    $bbox = '-9.65,35.95,4.00,44.30'
    $downloadLimit = 1800000000
    $minDisk = 25GB
    $minDockerMemory = 12GB
    $memoryMiB = 10240
    $memoryLimit = "${memoryMiB}m"
    $clipOptions = '-B=/data/peninsula.poly --complete-ways --hash-memory=1450'
    # Offshore boundary follows the mainland coast on the Mediterranean side,
    # leaving out the Balearics, Canaries and North African territories.
    $polygon = @'
mainland-spain
1
    -9.65 35.95
    -5.00 35.95
    -2.20 36.10
     0.40 37.50
     0.45 39.60
     1.20 40.50
     3.45 41.65
     4.00 42.40
     4.00 44.30
    -9.65 44.30
    -9.65 35.95
END
END
'@
}

function Invoke-Docker {
    & docker @args
    if ($LASTEXITCODE -ne 0) {
        throw "Docker command failed with exit code $LASTEXITCODE."
    }
}

$disk = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($repository))
if ($disk.AvailableFreeSpace -lt $minDisk) {
    throw "Reserve at least $($minDisk / 1GB) GiB of disk for $Region."
}
$dockerMemory = [long](Invoke-Docker info --format '{{.MemTotal}}')
if ($dockerMemory -lt $minDockerMemory) {
    throw ("$Region preparation budget: $($minDockerMemory / 1GB) GiB of Docker RAM. " +
        'The check stopped before downloading or processing the map.')
}

$available = Invoke-Docker run --rm --network none $clipImage `
    grep '^MemAvailable:' /proc/meminfo
if ($available -notmatch 'MemAvailable:\s+(\d+)') {
    throw 'Could not verify available memory in Docker.'
}
$availableMiB = [math]::Floor([double]$Matches[1] / 1024)
if ($availableMiB -lt $memoryMiB) {
    throw "Docker has only $availableMiB MiB available. Need $memoryMiB MiB."
}
Write-Output "Docker available memory: $availableMiB MiB."

Invoke-Docker pull $osrmImage
$imageDigest = Invoke-Docker image inspect `
    --format '{{index .RepoDigests 0}}' $osrmImage
$osrmVersion = Invoke-Docker run --rm --network none $imageDigest `
    osrm-routed --version
$clipImageDigest = Invoke-Docker image inspect `
    --format '{{index .RepoDigests 0}}' $clipImage

New-Item -ItemType Directory -Force -Path $maps, $graphs | Out-Null
if ($RefreshMap -or -not (Test-Path -LiteralPath $mapRecord)) {
    $download = Join-Path $maps ('map-' + [guid]::NewGuid().ToString('N') + '.part')
    try {
        Write-Output "Downloading the $Region extract from Geofabrik."
        & curl.exe --fail --location --silent --show-error `
            --max-filesize $downloadLimit --output $download $sourceUrl
        if ($LASTEXITCODE -ne 0) {
            throw "Map download failed with exit code $LASTEXITCODE."
        }
        $checksum = (Get-FileHash -LiteralPath $download -Algorithm SHA256).Hash
        $mapPath = Join-Path $maps ("$mapName-$checksum.osm.pbf")
        if (-not (Test-Path -LiteralPath $mapPath)) {
            Move-Item -LiteralPath $download -Destination $mapPath
        }
        [ordered]@{
            url = $sourceUrl
            downloaded_utc = [DateTime]::UtcNow.ToString('o')
            sha256 = $checksum.ToLowerInvariant()
            file = Split-Path -Leaf $mapPath
        } | ConvertTo-Json | Set-Content -LiteralPath $mapRecord -Encoding UTF8
    } finally {
        if (Test-Path -LiteralPath $download -PathType Leaf) {
            Remove-Item -LiteralPath $download
        }
    }
}

$map = Get-Content -LiteralPath $mapRecord -Raw -Encoding UTF8 |
    ConvertFrom-Json
if ($map.sha256 -notmatch '^[a-fA-F0-9]{64}$' -or
    $map.file -ne "$mapName-$($map.sha256).osm.pbf") {
    throw 'Invalid stored map inventory.'
}
$mapPath = Join-Path $maps $map.file
if ((Get-FileHash -LiteralPath $mapPath -Algorithm SHA256).Hash -ne $map.sha256) {
    throw 'The downloaded map does not match its stored SHA-256.'
}

$recipe = [ordered]@{
    map = $map
    bbox_west_south_east_north = $bbox
    clip_strategy = 'osmconvert --complete-ways --hash-memory=1450'
    clip_image = $clipImageDigest
    clip_package = 'osmctools=0.9-4'
    osrm_image = $imageDigest
    osrm_version = $osrmVersion
    profile = 'car.lua'
    algorithm = 'CH'
}
if ($polygon) {
    $recipe['clip_strategy'] = "osmconvert $clipOptions"
    $recipe['clip_polygon'] = $polygon -replace '`r', ''
}
$recipeJson = $recipe | ConvertTo-Json -Depth 4 -Compress
$recipeHash = [Security.Cryptography.SHA256]::Create()
try {
    $fingerprint = [BitConverter]::ToString(
        $recipeHash.ComputeHash([Text.Encoding]::UTF8.GetBytes($recipeJson))
    ).Replace('-', '').Substring(0, 16).ToLowerInvariant()
} finally {
    $recipeHash.Dispose()
}
$graphPath = Join-Path $graphs $fingerprint
$manifest = Join-Path $graphPath 'manifest.json'

if (-not (Test-Path -LiteralPath $manifest)) {
    $stagingName = 'prepare-' + [guid]::NewGuid().ToString('N')
    $staging = Join-Path $graphs $stagingName
    New-Item -ItemType Directory -Path $staging | Out-Null
    $dataMount = "type=bind,source=$staging,target=/data"
    $mapMount = "type=bind,source=$mapPath,target=/input.osm.pbf,readonly"
    $watch = [Diagnostics.Stopwatch]::StartNew()
    try {
        Write-Output "Clipping $Region ($bbox)."
        if ($polygon) {
            $polygon | Set-Content -LiteralPath (Join-Path $staging 'peninsula.poly') `
                -Encoding ASCII
        }
        $clipCommand = 'apt-get -qq update && ' +
            'apt-get -qq install -y --no-install-recommends osmctools=0.9-4 && ' +
            'dpkg-query -W osmctools && osmconvert /input.osm.pbf ' +
            "$clipOptions --out-pbf " +
            '-t=/data/clip-tmp -o=/data/experiment.osm.pbf'
        Invoke-Docker run --rm --memory $memoryLimit --cpus $cpuLimit `
            --mount $dataMount --mount $mapMount $clipImageDigest `
            sh -ec $clipCommand
        Write-Output 'Preparing the OSRM car graph.'
        Invoke-Docker run --rm --network none --memory $memoryLimit `
            --cpus $cpuLimit --mount $dataMount $imageDigest `
            osrm-extract -t $cpuLimit -p /opt/car.lua /data/experiment.osm.pbf
        Invoke-Docker run --rm --network none --memory $memoryLimit `
            --cpus $cpuLimit --mount $dataMount $imageDigest `
            osrm-contract -t $cpuLimit /data/experiment.osrm
        $watch.Stop()
        $recipe['prepared_utc'] = [DateTime]::UtcNow.ToString('o')
        $recipe['preparation_seconds'] = [math]::Round($watch.Elapsed.TotalSeconds, 1)
        $recipe['clipped_sha256'] = (Get-FileHash -Algorithm SHA256 `
            -LiteralPath (Join-Path $staging 'experiment.osm.pbf')).Hash.ToLowerInvariant()
        $recipe | ConvertTo-Json -Depth 4 |
            Set-Content -LiteralPath (Join-Path $staging 'manifest.json') -Encoding UTF8
        $graphRoot = (Resolve-Path -LiteralPath $graphs).Path
        $resolvedStaging = (Resolve-Path -LiteralPath $staging).Path
        if ((Split-Path -Parent $resolvedStaging) -ne $graphRoot -or
            $graphPath -ne (Join-Path $graphRoot $fingerprint) -or
            (Test-Path -LiteralPath $graphPath)) {
            throw 'Unexpected graph output path.'
        }
        Move-Item -LiteralPath $resolvedStaging -Destination $graphPath
    } finally {
        if (Test-Path -LiteralPath $staging) {
            $graphRoot = (Resolve-Path -LiteralPath $graphs).Path
            $resolved = (Resolve-Path -LiteralPath $staging).Path
            if ($resolved -ne (Join-Path $graphRoot $stagingName)) {
                throw 'Unexpected temporary graph path.'
            }
            Remove-Item -LiteralPath $resolved -Recurse -Force
        }
    }
}

$configName = if ($Region -eq 'Peninsula') { 'compose.peninsula.env' } else { 'compose.env' }
$config = Join-Path $dataRoot $configName
$settings = @("OSRM_GRAPH_DIR=./.osrm-local/graphs/$fingerprint")
if ($Region -eq 'Peninsula') {
    $settings += "OSRM_BOUNDS=[$bbox]", 'OSRM_TABLE_SIZE=300',
        'OSRM_TIMEOUT_S=30', 'OSRM_MAX_RESPONSE_BYTES=4194304',
        'OSRM_SERVICE_MEMORY=4g'
}
$settings | Set-Content -LiteralPath $config -Encoding ASCII
Write-Output "Graph prepared at $graphPath"
Write-Output "Map SHA-256: $($map.sha256)"
Write-Output "OSRM version: $osrmVersion"
Write-Output ('Start: docker compose --env-file .env ' +
    "--env-file .osrm-local/$configName -f docker-compose.yml " +
    '-f compose.osrm.yml up -d --build')
