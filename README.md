# YITWIFI

> 开源社 (Kaiyuanshe) 开发

YIT 校园网 (Dr.COM) 自动登录工具 —— 多进程 + 自动重试 + 守护模式。

## 快速开始

```bash
# 1. 创建 .env 写入账号密码
echo USERNAME=你的学号 > .env
echo PASSWORD=你的密码 >> .env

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

## 凭证优先级

命令行参数 `-u/-p` > 环境变量 `YIT_USERNAME/YIT_PASSWORD` > `.env` 文件 > 手动输入

## 项目结构

```
YITWIFI/
├── yit/                  # 核心模块
│   ├── __init__.py       # 公共 API
│   ├── config.py         # 常量 + 凭证加载
│   ├── network.py        # IP / 连通性检测
│   ├── login.py          # 登录 + seed 文件处理
│   └── daemon.py         # 守护模式循环
├── main.py               # CLI 入口
├── build.py              # 编译脚本
├── .env.example          # 凭证模板（不入库）
└── .gitignore
```

## 编译为 exe

```bash
python build.py          # 输出 dist/yitwifi.exe
python build.py --clean  # 仅清理构建产物
```

## 工作原理

1. 获取登录页面，提取动态校验参数（rcn、program_index 等）
2. 子进程发起登录请求，主进程展示等待动画
3. 解析 JSONP 响应，识别成功/失败
4. 失败时自动重试（最多 3 次），匹配错误消息
5. 校园网下发 seed 文件时自动保存至 `~/.yitwifi/seed`

## 依赖

- Python 3.9+
- requests
- PyInstaller（仅编译时需要）

```bash
pip install requests pyinstaller
```