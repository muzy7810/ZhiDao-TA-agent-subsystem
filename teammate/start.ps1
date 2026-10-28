# 智导本地一键启动：后端 API(8000) + 前端(5173)，并打开浏览器
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$venvPy = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPy)) {
    throw '尚未配置环境，请先双击 teammate\配置环境.cmd（或运行 teammate\setup.ps1）。'
}

# ---- 检查端口占用 ----
foreach ($port in 8000, 5173) {
    $inUse = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if ($inUse) {
        Write-Warning "端口 $port 已被占用。如之前启动过，请先关闭那两个黑窗口再试；或重启电脑后再试。"
    }
}

# ---- 启动后端 API ----
$apiCmd = "Set-Location '$root\api'; & '$venvPy' -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
Start-Process powershell -ArgumentList '-NoExit', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', $apiCmd | Out-Null

# ---- 启动前端 ----
$webCmd = "Set-Location '$root\web'; npm run dev -- --host 127.0.0.1 --port 5173 --strictPort"
Start-Process powershell -ArgumentList '-NoExit', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', $webCmd | Out-Null

# ---- 等待后端就绪 ----
Write-Host '正在启动，请稍候（前端首次启动约 10-30 秒）...'
$ready = $false
for ($i = 0; $i -lt 45; $i++) {
    Start-Sleep -Seconds 2
    try {
        $h = Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 2
        if ($h.status -eq 'ok') { $ready = $true; break }
    } catch { }
}
if ($ready) {
    Write-Host '后端已就绪。' -ForegroundColor Green
} else {
    Write-Warning '后端未在 90 秒内就绪：请查看标题带 api 的窗口中的报错，截图反馈给负责人。'
}

Start-Process 'http://127.0.0.1:5173/login'
Write-Host '已打开浏览器：http://127.0.0.1:5173/login' -ForegroundColor Green
Write-Host '停止系统：直接关闭弹出的两个 PowerShell 窗口（标题带 api 和 npm run dev 的窗口）。'
Write-Host '试用账号见 teammate\README.md。'
