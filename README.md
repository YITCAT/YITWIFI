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
yitwifi.exe         # 发给同学的 exe
.env                # 同学自己创建，放 exe 同目录
.env.example        # 模板（exe 已内置）
```

1. 运行 `python build.py` 编译 exe
2. 将 `dist/yitwifi.exe` 发给同学
3. 同学在同目录下创建自己的 `.env` 即可使用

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
│   ├── config.py     # 网关/凭证/URL 动态获取
│   ├── network.py    # 本机IP + 连通性检测
│   ├── login.py      # 登录 + seed 文件
│   └── daemon.py     # 守护模式
├── main.py           # CLI 入口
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