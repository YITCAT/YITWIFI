# YITWIFI

> 开源社 (Kaiyuanshe) 开发

YIT 校园网 (Dr.COM) 自动登录工具。完全重构后保留原有 CLI 与功能面，统一配置、依赖与构建入口。

## 快速开始

```bash
python -m pip install -e .          # 安装运行依赖
cp .env.example .env                # Windows: copy .env.example .env
# 编辑 .env 填入账号密码
python main.py                      # 或安装后直接运行 yitwifi
```

## 使用方式

```
python main.py [选项]

  -u, --username    登录账号
  -p, --password    登录密码（不推荐，会暴露在进程列表）
  -d, --daemon      守护模式，断线自动重连
  -i, --interval    检测间隔（秒，默认 30）
  --debug           显示调试信息
```

```bash
python main.py                       # 单次登录
python main.py -u 学号 -p 密码        # 兼容旧用法
python main.py -d -i 60              # 守护模式
```

## 配置

凭证优先级：**命令行 > `YIT_USERNAME` / `YIT_PASSWORD` 环境变量 > `.env` > 交互输入**。
旧键 `USERNAME` / `PASSWORD` 仅从 `.env` 兼容。

```env
YIT_USERNAME=学号
YIT_PASSWORD=密码
YIT_GATEWAY=http://10.10.10.5:8080   # 可选，支持带 scheme/port
```

网关归一化在 `yit.config.normalize_gateway` 中统一处理。登录请求默认沿用 Dr.COM 网关
要求的 GET 传参；若网关支持 POST，可用 `YIT_POST_LOGIN=1` 让密码只出现在请求体中。

登录日志写入 `~/.yitwifi/login.log`，账号脱敏、密码一律替换为 `***`；
seed 文件写入 `~/.yitwifi/seed`，原子落盘并限制大小。

## 项目结构

```
.
├── pyproject.toml        # 元数据、依赖、可选开发依赖、脚本入口
├── Makefile              # install/test/run/build/clean 快捷命令
├── main.py               # 兼容入口
├── build.py              # 兼容入口，转发到 scripts/build.py
├── yit/
│   ├── cli.py            # 参数解析、凭证提示、日志
│   ├── config.py         # 配置与凭证，唯一的规则来源
│   ├── network.py        # 本机 IP、网关探测、外网 HTTP 探测
│   ├── login.py          # Dr.COM 登录、JSONP 解析、seed 与日志
│   ├── daemon.py         # 守护状态机（可注入探测器，便于测试）
│   ├── banner.py         # YITCAT ASCII 标识与宽度/颜色适配
│   └── console.py        # 编码回退、状态标记、等待动画
├── scripts/build.py      # PyInstaller 构建实现
└── tests/                # unittest 回归测试
```

## 开发命令

```bash
python -m pip install -e ".[dev]"   # 或 make install（需激活环境）
python -m unittest discover -s tests -v
make test
python scripts/build.py --dry-run  # 只打印构建命令
python scripts/build.py            # 构建到 dist/yitwifi/
python build.py --clean            # 兼容旧命令
```

## 终端显示

启动时输出 YITCAT FIGlet 标识，字形与 mooc 项目的 `bootstrap.BANNER` 逐字符一致
（5 行 ASCII，字符集为空格、下划线、竖线、斜线和 `V`，最大宽度 44 列）。
终端宽度不足 44 列时降级为单行 `YITCAT`，不会换行错位。
粗体单色（中性灰），没有多色和额外装饰；颜色仅在真实 TTY 下启用，
`NO_COLOR=1`、`TERM=dumb` 或输出重定向时自动退化为纯文本。

## 分发

构建工具跨平台（Windows / macOS / Linux），参数明确，带时间戳日志、进度提示与
非零错误码。默认用标准库 `zipapp`，无需第三方库：

```bash
python build.py                                   # 生成 dist/yitwifi/ + yitwifi.pyz
python build.py --target both                     # 额外生成 zip / tar.gz 归档包
python build.py --mode pyinstaller --target both  # 可选：生成原生 exe
python build.py --dry-run --log-level DEBUG       # 只打印计划，不写文件
python build.py --clean                           # 仅清理旧产物
```

- `--output DIR` 指定输出根目录；`--name NAME` 指定产物名；`--log-file PATH` 指定日志。
- 分发目录含 `yitwifi.pyz`、启动脚本（`run.cmd` / `run.sh`）、`INSTALL.txt`、
  `README.md`、`.env.example`；**不含真实 `.env`**。
- 使用者把 `.env.example` 复制为 `.env` 并填入账号，运行 `run.cmd` / `run.sh`，
  或任意平台直接 `python yitwifi.pyz`。
- PyInstaller 属于可选构建工具，非运行时依赖；其产物无签名可能触发杀软误报，
  把整个目录加入排除项即可。

## 依赖

- Python 3.9+；运行时**零第三方依赖**，HTTP、日志、归档全部使用标准库
- 构建可选：`pyinstaller>=6.0`（生成原生 exe）；默认 zipapp 后端不需要它
- 测试可选：`pytest>=8.0`；内置 `unittest` 也可直接运行

全部依赖声明集中在 `pyproject.toml`。
