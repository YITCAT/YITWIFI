"""
编译脚本 —— PyInstaller 单目录打包

开源社
"""

import shutil
import sys
from pathlib import Path
from subprocess import run

ROOT = Path(__file__).parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"
SPEC = ROOT / "main.spec"

_SEP = ";" if sys.platform == "win32" else ":"


def clean() -> None:
    """删除上一次构建产生的 dist/、build/ 与 .spec 文件。"""
    for p in (DIST, BUILD, SPEC):
        if p.exists():
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
    print("[✓] 清理完成")


def build() -> None:
    """使用 PyInstaller 编译为单目录可执行文件。

    单目录模式（--onedir）不会在运行时解压到临时目录，
    可显著降低杀毒软件误报率。

    .env 不会嵌入编译产物，用户需将 .env 放在 exe 同级目录下。
    """
    pyi = shutil.which("pyinstaller") or sys.executable.replace(
        "python.exe", "Scripts\\pyinstaller.exe"
    )

    cmd = [
        pyi,
        "--onedir",
        "--console",
        "--name", "yitwifi",
        "--icon", str(ROOT / "ico.ico"),
        "--add-data", f".env.example{_SEP}.",
        "--hidden-import", "yit",
        "--hidden-import", "yit.cli",
        "--hidden-import", "yit.config",
        "--hidden-import", "yit.network",
        "--hidden-import", "yit.login",
        "--hidden-import", "yit.daemon",
        str(ROOT / "main.py"),
    ]

    print("[*] 正在全量编译...")
    result = run(cmd, cwd=str(ROOT))
    if result.returncode == 0:
        exe_dir = DIST / "yitwifi"
        exe = exe_dir / "yitwifi.exe"
        if exe.exists():
            print(f"[✓] 编译成功 → {exe_dir}\\")
            print("[!] 分发时请将整个 yitwifi 文件夹打包给用户")
            print("[!] 用户将 .env 放入文件夹内即可使用")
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