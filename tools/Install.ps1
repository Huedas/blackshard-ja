param([switch]$Restore)
$ErrorActionPreference = 'Stop'
$old = 'BFDD9FB7B0D55BC73C26B1BD0B29AD3985BE7AEC611B8D101626B7A2CFE43CA6'
$new = '@@PATCH_SHA256@@'
$folder = (Read-Host 'Enter the full Paks directory').Trim().Trim('"')
$pak = Join-Path $folder 'BLACKSHARD-Windows.pak'
$backup = "$pak.original.bak"
$tmp = "$pak.jp.tmp"
$rollback = "$pak.jp.rollback"
function Hash($file) { (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash }
function Swap-Verified($expected) {
    if (Test-Path -LiteralPath $rollback) { throw "Rollback file already exists: $rollback" }
    if ((Hash $tmp) -ne $expected) { throw 'Temporary file verification failed.' }
    [IO.File]::Move($pak, $rollback)
    try {
        [IO.File]::Move($tmp, $pak)
        if ((Hash $pak) -ne $expected) { throw 'Installed PAK verification failed.' }
    } catch {
        if (Test-Path -LiteralPath $pak) { Remove-Item -LiteralPath $pak -Force }
        [IO.File]::Move($rollback, $pak)
        throw
    }
    Remove-Item -LiteralPath $rollback -Force
}
try {
    if (!(Test-Path -LiteralPath $pak) -and (Test-Path -LiteralPath $rollback)) {
        $rh = Hash $rollback
        if ($rh -ne $old -and $rh -ne $new) { throw 'Unknown rollback file.' }
        [IO.File]::Move($rollback, $pak)
    }
    if (!(Test-Path -LiteralPath $pak)) { throw 'Original PAK not found.' }
    $current = Hash $pak
    if ($Restore) {
        if ($current -eq $old) { Write-Host 'Original PAK is already installed.'; exit 0 }
        if ($current -ne $new) { throw 'Unknown PAK version. Refusing to overwrite.' }
        if (!(Test-Path -LiteralPath $backup) -or (Hash $backup) -ne $old) { throw 'Valid backup not found.' }
        Copy-Item -LiteralPath $backup -Destination $tmp
        Swap-Verified $old
        if ((Hash $pak) -ne $old) { throw 'Restore verification failed.' }
        Write-Host 'Original PAK restored.'
    } else {
        if ($current -eq $new) { Write-Host 'Japanese patch already installed.'; exit 0 }
        if ($current -ne $old) { throw 'Original PAK hash does not match. No changes made.' }
        if (!(Test-Path -LiteralPath $backup)) { Copy-Item -LiteralPath $pak -Destination $backup }
        if ((Hash $backup) -ne $old) { throw 'Backup hash mismatch. No changes made.' }
        $data = [IO.File]::ReadAllBytes($pak)
        $tail = [IO.File]::ReadAllBytes((Join-Path $PSScriptRoot 'patchdata.bin'))
        $stream = [IO.File]::Open($tmp,[IO.FileMode]::Create)
        try { $stream.Write($data,0,18570222); $stream.Write($tail,0,$tail.Length) } finally { $stream.Dispose() }
        if ((Hash $tmp) -ne $new) { throw 'Patch verification failed. No changes made to original.' }
        Swap-Verified $new
        if ((Hash $pak) -ne $new) { throw 'Installed PAK verification failed.' }
        Write-Host 'Japanese patch installed. Original backup saved.'
        Write-Host 'Remove any older Japanese add-on PAK before launching.'
    }
} catch { Write-Host $_.Exception.Message -ForegroundColor Red; exit 1 }
finally { if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force } }
