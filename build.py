"""编译脚本 —— 使用 PyInstaller 全量打包为独立 exe

开源社 (Kaiyuanshe) 开发
"""

import sys
import shutil
from pathlib import Path
from subprocess import run

ROOT = Path(__file__).parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"
SPEC = ROOT / "main.spec"

# Windows 用 ; 分隔，Linux/Mac 用 :
_SEP = ";" if sys.platform == "win32" else ":"


def clean():
    """清理上一次的构建产物"""
    for p in (DIST, BUILD, SPEC):
        if p.exists():
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
    print("[✓] 清理完成")


def build():
    """使用 PyInstaller 编译为单文件 exe（全量打包）"""

    # 定位 pyinstaller
    pyi = shutil.which("pyinstaller") or sys.executable.replace(
        "python.exe", "Scripts\\pyinstaller.exe"
    )

    # --add-data 清单：打包时一并嵌入的资源文件
    data_files = [
        f".env{_SEP}.",             # 凭证（自带默认值）
        f".env.example{_SEP}.",     # 凭证模板
    ]

    cmd = [
        pyi,
        "--onefile",                          # 打包为单个 exe
        "--console",                          # 控制台模式
        "--name", "yitwifi",                  # 输出文件名
        "--icon", str(ROOT / "ico.ico"),      # exe 图标
        "--hidden-import", "yit",             # 确保 yit 包完整打入
        "--hidden-import", "yit.config",
        "--hidden-import", "yit.network",
        "--hidden-import", "yit.login",
        "--hidden-import", "yit.daemon",
    ]

    # 拼接 --add-data 参数
    for df in data_files:
        cmd += ["--add-data", df]

    cmd.append(str(ROOT / "main.py"))

    print("[*] 正在全量编译...")
    result = run(cmd, cwd=str(ROOT))
    if result.returncode == 0:
        exe = DIST / "yitwifi.exe"
        if exe.exists():
            print(f"[✓] 编译成功 → {exe}")
        else:
            print("[✓] 编译完成")
    else:
        print("[✗] 编译失败")
        sys.exit(result.returncode)


if __name__ == "__main__":
    if "--clean" in sys.argv:
        clean()
    else:
        clean()
        build()