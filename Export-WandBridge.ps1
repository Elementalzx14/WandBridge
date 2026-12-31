# Run in 64-bit Windows PowerShell only if authorized to use this component.
$ErrorActionPreference = 'Stop'
if (-not [Environment]::Is64BitProcess) { throw 'Use 64-bit PowerShell.' }
$source = Join-Path $env:SystemRoot 'System32\version.dll'
$hash = 'cea99f212af557a9613150c5509631403ed0f05f5d9a06ac42039bd59b40e39a'
$signature = Get-AuthenticodeSignature -FilePath $source
if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation,' -or (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash -ne $hash) {
    throw 'This Windows file is not the verified build. Nothing was copied.'
}
$folder = Join-Path $PSScriptRoot 'WandBridge'
[System.IO.Directory]::CreateDirectory($folder) | Out-Null
$dest = Join-Path $folder 'version.dll'
if (-not (Test-Path -LiteralPath $dest)) { [System.IO.File]::Copy($source,$dest,$false) }
if ((Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash -ne $hash) { throw 'A different file exists. Nothing was overwritten.' }
Write-Output "Transfer $folder to Downloads on your Steam Deck."
