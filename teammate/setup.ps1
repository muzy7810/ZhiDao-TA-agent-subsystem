# 智导队友本地环境一键配置（开发模式，SQLite，无需 Docker）
# 运行方式：双击 配置环境.cmd，或在仓库根执行 powershell -ExecutionPolicy Bypass -File teammate\setup.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

Write-Host '== 智导本地环境配置 ==' -ForegroundColor Cyan

# ---- 1. 检查 Python ----
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    throw '未检测到 Python。请安装 Python 3.11+（安装时勾选 Add python.exe to PATH）：https://www.python.org/downloads/ 装好后重新运行本脚本。'
}
$pyVer = (& python --version 2>&1).ToString()
Write-Host "Python: $pyVer"
if ($pyVer -notmatch 'Python 3\.(1[1-9]|[2-9]\d)') {
    Write-Warning "检测到 $pyVer，推荐 Python 3.11+；继续执行，若依赖安装或运行报错请先升级 Python。"
}

# ---- 2. 检查 Node.js ----
$node = Get-Command node -ErrorAction SilentlyContinue
if (-not $node) {
    throw '未检测到 Node.js。请安装 Node 22 LTS：https://nodejs.org/ 装好后重新运行本脚本。'
}
Write-Host "Node: $(& node --version)"

# ---- 3. 创建虚拟环境并安装后端依赖 ----
$venvDir = Join-Path $root '.venv'
$venvPy = Join-Path $venvDir 'Scripts\python.exe'
if (-not (Test-Path $venvPy)) {
    Write-Host '创建 Python 虚拟环境...'
    & python -m venv $venvDir
    if ($LASTEXITCODE -ne 0) { throw '创建虚拟环境失败，请检查 Python 安装。' }
}
Write-Host '安装后端依赖（首次约 2-5 分钟）...'
& $venvPy -m pip install --disable-pip-version-check -q -r (Join-Path $root 'api\requirements.txt')
if ($LASTEXITCODE -ne 0) {
    Write-Host '官方源安装失败，尝试清华镜像源...'
    & $venvPy -m pip install --disable-pip-version-check -q -r (Join-Path $root 'api\requirements.txt') -i https://pypi.tuna.tsinghua.edu.cn/simple
    if ($LASTEXITCODE -ne 0) { throw '后端依赖安装失败，请检查网络后重新运行本脚本。' }
}

# ---- 4. 生成 api\.env（已存在则跳过）----
$envFile = Join-Path $root 'api\.env'
if (-not (Test-Path $envFile)) {
    $lines = @(
        '# 由 teammate/setup.ps1 生成的本地开发配置。',
        '# AI 功能需要在 https://platform.deepseek.com 申请 API Key 后填到下一行等号后面，改完重启系统生效。',
        'DEEPSEEK_API_KEY=',
        'DEEPSEEK_BASE_URL=https://api.deepseek.com',
        'DEEPSEEK_MODEL=deepseek-chat',
        'LLM_LOCAL=false',
        'LLM_TIMEOUT=120',
        'SOURCE_ARCHIVE_DIR=dev_data/archives',
        'DATABASE_URL=sqlite:///./dev_data/dev.db',
        'SCHEDULER_ENABLED=false'
    )
    [System.IO.File]::WriteAllLines($envFile, $lines, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "已生成 api\.env（未配置 AI 密钥：不影响除智能对话外的全部功能）" -ForegroundColor Yellow
} else {
    Write-Host 'api\.env 已存在，跳过生成。'
}

# ---- 5. 初始化数据库（建表 + 种子账号）----
New-Item -ItemType Directory -Force (Join-Path $root 'api\dev_data') | Out-Null
Push-Location (Join-Path $root 'api')
try {
    & $venvPy -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw '数据库建表失败，请把本窗口报错截图反馈给负责人。' }
    & $venvPy -m app.seeds.seed
    if ($LASTEXITCODE -ne 0) { throw '种子数据写入失败，请把本窗口报错截图反馈给负责人。' }
} finally {
    Pop-Location
}

# ---- 6. 安装前端依赖 ----
Write-Host '安装前端依赖（首次约 2-5 分钟）...'
Push-Location (Join-Path $root 'web')
try {
    npm ci --no-audit --no-fund --loglevel=error
    if ($LASTEXITCODE -ne 0) {
        Write-Host '官方源安装失败，尝试淘宝镜像源...'
        npm ci --no-audit --no-fund --loglevel=error --registry=https://registry.npmmirror.com
        if ($LASTEXITCODE -ne 0) { throw '前端依赖安装失败，请检查网络后重新运行本脚本。' }
    }
} finally {
    Pop-Location
}

Write-Host ''
Write-Host '配置完成！以后每天使用只需双击 teammate\启动.cmd' -ForegroundColor Green
Write-Host '想启用 AI 对话：把 DeepSeek Key 填入 api\.env 的 DEEPSEEK_API_KEY= 后重新运行 启动.cmd' -ForegroundColor Yellow
