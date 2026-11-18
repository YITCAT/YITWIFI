# YITWIFI

YIT 校园网（Dr.COM）自动登录与保活工具，由开源社（Kaiyuanshe）开发。

- **运行时零第三方依赖**：HTTP、配置解析、日志全部使用 Python 标准库。
- **两种运行方式**：单次登录，或守护模式断线自动重连、出错持续重试。
- **免 Python 分发**：用 PyInstaller 打出单个可执行文件，其他电脑无需安装 Python 即可运行。
- **凭证安全**：日志脱敏，真实 `.env`（含账号密码）永远不会进入构建产物。

## 快速开始

### 方式一：源码运行（需要 Python 3.9+）

```bash
git clone <仓库地址> && cd YITWIFI
copy .env.example .env        # Linux/macOS: cp .env.example .env
# 编辑 .env，填入你的学号和密码
python -m pip install -e .    # 运行时零依赖，仅注册 yitwifi 命令
python main.py                # 单次登录
```

### 方式二：可执行文件运行（无需安装 Python）

1. 从构建产物中取得 `yitwifi.exe`（Windows）及同目录的 `.env.example`。
2. 把 `.env.example` 复制为 `.env`，填入账号密码。
3. 双击或命令行运行 `yitwifi.exe` 即可。

## 用法

```
python main.py [选项]

  -u, --username    登录账号
  -p, --password    登录密码（不推荐，会暴露在进程列表中）
  -d, --daemon      守护模式，断线自动重连、出错持续重试
  -i, --interval    守护模式检测间隔（秒，默认 30）
  --debug           显示调试信息
```

```bash
python main.py                       # 单次登录：已在线则直接跳过，未登录则认证
python main.py -u 学号 -p 密码        # 兼容旧用法
python main.py -d -i 60              # 守护模式，每 60 秒检测一次
python main.py --debug               # 输出调试日志
```

单次登录时，如果当前已经联网，程序会直接提示"已连接校园网，无需重复登录"并退出，
不会再次发起认证（避免把在线会话踢掉）。守护模式则会持续监测，掉线后自动重连。

## 配置

凭证优先级：**命令行参数 > `YIT_USERNAME` / `YIT_PASSWORD` 环境变量 > `.env` > 交互输入**。
旧键 `USERNAME` / `PASSWORD` 仅从 `.env` 兼容读取。

```env
# .env
YIT_USERNAME=你的学号
YIT_PASSWORD=你的密码
YIT_GATEWAY=10.10.10.5          # 可选，默认 10.10.10.5，支持带 scheme/port
```

- 网关地址会自动归一化（`http://10.10.10.5`、`10.10.10.5:8080/` 均可）。
- 登录请求默认沿用 Dr.COM 网关要求的 GET 传参；若网关支持 POST，
  可设 `YIT_POST_LOGIN=1` 让密码只出现在请求体中。
- 打包后 `.env` 从**可执行文件同级目录**读取；开发时从项目根目录读取。
- 登录日志：`~/.yitwifi/login.log`（账号脱敏、密码一律记为 `***`）。
- 运行日志：`~/.yitwifi/app.log`。
- seed 文件：`~/.yitwifi/seed`（原子落盘、限制大小）。

### 代理 / VPN 环境（重要）

程序发往校园网关（如 `10.10.10.5`）的请求会**强制直连、绕过系统代理**，
以避免 Clash 等 TUN/全局代理拦截网关请求或上报假 IP（如 `198.18.0.1`）。
如果使用了代理软件，推荐二选一：

- 关闭 TUN / 全局模式；或
- 在代理规则中把网关加入直连，例如 Clash 规则：
  `IP-CIDR,10.10.10.5/32,DIRECT`（置于代理规则之前）。

## 构建可执行文件

需要构建依赖 `pyinstaller>=6.0`（仅构建期使用，不进入运行时）：

```bash
python -m pip install -e ".[dev]"
python build.py                        # 构建单文件 exe 到 dist/
python build.py --clean                # 仅清理旧构建产物
python build.py --clean --build        # 先清理再构建（推荐）
python build.py --target archive       # 额外生成 zip / tar.gz 归档包
python build.py --dry-run              # 只打印构建计划，不写文件
```

`build.py` 是转发壳，实现位于 `scripts/build.py`。主要参数：

- `--output DIR`：输出目录（默认 `dist/`）。
- `--name NAME`：产物名称（默认 `yitwifi`）。
- `--target dir|archive`：`dir` 仅单文件 exe；`archive` 额外打包归档。
- `--clean` / `--build`：清理与构建可单独或组合使用。
- `--log-level`、`--log-file`、`--no-log-file`：日志控制。

构建产物位于 `dist/`，包含单文件 exe、`README.md`、`.env.example`、`INSTALL.txt`；
**不含真实 `.env`**。使用者把 `.env.example` 复制为 `.env` 填好账号即可分发运行。

> 未签名可执行文件可能触发杀毒软件误报，将目录加入白名单即可。

## 开发与测试

```bash
python -m pip install -e ".[dev]"        # 或 make install
python -m unittest discover -s tests -v # 或 make test
python scripts/build.py --dry-run       # 或 make dry-build
python scripts/build.py                 # 或 make build
python build.py --clean                 # 或 make clean
```

## 项目结构

```
.
├── pyproject.toml        # 元数据、依赖、脚本入口
├── Makefile              # install / test / run / build / clean 快捷命令
├── main.py               # 兼容入口
├── build.py              # 兼容入口，转发到 scripts/build.py
├── yit/
│   ├── cli.py            # 参数解析、凭证提示、日志、主流程
│   ├── config.py         # 配置、凭证与 .env 解析（唯一规则来源）
│   ├── network.py        # 本机 IP 探测、网关探测、外网检测
│   ├── login.py          # Dr.COM 登录、JSONP 解析、seed 与日志
│   ├── daemon.py         # 守护状态机（可注入探测器，便于测试）
│   ├── banner.py         # YITCAT ASCII 标识与宽度/颜色适配
│   ├── http.py           # 基于 urllib 的会话（禁用代理直连网关）
│   └── console.py        # 编码回退、状态标记、等待动画
├── scripts/build.py      # PyInstaller 单文件构建实现
└── tests/                # unittest 回归测试（63 项）
```

## 终端显示

启动时输出 YITCAT FIGlet 标识（5 行 ASCII，字符集为空格、下划线、竖线、斜线和 `V`，
最大宽度 44 列）。终端宽度不足时降级为单行 `YITCAT`，不会错位。粗体单色，
仅在真实 TTY 下启用颜色；`NO_COLOR=1`、`TERM=dumb` 或输出重定向时自动退化为纯文本。

## 依赖与许可

- Python 3.9+；运行时零第三方依赖，全部基于标准库。
- 构建依赖：`pyinstaller>=6.0`；测试可选：`pytest>=8.0`（内置 `unittest` 亦可）。
- 全部依赖声明集中在 `pyproject.toml`。
