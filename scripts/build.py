"""跨平台构建与分发工具。

设计目标：

* 纯标准库驱动：默认用 ``zipapp`` 生成可执行的 ``.pyz``，不依赖第三方库；
  PyInstaller 仅作为可选后端，用于生成原生单目录可执行文件。
* 统一日志：时间戳、级别、关键步骤、失败原因与输出路径，同时写控制台与日志文件。
* 明确 CLI：参数校验、执行进度、非零退出码、可预测的产物布局。
* 跨平台：Windows / macOS / Linux 使用同一套流程，归档格式按系统选择。

退出码：
    0 成功；2 参数或环境校验失败；3 依赖缺失；4 构建失败；5 产物异常。
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipapp
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT / "dist"
DEFAULT_LOG = ROOT / "logs" / "build.log"
RESOURCES = ("README.md", ".env.example", "ico.ico")
HIDDEN_IMPORTS = (
    "yit",
    "yit.banner",
    "yit.cli",
    "yit.config",
    "yit.console",
    "yit.daemon",
    "yit.login",
    "yit.network",
)

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_DEPENDENCY = 3
EXIT_BUILD = 4
EXIT_ARTIFACT = 5

_LEVELS = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40}


class BuildError(Exception):
    """带退出码的构建错误。"""

    def __init__(self, message: str, code: int = EXIT_BUILD) -> None:
        super().__init__(message)
        self.code = code


class Logger:
    """同时输出到控制台与日志文件的极简记录器。"""

    def __init__(self, level: str = "INFO", log_file: Path | None = None) -> None:
        self.threshold = _LEVELS[level]
        self.log_file = log_file
        if log_file is not None:
            log_file.parent.mkdir(parents=True, exist_ok=True)

    def log(self, level: str, message: str) -> None:
        if _LEVELS[level] < self.threshold:
            return
        stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{stamp}] [{level:<7}] {message}"
        try:
            print(line, flush=True)
        except UnicodeEncodeError:
            print(line.encode("ascii", "replace").decode("ascii"), flush=True)
        if self.log_file is not None:
            try:
                with self.log_file.open("a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
            except OSError as exc:
                print(f"[{level}] 写入日志文件失败: {exc}", file=sys.stderr)

    def debug(self, message: str) -> None:
        self.log("DEBUG", message)

    def info(self, message: str) -> None:
        self.log("INFO", message)

    def warning(self, message: str) -> None:
        self.log("WARNING", message)

    def error(self, message: str) -> None:
        self.log("ERROR", message)


def _project_meta() -> tuple[str, list[str]]:
    """从 pyproject.toml 读取版本与运行时依赖，避免重复维护。"""
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    version_match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    deps_match = re.search(r"^dependencies\s*=\s*\[([^\]]*)\]", text, re.MULTILINE)
    if version_match is None:
        raise BuildError("pyproject.toml 缺少 version 字段", EXIT_ARTIFACT)
    deps: list[str] = []
    if deps_match is not None:
        deps = [
            item.strip().strip("\"'")
            for item in deps_match.group(1).split(",")
            if item.strip()
        ]
    return version_match.group(1), deps


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="build.py",
        description="YITWIFI 跨平台构建与分发（标准库驱动，PyInstaller 可选）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  python build.py                                  # 默认: zipapp + 分发目录\n"
            "  python build.py --mode pyinstaller --target both  # 原生 exe + 归档包\n"
            "  python build.py --dry-run --log-level DEBUG       # 只打印计划\n"
            "  python build.py --clean                          # 仅清理旧产物"
        ),
    )
    parser.add_argument(
        "--mode",
        choices=("auto", "zipapp", "pyinstaller"),
        default="auto",
        help="构建后端：auto/zipapp 用标准库生成 .pyz；pyinstaller 生成原生可执行文件",
    )
    parser.add_argument(
        "--target",
        choices=("dir", "archive", "both"),
        default="dir",
        help="产物形态：dir 分发目录 / archive 归档包 / both 两者都要",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"输出根目录（默认 {DEFAULT_OUTPUT.relative_to(ROOT)}）",
    )
    parser.add_argument("--name", default="yitwifi", help="产物名称（默认 yitwifi）")
    parser.add_argument("--clean", action="store_true", help="仅清理旧构建产物后退出")
    parser.add_argument("--dry-run", action="store_true", help="只打印执行计划，不写文件")
    parser.add_argument(
        "--log-level",
        choices=tuple(_LEVELS),
        default="INFO",
        help="控制台与文件日志级别（默认 INFO）",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=DEFAULT_LOG,
        help=f"日志文件路径（默认 {DEFAULT_LOG.relative_to(ROOT)}）",
    )
    parser.add_argument("--no-log-file", action="store_true", help="禁用文件日志")
    return parser


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    return build_parser().parse_args(argv)


def validate(args: argparse.Namespace) -> Path:
    """校验参数与环境，返回规范化后的输出路径。"""
    if sys.version_info < (3, 9):
        raise BuildError(
            f"需要 Python 3.9 及以上，当前为 {sys.version.split()[0]}", EXIT_USAGE
        )
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.name):
        raise BuildError(
            f"--name 只能包含字母、数字、点、下划线和连字符: {args.name!r}", EXIT_USAGE
        )
    output = args.output.expanduser().resolve()
    if output == ROOT or output in ROOT.parents:
        raise BuildError(
            f"输出目录不能是项目根目录或其上级目录: {output}", EXIT_USAGE
        )
    required = ["main.py", "pyproject.toml", *RESOURCES]
    missing = [name for name in required if not (ROOT / name).is_file()]
    if not (ROOT / "yit").is_dir():
        missing.append("yit/")
    if missing:
        raise BuildError(f"缺少构建所需文件: {', '.join(missing)}", EXIT_USAGE)
    # 依赖检查放在执行阶段；dry-run 只展示命令，不因工具缺失而失败。
    return output


def find_tool(logger: Logger | None, *, required: bool) -> list[str] | None:
    """定位 PyInstaller；返回可直接传给 subprocess 的命令前缀。"""
    executable = shutil.which("pyinstaller")
    if executable:
        return [executable]
    if importlib.util.find_spec("PyInstaller") is not None:
        return [sys.executable, "-m", "PyInstaller"]
    message = (
        "未找到 PyInstaller；请执行 pip install -e \".[dev]\"，"
        "或改用默认 --mode zipapp（无需第三方库）"
    )
    if required:
        raise BuildError(message, EXIT_DEPENDENCY)
    if logger is not None:
        logger.warning(message)
    return None


def clean_outputs(logger: Logger, output: Path) -> None:
    """删除上一次构建留下的目录。"""
    for path in (output, ROOT / "build"):
        if path.exists():
            shutil.rmtree(path)
            logger.debug(f"已清理 {path}")


def prepare_staging(
    logger: Logger,
    staging: Path,
    args: argparse.Namespace,
    version: str,
    deps: list[str],
) -> None:
    """准备源码与分发资源。真实凭证 .env 永不进入产物。"""
    logger.info("准备源码与分发资源")
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(ROOT / "yit", staging / "yit", ignore=ignore)
    (staging / "__main__.py").write_text(
        "from yit.cli import main\nraise SystemExit(main())\n", encoding="utf-8"
    )
    for name in RESOURCES:
        shutil.copy2(ROOT / name, staging / name)

    requirement_lines = "\n".join(f"  - {dep}" for dep in deps) or "  - (无)"
    system = platform.system()
    launcher = "run.cmd" if system == "Windows" else "run.sh"
    launcher_body = (
        f'@echo off\npython "%~dp0{args.name}.pyz" %*\n'
        if system == "Windows"
        else '#!/bin/sh\nDIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)\n'
        f'exec python3 "$DIR/{args.name}.pyz" "$@"\n'
    )
    (staging / launcher).write_text(launcher_body, encoding="utf-8")
    if system != "Windows":
        (staging / launcher).chmod(0o755)

    install_line = (
        f"  安装: python -m pip install {' '.join(deps)}\n" if deps else "  (无需安装第三方库)\n"
    )
    (staging / "INSTALL.txt").write_text(
        f"YITWIFI {version}\n"
        f"========================================\n\n"
        f"运行要求: Python 3.9+\n"
        f"运行时依赖:{requirement_lines}\n"
        f"{install_line}\n"
        f"启动方式:\n"
        f"  {launcher}                       # 推荐\n"
        f"  python {args.name}.pyz          # 任意平台通用\n\n"
        f"首次使用: 复制 .env.example 为 .env，填入账号密码。\n"
        f"请勿分发真实的 .env 文件。\n",
        encoding="utf-8",
    )
    logger.debug(f"资源已暂存到 {staging}")


def build_zipapp(
    logger: Logger, staging: Path, target: Path, args: argparse.Namespace
) -> None:
    """用标准库 zipapp 生成可执行归档。"""
    logger.info(f"生成 zipapp 归档 -> {target.name}")
    zipapp.create_archive(
        staging,
        target=target,
        interpreter="/usr/bin/env python3",
        compressed=True,
    )


def pyinstaller_command(args: argparse.Namespace, target_dir: Path) -> list[str]:
    """组装 PyInstaller 参数，不含可执行文件前缀；供构建与 dry-run 共用。"""
    separator = ";" if sys.platform == "win32" else ":"
    cmd = [
        "--onedir",
        "--console",
        "--noconfirm",
        "--name",
        args.name,
        "--icon",
        str(ROOT / "ico.ico"),
        "--distpath",
        str(target_dir),
        "--workpath",
        str(ROOT / "build" / "pyinstaller"),
        "--specpath",
        str(ROOT / "build"),
        "--add-data",
        f"{ROOT / '.env.example'}{separator}.",
    ]
    for module in HIDDEN_IMPORTS:
        cmd.extend(("--hidden-import", module))
    cmd.append(str(ROOT / "main.py"))
    return cmd


def build_pyinstaller(
    logger: Logger, target_dir: Path, args: argparse.Namespace
) -> None:
    """调用可选后端 PyInstaller，生成原生单目录可执行程序。"""
    prefix = find_tool(logger, required=True)
    assert prefix is not None
    cmd = prefix + pyinstaller_command(args, target_dir)
    logger.debug("执行: " + " ".join(cmd))
    result = subprocess.run(cmd, cwd=str(ROOT), check=False)
    if result.returncode != 0:
        raise BuildError(
            f"PyInstaller 失败，退出码 {result.returncode}，命令: {' '.join(cmd)}",
            EXIT_BUILD,
        )


def collect_artifacts(
    logger: Logger,
    output: Path,
    dist_dir: Path,
    staging: Path,
    src: Path,
    mode: str,
) -> None:
    """把构建结果与资源汇总到统一的分发目录。"""
    logger.info(f"收集构建产物 -> {dist_dir}")
    dist_dir.mkdir(parents=True, exist_ok=True)
    if mode == "pyinstaller":
        inner = src / "yitwifi"
        if not inner.is_dir():
            raise BuildError(f"未找到 PyInstaller 产物目录: {inner}", EXIT_ARTIFACT)
        for item in inner.iterdir():
            destination = dist_dir / item.name
            if item.is_dir():
                shutil.copytree(item, destination, dirs_exist_ok=True)
            else:
                shutil.copy2(item, destination)
    else:
        if not src.is_file():
            raise BuildError(f"未找到构建产物: {src}", EXIT_ARTIFACT)
        shutil.copy2(src, dist_dir / src.name)

    for name in (*RESOURCES, "INSTALL.txt"):
        shutil.copy2(staging / name, dist_dir / name)
    for item in staging.iterdir():
        if item.name.startswith("run."):
            shutil.copy2(item, dist_dir / item.name)
            if not sys.platform == "win32":
                (dist_dir / item.name).chmod(0o755)


def make_archive(logger: Logger, output: Path, dist_dir: Path, version: str) -> Path:
    """按平台生成 zip 或 tar.gz 归档包。"""
    system = platform.system()
    machine = platform.machine() or "unknown"
    base = f"{dist_dir.name}-{version}-{system}-{machine}"
    if system == "Windows":
        target = output / f"{base}.zip"
        logger.info(f"生成归档包 -> {target.name}")
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for item in sorted(dist_dir.rglob("*")):
                if item.is_file():
                    archive.write(item, item.relative_to(output))
    else:
        target = output / f"{base}.tar.gz"
        logger.info(f"生成归档包 -> {target.name}")
        with tarfile.open(target, "w:gz") as archive:
            archive.add(dist_dir, arcname=dist_dir.name)
    return target


def report(logger: Logger, dist_dir: Path, archive: Path | None) -> None:
    """输出可分发结果清单。"""
    files = [item for item in dist_dir.rglob("*") if item.is_file()]
    total = sum(item.stat().st_size for item in files)
    logger.info("构建完成，可分发结果如下:")
    logger.info(f"  分发目录: {dist_dir}")
    if archive is not None:
        logger.info(f"  归档包  : {archive}  ({archive.stat().st_size / 1024:.1f} KiB)")
    logger.info(f"  文件数量: {len(files)}")
    logger.info(f"  总大小  : {total / 1024:.1f} KiB")
    logger.info("  使用者: 解压后运行 run.cmd / run.sh，将 .env.example 复制为 .env 并填写账号")


def dry_run(logger: Logger, args: argparse.Namespace, mode: str, version: str) -> None:
    """打印完整执行计划，不产生任何文件。"""
    logger.info("[dry-run] 以下操作不会写入磁盘")
    logger.info(f"[dry-run] 1/5 环境与参数校验: mode={mode}, target={args.target}")
    logger.info(f"[dry-run] 2/5 清理 {args.output.expanduser().resolve()} 与 {ROOT / 'build'}")
    logger.info(f"[dry-run] 3/5 准备源码、{', '.join(RESOURCES)} 与启动脚本")
    if mode == "pyinstaller":
        tool = find_tool(logger, required=False) or ["pyinstaller"]
        command = " ".join(tool + pyinstaller_command(args, Path(tempfile.gettempdir()) / "dist"))
        logger.info(f"[dry-run] 4/5 调用 {command}")
    else:
        logger.info(f"[dry-run] 4/5 zipapp 生成 {args.name}.pyz")
    logger.info(f"[dry-run] 5/5 收集到 {args.name}/" + (" 并生成归档包" if args.target in ("archive", "both") else ""))
    logger.info(f"[dry-run] 项目版本: {version}")


def run(args: argparse.Namespace, logger: Logger) -> int:
    output = validate(args)
    version, deps = _project_meta()
    mode = "pyinstaller" if args.mode == "pyinstaller" else "zipapp"

    if args.clean:
        clean_outputs(logger, output)
        logger.info(f"仅清理模式完成: {output}")
        return EXIT_OK

    if args.dry_run:
        dry_run(logger, args, mode, version)
        return EXIT_OK

    steps = ["环境检查", "清理旧产物", "资源准备", "执行构建", "产物收集", "生成归档"]
    logger.info(f"开始构建 YITWIFI {version} | 后端={mode} | 目标={args.target}")
    logger.info(f"输出根目录: {output}")

    # 1/6 环境检查
    logger.info(f"[1/6] {steps[0]} ...")
    logger.info(f"  Python {sys.version.split()[0]} / {platform.system()} {platform.machine()}")
    if mode == "pyinstaller":
        find_tool(logger, required=True)
    logger.info("[1/6] 环境检查 [OK]")

    # 2/6 清理
    logger.info(f"[2/6] {steps[1]} ...")
    clean_outputs(logger, output)
    logger.info("[2/6] 清理旧产物 [OK]")

    with tempfile.TemporaryDirectory(prefix="yitwifi-build-") as temp:
        staging = Path(temp) / "staging"
        staging.mkdir()

        # 3/6 资源准备
        logger.info(f"[3/6] {steps[2]} ...")
        prepare_staging(logger, staging, args, version, deps)
        logger.info("[3/6] 资源准备 [OK]")

        # 4/6 执行构建
        logger.info(f"[4/6] {steps[3]} ...")
        dist_dir = output / args.name
        if mode == "pyinstaller":
            build_root = Path(temp) / "pyinstaller-dist"
            build_pyinstaller(logger, build_root, args)
            source = build_root
        else:
            source = Path(temp) / f"{args.name}.pyz"
            build_zipapp(logger, staging, source, args)
        logger.info(f"[4/6] {steps[3]} [OK]")

        # 5/6 产物收集
        logger.info(f"[5/6] {steps[4]} ...")
        collect_artifacts(logger, output, dist_dir, staging, source, mode)
        logger.info("[5/6] 产物收集 [OK]")

        # 6/6 归档包（可选）
        archive: Path | None = None
        if args.target in ("archive", "both"):
            logger.info(f"[6/6] {steps[5]} ...")
            archive = make_archive(logger, output, dist_dir, version)
            logger.info("[6/6] 生成归档包 [OK]")
        elif args.target == "dir":
            logger.info("[6/6] 生成归档包 [跳过，--target dir]")

    report(logger, dist_dir, archive)
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logger = Logger(
        level=args.log_level,
        log_file=None if args.no_log_file else args.log_file,
    )
    try:
        return run(args, logger)
    except BuildError as exc:
        logger.error(f"构建失败: {exc}")
        logger.error(f"失败原因: {exc}")
        logger.error(f"退出码: {exc.code}")
        return exc.code
    except KeyboardInterrupt:
        logger.error("构建被用户中断")
        return 130
    except Exception as exc:  # noqa: BLE001 - 顶层兜底，确保非零退出码
        logger.error(f"未预期的构建错误: {type(exc).__name__}: {exc}")
        return EXIT_BUILD


if __name__ == "__main__":
    raise SystemExit(main())
