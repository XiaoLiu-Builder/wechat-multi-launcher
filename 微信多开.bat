@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

REM ============================================================
REM 微信多开启动器（BAT 版 · 裸机可运行，不依赖 PowerShell）
REM 仅批量拉起官方原版微信进程，不修改、不注入、不破解本体。
REM 仅供本人本地使用。
REM ============================================================

set "WX="

REM 1) 探测常见安装目录（4.x Weixin.exe / 3.x WeChat.exe）
for %%D in (
  "%ProgramFiles%\Tencent\Weixin"
  "%ProgramFiles(x86)%\Tencent\Weixin"
  "%LocalAppData%\Tencent\Weixin"
  "%ProgramFiles%\Tencent\WeChat"
  "%ProgramFiles(x86)%\Tencent\WeChat"
  "%LocalAppData%\Tencent\WeChat"
) do (
  if exist "%%~D\Weixin.exe" set "WX=%%~D\Weixin.exe"
  if exist "%%~D\WeChat.exe" set "WX=%%~D\WeChat.exe"
)

REM 2) 版本子目录兜底（如 ...\Weixin\4.2.1.57\Weixin.exe）
if not defined WX (
  for /d %%V in ("%ProgramFiles%\Tencent\Weixin\*" "%ProgramFiles(x86)%\Tencent\Weixin\*") do (
    if exist "%%V\Weixin.exe" set "WX=%%V\Weixin.exe"
  )
)
if not defined WX (
  for /d %%V in ("%ProgramFiles%\Tencent\WeChat\*" "%ProgramFiles(x86)%\Tencent\WeChat\*") do (
    if exist "%%V\WeChat.exe" set "WX=%%V\WeChat.exe"
  )
)

if not defined WX (
  echo [错误] 未在常见目录找到微信，请先安装官方微信，或改用 PowerShell 版手动指定路径。
  pause
  exit /b 1
)

echo 微信程序：!WX!

REM 启动实例数量（默认 2，可自行改大）
set /a COUNT=2
echo 将启动 !COUNT! 个实例，每个间隔 2 秒，避免启动冲突...

for /L %%i in (1,1,!COUNT!) do (
  start "" "!WX!"
  echo 已拉起第 %%i 个实例
  timeout /t 2 /nobreak >nul
)

echo.
echo 完成。若第二个窗口为扫码登录，请用另一个微信扫码登录。
pause
endlocal
