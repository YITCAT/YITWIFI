# YITWIFI

> 开源社 (Kaiyuanshe) 开发

YIT 校园网 (Dr.COM) 自动登录工具 —— 可移植、零配置分发。

## 快速开始

```bash
# 1. 复制 .env.example 并填入学号密码
cp .env.example .env
# 编辑 .env 填入你的账号密码

# 2. 登录
python main.py
```

## 使用方式

```
python main.py [选项]

选项:
  -u, --username    登录账号（优先级 > .env）
  -p, --password    登录密码（优先级 > .env）
  -d, --daemon      守护模式，断线自动重连
  -i, --interval    守护模式检测间隔（秒，默认 30）
  --debug           显示调试信息
```

### 单次登录

```bash
python main.py
python main.py -u 学号 -p 密码
```

### 守护模式（断线自动重连）

```bash
python main.py -d
python main.py -d -i 60    # 每 60 秒检测一次
```

## 分发给他人

编译后的 exe **不含任何凭证**，分发安全：

```
yitwifi/                  # 整个文件夹发给同学（不是单个 exe）
├── yitwifi.exe
├── 其他_pyinstaller生成文件
└── .env                   # 同学自己创建
```

1. 运行 `python build.py`，产物在 `dist/yitwifi/`
2. 将**整个 `yitwifi` 文件夹**打包发给同学
3. 同学在文件夹内创建自己的 `.env` 即可使用

### 关于杀软误报

`python build.py` 使用 **单目录模式**（`--onedir`）而非单文件模式，大幅降低杀软误报的概率。

PyInstaller 打包的 exe 被报毒是**行业通用问题**（你自己搜 "PyInstaller false positive"），原因：
- 无数字签名证书（个人开发者买不起）
- 免杀特征库中不包含 PyInstaller 特征

如果仍然被拦截，请在杀软中添加 `yitwifi` 文件夹为**排除项**。本程序只发 HTTP 请求，不读写注册表、不注入进程、不上传文件。

## 凭证优先级

命令行 `-u/-p` > 环境变量 `YIT_USERNAME/YIT_PASSWORD` > exe 同目录 `.env` > 手动输入

## 自定义网关

如果你的学校使用不同的 Dr.COM 网关，在 `.env` 中设置：

```env
YIT_GATEWAY=你的网关IP
```

默认 `10.10.10.5`（YIT 校园网）。

## 项目结构

```
├── yit/
│   ├── cli.py        # CLI 入口与日志初始化
│   ├── config.py     # 网关/凭证/URL 动态获取
│   ├── network.py    # 本机 IP + 连通性检测
│   ├── login.py      # 登录 + seed 文件
│   └── daemon.py     # 守护模式
├── main.py           # 兼容入口（转发到 yit.cli.main）
├── build.py          # 编译脚本
└── .env.example      # 凭证模板
```

## 编译

```bash
python build.py          # 输出 dist/yitwifi.exe
python build.py --clean  # 仅清理构建产物
```

## 工作原理

1. 访问登录页面，提取动态校验参数
2. 子进程/线程发起登录，主进程展示等待动画
3. 解析 JSONP 响应，自动翻译错误消息
4. 守护模式下无限重试，断线自动重连
5. 校园网下发 seed 文件时保存至 `~/.yitwifi/seed`

## 依赖

- Python 3.9+
- requests
- PyInstaller（仅编译时需要）

```bash
pip install requests pyinstaller
```