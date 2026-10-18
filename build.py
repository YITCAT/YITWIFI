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
    """使用 PyInstaller 编译为单文件 exe

    注意：不会嵌入 .env（避免泄露凭证），只嵌入 .env.example 作为模板。
    使用者请将 .env 放在 exe 同目录下。
    """

    pyi = shutil.which("pyinstaller") or sys.executable.replace(
        "python.exe", "Scripts\\pyinstaller.exe"
    )

    cmd = [
        pyi,
        "--onefile",
        "--console",
        "--name", "yitwifi",
        "--icon", str(ROOT / "ico.ico"),
        "--add-data", f".env.example{_SEP}.",        # 仅嵌入模板，不含密码
        "--hidden-import", "yit",
        "--hidden-import", "yit.config",
        "--hidden-import", "yit.network",
        "--hidden-import", "yit.login",
        "--hidden-import", "yit.daemon",
        str(ROOT / "main.py"),
    ]

    print("[*] 正在全量编译...")
    result = run(cmd, cwd=str(ROOT))
    if result.returncode == 0:
        exe = DIST / "yitwifi.exe"
        if exe.exists():
            print(f"[✓] 编译成功 → {exe}")
            print("[!] 使用时请将 .env 和 yitwifi.exe 放在同一目录")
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