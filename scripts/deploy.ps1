<#
.SYNOPSIS
    Установка, обновление, переключение языка и удаление русификатора Defilade_ru в папке игры Steam.
.EXAMPLE
    .\scripts\deploy.ps1
    .\scripts\deploy.ps1 -Lang en
    .\scripts\deploy.ps1 -Uninstall
#>
param(
    [string]$GameDir = "C:\Program Files (x86)\Steam\steamapps\common\Defilade Demo",
    [ValidateSet("ru", "en")]
    [string]$Lang = "ru",
    [switch]$Uninstall,
    [switch]$ClearCache
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$StageDir = Join-Path $Root "dist\stage\defilade_ru"
$HidDll = Join-Path $Root "dist\hid.dll"
$TargetModDir = Join-Path $GameDir "defilade_ru"
$TargetHid = Join-Path $GameDir "hid.dll"
$CacheDir = Join-Path $env:APPDATA "Godot\app_userdata\Defilade\defilade_ru"

if (-not (Test-Path (Join-Path $GameDir "Defilade.exe"))) {
    Write-Error "В папке '$GameDir' не найден Defilade.exe. Укажите путь параметром -GameDir."
    exit 1
}

if ($Uninstall) {
    if (Test-Path $TargetHid) { Remove-Item -Force $TargetHid; Write-Host "[OK] Удален $TargetHid" }
    if (Test-Path $TargetModDir) { Remove-Item -Recurse -Force $TargetModDir; Write-Host "[OK] Удалена папка $TargetModDir" }
    if (Test-Path $CacheDir) { Remove-Item -Recurse -Force $CacheDir; Write-Host "[OK] Очищен кэш $CacheDir" }
    Write-Host "[OK] Русификатор полностью удален. Оригинальные файлы игры не затронуты."
    exit 0
}

if (-not (Test-Path $StageDir)) {
    Write-Error "Не найдена сборка '$StageDir'. Сначала выполните: uv run scripts/build.py --download --allow-untranslated --data-only"
    exit 1
}

# Копируем папку defilade_ru (сохраняя пользовательский config.cfg, если уже есть)
$SavedCfg = $null
$CfgPath = Join-Path $TargetModDir "config.cfg"
if (Test-Path $CfgPath) {
    $SavedCfg = Get-Content -Raw -Encoding UTF8 $CfgPath
}

if (Test-Path $TargetModDir) {
    Remove-Item -Recurse -Force $TargetModDir
}
Copy-Item -Recurse -Force $StageDir $TargetModDir

if ($null -ne $SavedCfg) {
    $UpdatedCfg = [regex]::Replace($SavedCfg, '(?m)^lang\s*=\s*"[^"]*"', "lang = `"$Lang`"")
    [IO.File]::WriteAllText($CfgPath, $UpdatedCfg, (New-Object System.Text.UTF8Encoding($false)))
} else {
    $DefaultCfg = Get-Content -Raw -Encoding UTF8 $CfgPath
    $UpdatedCfg = [regex]::Replace($DefaultCfg, '(?m)^lang\s*=\s*"[^"]*"', "lang = `"$Lang`"")
    [IO.File]::WriteAllText($CfgPath, $UpdatedCfg, (New-Object System.Text.UTF8Encoding($false)))
}
Write-Host "[OK] Скопирована папка перевода: $TargetModDir (lang=$Lang)"

if (Test-Path $HidDll) {
    $NeedCopy = $true
    if (Test-Path $TargetHid) {
        $h1 = (Get-FileHash -Algorithm SHA256 $HidDll).Hash
        $h2 = (Get-FileHash -Algorithm SHA256 $TargetHid).Hash
        if ($h1 -eq $h2) { $NeedCopy = $false }
    }
    if ($NeedCopy) {
        Copy-Item -Force $HidDll $TargetHid
        Write-Host "[OK] Скопирован загрузчик: $TargetHid"
    } else {
        Write-Host "[OK] Загрузчик hid.dll уже актуален: $TargetHid"
    }
} elseif (Test-Path $TargetHid) {
    Write-Host "[INFO] Используется уже установленный загрузчик: $TargetHid"
} else {
    Write-Warning "Загрузчик hid.dll пока не найден в '$HidDll'. Соберите его через GitHub Actions и положите в dist\hid.dll, затем повторите deploy.ps1."
}

if ($ClearCache -and (Test-Path $CacheDir)) {
    Remove-Item -Recurse -Force $CacheDir
    Write-Host "[OK] Кэш оверлея очищен: $CacheDir"
}

Write-Host "`nГотово! Можно запускать Defilade через Steam."
