# Stage only the CPU CLI, its DLLs and license, outside the Electron ASAR.
$ErrorActionPreference='Stop'
$cache=Join-Path (Split-Path -Parent $PSScriptRoot) '.cache'
$destination=Join-Path $PSScriptRoot 'resources\whisper.cpp\win32-x64'
New-Item -ItemType Directory -Path $cache -Force | Out-Null

function Get-VerifiedWhisperResource([string]$Name,[string]$Url,[string]$Hash) {
    $path=Join-Path $cache $Name
    if (!(Test-Path -LiteralPath $path)) {
        Invoke-WebRequest -Uri $Url -OutFile $path -TimeoutSec 120
    }
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $Hash) {
        throw "SHA-256 mismatch: $path"
    }
    return $path
}
$zip=Get-VerifiedWhisperResource 'whisper-b5907-win-x64.zip' 'https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip' 'ecca07b277d943e9b9f4712856a144b857271a6b333104e511e1988e80db582b'
$license=Get-VerifiedWhisperResource 'whisper-b5907-LICENSE' 'https://raw.githubusercontent.com/ggml-org/whisper.cpp/b5907/LICENSE' '94f29bbed6a22c35b992c5c6ebf0e7c92f13b836b90f36f461c9cf2f0f1d010d'
New-Item -ItemType Directory -Path $destination -Force | Out-Null
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive=[System.IO.Compression.ZipFile]::OpenRead($zip)
try {
    foreach ($entry in $archive.Entries) {
        if ($entry.FullName -match '^Release/(whisper-cli\.exe|whisper\.dll|ggml(?:-[a-z0-9-]+)?\.dll)$') {
            [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry,(Join-Path $destination $entry.Name),$true)
        }
    }
} finally {
    $archive.Dispose()
}
Copy-Item -LiteralPath $license -Destination (Join-Path $destination 'LICENSE.txt')
Write-Output "whisper.cpp b5907 ready in $destination"
