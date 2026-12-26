# ============================================================
# 微信多开启动器（PowerShell 增强版）
# 仅批量拉起官方原版微信进程，不修改、不注入、不破解本体。
# 仅供本人本地使用。
#
# 用法：
#   .\微信多开.ps1                # 进入交互菜单
#   .\微信多开.ps1 -Count 3       # 直接拉起 3 个实例
#   .\微信多开.ps1 -StopAll       # 关闭全部微信进程
# ============================================================

param(
    [int]$Count = 0,
    [switch]$StopAll
)

function Get-WeChatPath {
    $candidates = @(
        "$env:ProgramFiles\Tencent\Weixin\Weixin.exe",
        "${env:ProgramFiles(x86)}\Tencent\Weixin\Weixin.exe",
        "$env:LocalAppData\Tencent\Weixin\Weixin.exe",
        "$env:ProgramFiles\Tencent\WeChat\WeChat.exe",
        "${env:ProgramFiles(x86)}\Tencent\WeChat\WeChat.exe",
        "$env:LocalAppData\Tencent\WeChat\WeChat.exe"
    )
    foreach ($c in $candidates) { if (Test-Path $c) { return $c } }

    # 版本子目录兜底
    $roots = @(
        "$env:ProgramFiles\Tencent\Weixin", "${env:ProgramFiles(x86)}\Tencent\Weixin",
        "$env:ProgramFiles\Tencent\WeChat", "${env:ProgramFiles(x86)}\Tencent\WeChat"
    )
    foreach ($r in $roots) {
        if (Test-Path $r) {
            Get-ChildItem $r -Directory -ErrorAction SilentlyContinue | ForEach-Object {
                $exe = Join-Path $_.FullName 'Weixin.exe'
                if (Test-Path $exe) { return $exe }
                $exe = Join-Path $_.FullName 'WeChat.exe'
                if (Test-Path $exe) { return $exe }
            }
        }
    }
    return $null
}

# MAIN 主进程：命令行不含 --type= 的进程
function Get-WeChatMainProcess {
    Get-CimInstance Win32_Process -Filter "Name='Weixin.exe' OR Name='WeChat.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -notmatch '--type=' }
}

function Show-Instances {
    $main = Get-WeChatMainProcess
    if (-not $main) { Write-Host "当前没有运行中的微信实例。" -ForegroundColor Yellow; return }
    Write-Host "当前 MAIN 实例数：$($main.Count)" -ForegroundColor Cyan
    $main | Select-Object ProcessId, Name, CreationDate,
        @{n='CmdLine';e={ ($_.CommandLine -replace '\s+',' ').Trim() }} | Format-Table -AutoSize
}

function Launch-Instances([int]$n) {
    $wx = Get-WeChatPath
    if (-not $wx) { Write-Host "[错误] 未找到微信，请先安装官方微信。" -ForegroundColor Red; return }
    Write-Host "微信程序：$wx" -ForegroundColor Cyan
    for ($i = 1; $i -le $n; $i++) {
        Start-Process $wx
        Write-Host "已拉起第 $i 个实例" -ForegroundColor Green
        if ($i -lt $n) { Start-Sleep -Seconds 2 }
    }
    Write-Host "完成。第二个及之后的窗口若为扫码页，请用对应微信扫码登录。" -ForegroundColor Yellow
}

function Stop-AllWeChat {
    $procs = Get-Process Weixin, WeChat -ErrorAction SilentlyContinue
    if (-not $procs) { Write-Host "没有运行中的微信。" -ForegroundColor Yellow; return }
    $procs | Stop-Process -Force
    Write-Host "已关闭全部微信进程（共 $($procs.Count) 个）。" -ForegroundColor Green
}

# 直接参数模式
if ($StopAll) { Stop-AllWeChat; return }
if ($Count -gt 0) { Launch-Instances $Count; return }

# 仅在直接运行（非 dot-source 引入）时进入交互菜单
if ($MyInvocation.InvocationName -eq '.') { return }

# 交互菜单
while ($true) {
    Write-Host "`n===== 微信多开启动器 =====" -ForegroundColor Cyan
    Write-Host "1. 启动双开（2 个实例）"
    Write-Host "2. 启动指定数量实例"
    Write-Host "3. 查看当前实例"
    Write-Host "4. 关闭全部微信"
    Write-Host "0. 退出"
    $choice = Read-Host "请选择"
    switch ($choice) {
        '1' { Launch-Instances 2 }
        '2' {
            $n = [int](Read-Host "实例数量")
            if ($n -ge 1) { Launch-Instances $n } else { Write-Host "数量无效" -ForegroundColor Red }
        }
        '3' { Show-Instances }
        '4' { Stop-AllWeChat }
        '0' { break }
        default { Write-Host "无效选择" -ForegroundColor Red }
    }
    if ($choice -eq '0') { break }
}
