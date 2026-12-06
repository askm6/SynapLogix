# Prepare or adopt an OSRM graph and validate it in isolation.
param(
    [switch]$RefreshMap,
    [ValidateSet('Catalonia', 'Peninsula')][string]$Region = 'Catalonia',
    [string]$GraphPath,
    [ValidateRange(0, 2147483647)][int]$ServiceMemoryMiB = 0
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

if ($GraphPath -and $RefreshMap) {
    throw '-GraphPath and -RefreshMap are mutually exclusive.'
}
if ($ServiceMemoryMiB -eq 0) {
    $ServiceMemoryMiB = if ($Region -eq 'Peninsula') { 4096 } else { 1536 }
}
$memoryLimit = "${memoryMiB}m"
$serviceLimit = "${ServiceMemoryMiB}m"
$mmap = ($Region -eq 'Peninsula').ToString().ToLowerInvariant()
$tableSize = if ($Region -eq 'Peninsula') { 300 } else { 25 }
$configName = if ($Region -eq 'Peninsula') { 'compose.peninsula.env' } else { 'compose.env' }

function Invoke-Docker {
    & docker @args
    if ($LASTEXITCODE -ne 0) {
        throw "Docker command failed with exit code $LASTEXITCODE."
    }
}

function Show-ContainerLogs([string]$name) {
    # Native stderr is also used for diagnostics, including expected failures.
    $ErrorActionPreference = 'Continue'
    docker logs --tail 20 $name 2>&1 | ForEach-Object { Write-Host "$_" }
}


function Format-GiB([long]$bytes) {
    return ('{0:F2} GiB' -f ($bytes / 1GB))
}

function Get-DockerAvailableMemory {
    $probe = if (docker image ls -q $clipImage) { $clipImage } else { $osrmImage }
    if (-not (docker image ls -q $probe)) { return $null }
    $line = Invoke-Docker run --rm --pull never --network none `
        --memory 64m --memory-swap 64m --entrypoint grep $probe `
        '^MemAvailable:' /proc/meminfo
    if ($line -notmatch 'MemAvailable:\s+(\d+)') {
        throw 'Could not verify available memory in Docker.'
    }
    return [long]$Matches[1] * 1KB
}

function Get-OsrmImage {
    if (-not (docker image ls -q $osrmImage)) {
        throw "Install the expected OSRM image first: docker pull $osrmImage"
    }
    $details = Invoke-Docker image inspect $osrmImage | ConvertFrom-Json
    $digest = $details.RepoDigests | Where-Object {
        $_ -cmatch '^ghcr\.io/project-osrm/osrm-backend@sha256:[a-f0-9]{64}$'
    } | Select-Object -First 1
    if (-not $digest) { throw "The local image $osrmImage has no published digest." }
    return @{
        Digest = $digest
        Version = (Invoke-Docker run --rm --pull never --network none `
            --memory 64m --memory-swap 64m $digest osrm-routed --version)
        Platform = "$($details.Os)/$($details.Architecture)"
    }
}

function Get-GraphInventory([string]$directory) {
    foreach ($file in (Get-ChildItem -LiteralPath $directory -Force | Sort-Object Name)) {
        if ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "Graph directory contains a link: $($file.Name)"
        }
        if ($file.Name -cmatch '^experiment\.osrm(?:\.[a-zA-Z0-9_]+)*$') {
            if ($file.PSIsContainer) { throw "Invalid graph file: $($file.Name)" }
            $hash = Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256
            [ordered]@{
                name = $file.Name
                bytes = $file.Length
                sha256 = $hash.Hash.ToLowerInvariant()
            }
        }
    }
}

function Assert-GraphManifest([string]$directory, $engine) {
    $manifestFile = Get-Item -LiteralPath (Join-Path $directory 'manifest.json')
    if ($manifestFile.PSIsContainer -or
        ($manifestFile.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Invalid graph manifest.'
    }
    $candidate = Get-Content -LiteralPath $manifestFile.FullName -Raw -Encoding UTF8 |
        ConvertFrom-Json
    if ($candidate.manifest_version -ne 1 -or $candidate.region -cne $Region -or
        $candidate.bbox_west_south_east_north -cne $bbox -or
        [string]$candidate.clip_polygon -cne ([string]$polygon -replace "\r", '') -or
        $candidate.algorithm -cne 'CH' -or $candidate.profile -cne 'car.lua' -or
        $candidate.osrm_version -cne $engine.Version -or
        $candidate.osrm_image -cne $engine.Digest -or
        $candidate.platform -cne $engine.Platform) {
        throw 'Graph manifest is incompatible with the selected region, recipe or OSRM image.'
    }
    if ($candidate.map.url -cne $sourceUrl -or
        $candidate.map.sha256 -notmatch '^[a-fA-F0-9]{64}$' -or
        $candidate.clipped_sha256 -notmatch '^[a-fA-F0-9]{64}$') {
        throw 'Graph manifest lacks the expected map source or checksums.'
    }
    $actual = @(Get-GraphInventory $directory)
    if (!$actual.Count -or $actual.Count -ne @($candidate.graph_files).Count) {
        throw 'Graph integrity check failed: file inventory differs from the manifest.'
    }
    $recorded = @{}
    foreach ($entry in $candidate.graph_files) {
        if ($entry.name -cnotmatch '^experiment\.osrm(?:\.[a-zA-Z0-9_]+)*$' -or
            $recorded.ContainsKey($entry.name)) {
            throw 'Invalid graph manifest file inventory.'
        }
        $recorded[$entry.name] = $entry
    }
    foreach ($entry in $actual) {
        $expected = $recorded[$entry.name]
        if (!$expected -or $entry.bytes -ne $expected.bytes -or
            $entry.sha256 -ine $expected.sha256) {
            throw "Graph integrity check failed: $($entry.name)"
        }
    }
    return $candidate
}

function Test-GraphService([string]$directory, $engine) {
    $available = Get-DockerAvailableMemory
    Write-Host "Docker memory available for service check: $(Format-GiB $available)."
    if ($available -lt ($ServiceMemoryMiB * 1MB)) {
        throw 'Insufficient Docker memory for the chosen service-check budget.'
    }
    $name = 'synap-osrm-check-' + [guid]::NewGuid().ToString('N')
    $mount = "type=bind,source=$directory,target=/data,readonly"
    $created = $false
    try {
        Invoke-Docker create --pull never --name $name --memory $serviceLimit `
            --memory-swap $serviceLimit --cpus $cpuLimit --mount $mount `
            -p '127.0.0.1::5000' $engine.Digest osrm-routed --algorithm ch `
            --threads $cpuLimit "--mmap=$mmap" --max-table-size $tableSize `
            /data/experiment.osrm | Out-Null
        $created = $true
        Invoke-Docker start $name | Out-Null
        $binding = Invoke-Docker port $name 5000/tcp
        if ($binding -notmatch '^127\.0\.0\.1:(\d+)$') {
            throw 'Could not verify the isolated OSRM listener.'
        }
        $base = "http://127.0.0.1:$($Matches[1])"
        $points = '2.4447000,41.5381000;2.4479970,41.5406730'
        $deadline = [DateTime]::UtcNow.AddSeconds(60)
        do {
            if ((Invoke-Docker inspect --format '{{.State.Running}}' $name) -ne 'true') {
                throw 'Candidate OSRM stopped before it could serve a matrix.'
            }
            try {
                $table = Invoke-RestMethod -Uri "$base/table/v1/driving/${points}?annotations=distance" -TimeoutSec 5
                break
            } catch {
                if ([DateTime]::UtcNow -ge $deadline) {
                    throw 'Candidate OSRM did not serve a table within the startup budget.'
                }
                Start-Sleep -Seconds 1
            }
        } while ($true)
        if ($table.code -ne 'Ok' -or @($table.distances).Count -ne 2 -or
            @($table.distances[0]).Count -ne 2 -or
            @($table.distances[1]).Count -ne 2 -or
            $table.distances[0][1] -le 0 -or $table.distances[1][0] -le 0) {
            throw 'Candidate did not return both directed road distances.'
        }
        $route = Invoke-RestMethod -Uri (
            "$base/route/v1/driving/${points}?steps=true&geometries=polyline6&overview=false"
        ) -TimeoutSec 10
        if ($route.code -ne 'Ok' -or @($route.routes).Count -lt 1 -or
            @($route.routes[0].legs).Count -ne 1 -or
            -not $route.routes[0].legs[0].steps[0].geometry) {
            throw 'Candidate did not return route geometry.'
        }
        Write-Host 'Candidate loaded and answered /table and /route. Coverage and GEN0003 remain unverified.'
    } catch {
        if ($created) { Show-ContainerLogs $name }
        throw
    } finally {
        if ($created) { Invoke-Docker rm -f $name | Out-Null }
    }
}

function Write-GraphSelection([string]$directory, $engine, $candidate) {
    $config = Join-Path $dataRoot $configName
    $settings = @(
        "OSRM_GRAPH_DIR=./.osrm-local/graphs/$(Split-Path -Leaf $directory)"
        "OSRM_IMAGE=$($engine.Digest)"
        "OSRM_SERVICE_MEMORY=$serviceLimit"
        "OSRM_MMAP=$mmap"
    )
    if ($Region -eq 'Peninsula') {
        $settings += "OSRM_BOUNDS=[$bbox]", "OSRM_TABLE_SIZE=$tableSize",
            'OSRM_TIMEOUT_S=30', 'OSRM_MAX_RESPONSE_BYTES=4194304'
    }
    $temp = Join-Path $dataRoot ("$configName." + [guid]::NewGuid() + '.tmp')
    try {
        [IO.File]::WriteAllLines($temp, [string[]]$settings, [Text.Encoding]::ASCII)
        if (Test-Path -LiteralPath $config) {
            [IO.File]::Replace($temp, $config, [NullString]::Value)
        } else {
            [IO.File]::Move($temp, $config)
        }
    } finally {
        if (Test-Path -LiteralPath $temp -PathType Leaf) {
            Remove-Item -LiteralPath $temp
        }
    }
    Write-Output "Graph selected in $config. Running services were not changed."
    Write-Output "Source map SHA-256: $($candidate.map.sha256)"
    Write-Output 'SHA-256 verifies integrity, not trust in the source.'
    Write-Output ('Start: docker compose --env-file .env ' +
        "--env-file .osrm-local/$configName -f docker-compose.yml " +
        '-f compose.osrm.yml up -d --build')
}


function Invoke-GraphStage([string]$stage, [DateTime]$deadline, [string[]]$dockerArgs) {
    if ([DateTime]::UtcNow -ge $deadline) {
        throw "The preparation deadline expired before $stage."
    }
    $name = 'synap-osrm-prepare-' + [guid]::NewGuid().ToString('N')
    $created = $false
    try {
        Invoke-Docker create --name $name --pull never --memory $memoryLimit `
            --memory-swap $memoryLimit --cpus $cpuLimit @dockerArgs | Out-Null
        $created = $true
        Invoke-Docker start $name | Out-Null
        do {
            $state = Invoke-Docker inspect --format '{{.State.Status}} {{.State.ExitCode}} {{.State.OOMKilled}}' $name
            if ($state -eq 'exited 0 false') { break }
            if ($state -ne 'running 0 false' -or [DateTime]::UtcNow -ge $deadline -or
                ([IO.DriveInfo]::new($diskRoot)).AvailableFreeSpace -lt 2GB) {
                throw "$stage failed or exceeded its time, memory or disk budget ($state)."
            }
            Start-Sleep -Seconds 2
        } while ($true)
    } finally {
        if ($created) {
            try { Show-ContainerLogs $name }
            finally { Invoke-Docker rm -f $name | Out-Null }
        }
    }
}


$diskRoot = [IO.Path]::GetPathRoot($repository)
$disk = [IO.DriveInfo]::new($diskRoot)
$dockerMemory = [long](Invoke-Docker info --format '{{.MemTotal}}')
$available = Get-DockerAvailableMemory
Write-Host "Region: $Region. Map: $sourceUrl. Bounds: $bbox. Profile: car.lua (CH)."
Write-Host "Free workspace disk: $(Format-GiB $disk.AvailableFreeSpace). Docker RAM total: $(Format-GiB $dockerMemory)."
if ($null -ne $available) {
    Write-Host "Docker memory currently available: $(Format-GiB $available)."
} else {
    Write-Host 'Docker available memory: unknown until a probe image is installed.'
}
Write-Host "Service check budget: $ServiceMemoryMiB MiB, no swap, $cpuLimit CPUs."

if ($GraphPath) {
    $directory = Get-Item -LiteralPath $GraphPath
    $graphRoot = Get-Item -LiteralPath $graphs
    if (!$directory.PSIsContainer -or
        ($directory.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        ($graphRoot.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        $directory.Parent.FullName -ne $graphRoot.FullName -or
        $directory.Name -cnotmatch '^[a-zA-Z0-9_-]+$') {
        throw 'Copy the graph into an ordinary direct subdirectory of .osrm-local/graphs first.'
    }
    $engine = Get-OsrmImage
    $candidate = Assert-GraphManifest $directory.FullName $engine
    Test-GraphService $directory.FullName $engine
    Write-GraphSelection $directory.FullName $engine $candidate
    return
}

Write-Host "Recommended preparation budget: $(Format-GiB $minDockerMemory) Docker RAM and $(Format-GiB $minDisk) free disk."
Write-Host "Preparation limits: $memoryMiB MiB, no swap, $cpuLimit CPUs and 120 minutes for graph processing. PBF download ceiling: $downloadLimit bytes."
if ($disk.AvailableFreeSpace -lt $minDisk -or $dockerMemory -lt $minDockerMemory -or
    ($null -ne $available -and $available -lt ($memoryMiB * 1MB))) {
    throw ('This machine does not meet the recommended preparation budget. ' +
        'No map was downloaded or processed. Prepare on another authorised ' +
        "machine, then use -Region $Region -GraphPath with the transferred graph.")
}
if (($ServiceMemoryMiB * 1MB) -gt $dockerMemory) {
    throw 'The selected service-check memory exceeds Docker total memory.'
}
if (-not (docker image ls -q $clipImage)) {
    Invoke-Docker pull $clipImage | Out-Host
}
if ($null -eq $available) {
    $available = Get-DockerAvailableMemory
    Write-Host "Docker memory currently available: $(Format-GiB $available)."
    if ($available -lt ($memoryMiB * 1MB)) {
        throw 'Available Docker memory does not meet the preparation budget. Use a transferred graph with -GraphPath.'
    }
}
if (-not (docker image ls -q $osrmImage)) {
    Invoke-Docker pull $osrmImage | Out-Host
}
$engine = Get-OsrmImage
$clipImageDigest = Invoke-Docker image inspect `
    --format '{{index .RepoDigests 0}}' $clipImage


New-Item -ItemType Directory -Force -Path $maps, $graphs | Out-Null
if ($RefreshMap -or -not (Test-Path -LiteralPath $mapRecord)) {
    $download = Join-Path $maps ('map-' + [guid]::NewGuid().ToString('N') + '.part')
    try {
        Write-Output "Downloading the $Region extract from Geofabrik."
        & curl.exe --fail --location --silent --show-error `
            --max-filesize $downloadLimit --max-time 1800 --output $download $sourceUrl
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
    manifest_version = 1
    region = $Region
    map = $map
    bbox_west_south_east_north = $bbox
    clip_strategy = 'osmconvert --complete-ways --hash-memory=1450'
    clip_image = $clipImageDigest
    clip_package = 'osmctools=0.9-4'
    osrm_image = $engine.Digest
    osrm_version = $engine.Version
    platform = $engine.Platform
    profile = 'car.lua'
    algorithm = 'CH'
}
if ($polygon) {
    $recipe['clip_strategy'] = "osmconvert $clipOptions"
    $recipe['clip_polygon'] = $polygon -replace '\r', ''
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

if (Test-Path -LiteralPath $graphPath) {
    $existing = Get-Item -LiteralPath $graphPath
    if (!$existing.PSIsContainer -or
        ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Invalid cached graph directory.'
    }
    $candidate = Assert-GraphManifest $graphPath $engine
    Test-GraphService $graphPath $engine
} else {
    $stagingName = 'prepare-' + [guid]::NewGuid().ToString('N')
    $staging = Join-Path $graphs $stagingName
    New-Item -ItemType Directory -Path $staging | Out-Null
    $dataMount = "type=bind,source=$staging,target=/data"
    $mapMount = "type=bind,source=$mapPath,target=/input.osm.pbf,readonly"
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $deadline = [DateTime]::UtcNow.AddMinutes(120)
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
        Invoke-GraphStage 'Map clipping' $deadline @(
            '--mount', $dataMount, '--mount', $mapMount, $clipImageDigest,
            'sh', '-ec', $clipCommand
        )
        Write-Output 'Preparing the OSRM car graph.'
        Invoke-GraphStage 'OSRM extraction' $deadline @(
            '--network', 'none', '--mount', $dataMount, $engine.Digest,
            'osrm-extract', '-t', $cpuLimit, '-p', '/opt/car.lua',
            '/data/experiment.osm.pbf'
        )
        Invoke-GraphStage 'OSRM contraction' $deadline @(
            '--network', 'none', '--mount', $dataMount, $engine.Digest,
            'osrm-contract', '-t', $cpuLimit, '/data/experiment.osrm'
        )
        $watch.Stop()
        $recipe['prepared_utc'] = [DateTime]::UtcNow.ToString('o')
        $recipe['preparation_seconds'] = [math]::Round($watch.Elapsed.TotalSeconds, 1)
        $recipe['clipped_sha256'] = (Get-FileHash -Algorithm SHA256 `
            -LiteralPath (Join-Path $staging 'experiment.osm.pbf')).Hash.ToLowerInvariant()
        $recipe['graph_files'] = @(Get-GraphInventory $staging)
        $recipe | ConvertTo-Json -Depth 6 |
            Set-Content -LiteralPath (Join-Path $staging 'manifest.json') -Encoding UTF8
        $candidate = Assert-GraphManifest $staging $engine
        Test-GraphService $staging $engine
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

Write-GraphSelection $graphPath $engine $candidate
