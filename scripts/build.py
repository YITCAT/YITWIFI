"""跨平台可执行文件构建工具（基于 PyInstaller）。

设计目标：

* 单一路径：build 只负责用 PyInstaller 构建原生可执行文件，不做 zipapp 等替代后端；
  项目运行时仍为零第三方依赖，PyInstaller 仅是构建工具。
* 统一日志：时间戳、级别、关键步骤、失败原因与输出路径，同时写控制台与日志文件。
* 明确 CLI：参数校验、执行进度、非零退出码、可预测的产物布局。
* 跨平台：Windows / macOS / Linux 同一流程，归档格式按系统选择。

退出码：
    0 成功；2 参数或环境校验失败；3 构建工具缺失；4 构建失败；5 产物异常。
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import platform
import re
import shutil
import subprocess
import sys
import tarfile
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
    "yit.http",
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


def _project_version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if match is None:
        raise BuildError("pyproject.toml 缺少 version 字段", EXIT_ARTIFACT)
    return match.group(1)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="build.py",
        description="YITWIFI 跨平台可执行文件构建（PyInstaller）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  python build.py                            # 构建到 dist/yitwifi/\n"
            "  python build.py --target both              # 额外生成 zip / tar.gz 归档\n"
            "  python build.py --dry-run --log-level DEBUG # 只打印计划，不写文件\n"
            "  python build.py --clean                    # 仅清理旧产物"
        ),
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
    required = ["main.py", "pyproject.toml", "ico.ico", ".env.example"]
    missing = [name for name in required if not (ROOT / name).is_file()]
    if not (ROOT / "yit").is_dir():
        missing.append("yit/")
    if missing:
        raise BuildError(f"缺少构建所需文件: {', '.join(missing)}", EXIT_USAGE)
    return output


def find_tool(logger: Logger | None, *, required: bool) -> list[str] | None:
    """定位 PyInstaller；返回可直接传给 subprocess 的命令前缀。"""
    executable = shutil.which("pyinstaller")
    if executable:
        return [executable]
    if importlib.util.find_spec("PyInstaller") is not None:
        return [sys.executable, "-m", "PyInstaller"]
    message = "未找到 PyInstaller，请先执行: pip install -e \".[dev]\""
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


def pyinstaller_command(args: argparse.Namespace, target_dir: Path) -> list[str]:
    """组装 PyInstaller 参数，不含工具前缀；供构建与 dry-run 共用。"""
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


def expected_executable(directory: Path, name: str) -> Path:
    """按平台返回预期可执行文件路径。"""
    suffix = ".exe" if sys.platform == "win32" else ""
    return directory / name / f"{name}{suffix}"


def build_executable(
    logger: Logger, args: argparse.Namespace, target_dir: Path
) -> Path:
    """调用 PyInstaller 构建，返回可执行文件所在目录。"""
    prefix = find_tool(logger, required=True)
    assert prefix is not None
    command = prefix + pyinstaller_command(args, target_dir)
    logger.debug("执行: " + " ".join(command))
    result = subprocess.run(command, cwd=str(ROOT), check=False)
    if result.returncode != 0:
        raise BuildError(
            f"PyInstaller 失败（退出码 {result.returncode}）: {' '.join(command)}",
            EXIT_BUILD,
        )
    inner = target_dir / args.name
    if not inner.is_dir():
        raise BuildError(f"未找到构建产物目录: {inner}", EXIT_ARTIFACT)
    program = expected_executable(target_dir, args.name)
    if not program.is_file():
        raise BuildError(f"未找到可执行文件: {program}", EXIT_ARTIFACT)
    return inner


def prepare_resources(logger: Logger, dist_dir: Path, version: str) -> None:
    """复制分发资源到产物目录。真实凭证 .env 永不进入产物。"""
    logger.info("准备分发资源")
    for name in ("README.md", ".env.example"):
        shutil.copy2(ROOT / name, dist_dir / name)
    program = expected_executable(dist_dir.parent, dist_dir.name)
    (dist_dir / "INSTALL.txt").write_text(
        f"YITWIFI {version}\n"
        f"========================================\n\n"
        f"进入本目录后运行:\n"
        f"  {program.name}\n\n"
        f"首次使用: 把 .env.example 复制为 .env 并填入校园网账号密码。\n"
        f"本程序运行时无需 Python 与第三方库。\n"
        f"请勿分发真实的 .env 文件。\n",
        encoding="utf-8",
    )
    logger.debug(f"资源已写入 {dist_dir}")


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


def report(logger: Logger, dist_dir: Path, program: Path, archive: Path | None) -> None:
    """输出可分发结果清单。"""
    files = [item for item in dist_dir.rglob("*") if item.is_file()]
    total = sum(item.stat().st_size for item in files)
    logger.info("构建完成，可分发结果如下:")
    logger.info(f"  可执行文件: {program}")
    logger.info(f"  分发目录  : {dist_dir}")
    if archive is not None:
        logger.info(f"  归档包    : {archive}  ({archive.stat().st_size / 1024:.1f} KiB)")
    logger.info(f"  文件数量  : {len(files)}")
    logger.info(f"  总大小    : {total / 1024:.1f} KiB")
    logger.info("  使用者: 解压后运行可执行文件，把 .env.example 复制为 .env 并填写账号")


def dry_run(logger: Logger, args: argparse.Namespace, version: str) -> None:
    """打印完整执行计划，不产生任何文件。"""
    logger.info("[dry-run] 以下操作不会写入磁盘")
    logger.info(f"[dry-run] 1/5 环境与参数校验: target={args.target}")
    logger.info(f"[dry-run] 2/5 清理 {args.output.expanduser().resolve()} 与 {ROOT / 'build'}")
    logger.info("[dry-run] 3/5 准备 README.md、.env.example 与 INSTALL.txt")
    tool = find_tool(logger, required=False) or ["pyinstaller"]
    command = " ".join(tool + pyinstaller_command(args, Path("dist")))
    logger.info(f"[dry-run] 4/5 调用 {command}")
    logger.info(
        f"[dry-run] 5/5 收集到 {args.name}/"
        + (" 并生成归档包" if args.target in ("archive", "both") else "")
    )
    logger.info(f"[dry-run] 项目版本: {version}")


def run(args: argparse.Namespace, logger: Logger) -> int:
    output = validate(args)
    version = _project_version()

    if args.clean:
        clean_outputs(logger, output)
        logger.info(f"仅清理模式完成: {output}")
        return EXIT_OK

    if args.dry_run:
        dry_run(logger, args, version)
        return EXIT_OK

    steps = ["环境检查", "清理旧产物", "资源准备", "执行构建", "收集产物", "生成归档"]
    logger.info(f"开始构建 YITWIFI {version} | 目标={args.target}")
    logger.info(f"输出根目录: {output}")

    logger.info(f"[1/6] {steps[0]} ...")
    logger.info(f"  Python {sys.version.split()[0]} / {platform.system()} {platform.machine()}")
    find_tool(logger, required=True)
    logger.info("[1/6] 环境检查 [OK]")

    logger.info(f"[2/6] {steps[1]} ...")
    clean_outputs(logger, output)
    logger.info("[2/6] 清理旧产物 [OK]")

    logger.info(f"[3/6] {steps[2]} ...")
    dist_dir = output / args.name
    dist_dir.mkdir(parents=True, exist_ok=True)
    prepare_resources(logger, dist_dir, version)
    logger.info("[3/6] 资源准备 [OK]")

    logger.info(f"[4/6] {steps[3]} ...")
    build_dir = ROOT / "build" / "pyinstaller-dist"
    inner = build_executable(logger, args, build_dir)
    logger.info(f"[4/6] {steps[3]} [OK]")

    logger.info(f"[5/6] {steps[4]} ...")
    for item in inner.iterdir():
        target = dist_dir / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        else:
            shutil.copy2(item, target)
    program = expected_executable(output, args.name)
    if not program.is_file():
        raise BuildError(f"未找到可执行文件: {program}", EXIT_ARTIFACT)
    if sys.platform != "win32":
        program.chmod(0o755)
    logger.info("[5/6] 收集产物 [OK]")

    archive: Path | None = None
    if args.target in ("archive", "both"):
        logger.info(f"[6/6] {steps[5]} ...")
        archive = make_archive(logger, output, dist_dir, version)
        logger.info("[6/6] 生成归档包 [OK]")
    else:
        logger.info("[6/6] 生成归档包 [跳过，--target dir]")

    report(logger, dist_dir, program, archive)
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
