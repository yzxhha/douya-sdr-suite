@echo off
rem 豆芽 SDR 套件——Windows 一键构建与推送
rem 依次执行：编译 C 核心 → 跑测试 → 打包 exe → 生成安装包 → 推送 GitHub
setlocal
cd /d "%~dp0.."

echo ============================================
echo   豆芽 SDR 套件 一键部署
echo ============================================

echo.
echo [1/2] 构建（编译 C 核心、测试、打包）
python "部署\build_all.py"
if errorlevel 1 (
    echo 构建失败，已停止部署。
    pause
    exit /b 1
)

echo.
echo [2/2] 推送到 GitHub
python "部署\push_to_github.py"
if errorlevel 1 (
    echo 推送失败，请检查 git 凭据或网络。
    pause
    exit /b 1
)

echo.
echo 部署完成。
pause
