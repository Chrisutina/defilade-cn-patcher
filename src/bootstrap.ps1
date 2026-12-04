param(
    [ValidateSet("install", "restore", "menu", "status")]
    [string]$Action = "install",
    [string]$GameDir = "",
    [switch]$NonInteractive,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ExtraArgs = @()
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$RootDir = Split-Path -Parent $PSScriptRoot
$PatcherPy = Join-Path $PSScriptRoot "patcher.py"
$BundledExe = Join-Path $RootDir "Defilade-CN-Patcher.exe"
$RuntimeDir = Join-Path $RootDir ".runtime"
$EmbedPy = Join-Path $RuntimeDir "python.exe"

# 1. 若为 GitHub Release 编译好的免依赖单文件版，直接调用
if (Test-Path $BundledExe) {
    $exeArgs = @("--action", $Action)
    if ($GameDir) { $exeArgs += @("--game-dir", $GameDir) }
    if ($NonInteractive) { $exeArgs += "--non-interactive" }
    if ($ExtraArgs) { $exeArgs += $ExtraArgs }
    & $BundledExe @exeArgs
    exit $LASTEXITCODE
}

function Test-PythonZstd([string]$PyExe) {
    if (-not $PyExe -or -not (Test-Path $PyExe)) { return $false }
    try {
        $null = & $PyExe -c "
try:
    from compression import zstd
except ImportError:
    import zstandard
" 2>$null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

# 2. 查找本地可用 Python (支持内置 compression.zstd 的 3.14+ 或已装 zstandard 的 3.10+)
$SelectedPy = $null
$Candidates = @(
    $EmbedPy
)

foreach ($cmdName in @("python", "python3")) {
    $cmd = Get-Command $cmdName -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source -and ($cmd.Source -notlike "*WindowsApps*")) {
        $Candidates += $cmd.Source
    }
}

$CommonConda = @(
    "$env:USERPROFILE\miniconda3\python.exe",
    "$env:USERPROFILE\anaconda3\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python314\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
    "D:\Dev\conda\python.exe",
    "C:\ProgramData\miniconda3\python.exe"
)
$Candidates += $CommonConda

foreach ($c in ($Candidates | Select-Object -Unique)) {
    if (Test-PythonZstd $c) {
        $SelectedPy = $c
        break
    }
}

# 3. 若本机未安装具备 zstd 的 Python，自动拉取官方免安装嵌入式运行时 (仅约 11MB，零注册表污染)
if (-not $SelectedPy) {
    Write-Host "[准备] 本机未检测到含 Zstd 支持的 Python，正在拉取官方免安装绿色运行时 (.runtime/)..." -ForegroundColor Cyan
    New-Item -ItemType Directory -Force -Path $RuntimeDir | Out-Null
    $ZipPath = Join-Path $RuntimeDir "py314-embed.zip"
    $Urls = @(
        "https://mirrors.huaweicloud.com/python/3.14.0/python-3.14.0-embed-amd64.zip",
        "https://registry.npmmirror.com/-/binary/python/3.14.0/python-3.14.0-embed-amd64.zip",
        "https://www.python.org/ftp/python/3.14.0/python-3.14.0-embed-amd64.zip"
    )
    $Downloaded = $false
    foreach ($u in $Urls) {
        try {
            Write-Host "  -> 尝试源: $u"
            Invoke-WebRequest -Uri $u -OutFile $ZipPath -UseBasicParsing -TimeoutSec 30
            if ((Test-Path $ZipPath) -and ((Get-Item $ZipPath).Length -gt 5000000)) {
                $Downloaded = $true
                break
            }
        } catch {
            Write-Host "  [跳过] 当前镜像连接超时，切换备用源..." -ForegroundColor DarkYellow
        }
    }
    if (-not $Downloaded) {
        Write-Host "[错误] 无法下载免安装 Python 运行时，请检查网络连接，或直接前往 GitHub Releases 下载免依赖 EXE 整合包。" -ForegroundColor Red
        Read-Host "按回车键退出"
        exit 1
    }
    Expand-Archive -Path $ZipPath -DestinationPath $RuntimeDir -Force
    Remove-Item $ZipPath -Force -ErrorAction SilentlyContinue
    $SelectedPy = $EmbedPy
}

$pyArgs = @($PatcherPy, "--action", $Action)
if ($GameDir) { $pyArgs += @("--game-dir", $GameDir) }
if ($NonInteractive) { $pyArgs += "--non-interactive" }
if ($ExtraArgs) { $pyArgs += $ExtraArgs }
& $SelectedPy @pyArgs
exit $LASTEXITCODE
