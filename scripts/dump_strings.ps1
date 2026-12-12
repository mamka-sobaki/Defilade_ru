<#
.SYNOPSIS
    Выгрузка свежих скриптов и текстовых ресурсов игры в папку dump/ после обновления Defilade в Steam.
    Требует установленный hid.dll и defilade_ru/ в папке игры.
#>
param(
    [string]$GameDir = "C:\Program Files (x86)\Steam\steamapps\common\Defilade Demo",
    [string]$OutDir = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($OutDir)) {
    $OutDir = Join-Path $Root "dump"
}

$Exe = Join-Path $GameDir "Defilade.exe"
$Hid = Join-Path $GameDir "hid.dll"
if (-not (Test-Path $Exe)) { Write-Error "Не найден $Exe"; exit 1 }
if (-not (Test-Path $Hid)) { Write-Error "Не найден $Hid. Сначала установите русификатор через scripts\deploy.ps1."; exit 1 }

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$env:DEFILADE_RU_MODE = "dump"
$env:DEFILADE_RU_DUMP_DIR = $OutDir

Write-Host "[...] Запускаю Defilade в режиме выгрузки ресурсов в $OutDir ..."
$proc = Start-Process -FilePath $Exe -WorkingDirectory $GameDir -PassThru
$proc.WaitForExit(60000) | Out-Null
if (-not $proc.HasExited) {
    $proc.Kill()
    Write-Error "Игра не завершилась за 60 секунд."
    exit 1
}

$Meta = Join-Path $OutDir "_meta.json"
if (Test-Path $Meta) {
    Write-Host "[OK] Выгрузка завершена! Сводка:"
    Get-Content $Meta
} else {
    Write-Warning "Файл _meta.json не создан. Проверьте, что hid.dll загружен (установите DEFILADE_RU_LOADER_LOG)."
}
