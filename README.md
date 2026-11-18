# 🐱 YITWIFI

> 你的 README 就是你软件的脸面，所以别糊弄它。

## 💡 亮点

- 把校园网那套繁琐的 web 登录，缩成一条命令
- 敲一下回车就登录成功
- 运行时零第三方依赖，全是标准库
- 守护模式挂着保活，掉线自动重连、出错一直重试
- 一个 exe 丢给别人，对方不用装 Python

## 🔭 概览

校园网每次上网都要开浏览器、输账号密码、点登录，断线了还得再来一遍。YITWIFI 把这件事变成命令行里的一句话：跑一下就登录，想一直挂着就用守护模式让它自己盯着。

程序强制直连网关、绕过系统代理，所以 Clash 那类 TUN 模式劫持网关导致的「一直正在连接校园网」也不会踩到。账号密码只写进 `.env`，日志里一律脱敏，打包时真实 `.env` 不会被带进去。

## 👥 作者

由 **YITCAT** 开发和维护。项目地址：[github.com/YITCAT/YITWIFI](https://github.com/YITCAT/YITWIFI)。

## 🎉 用法

```bash
python main.py            # 登录一次就退出
python main.py -d         # 守护模式，掉线自动重连
python main.py -d -i 60   # 60 秒查一次（默认 30）
python main.py --debug    # 看调试输出
```

已经在线的时候再跑一次，会提示「已连接校园网」然后退出，不会把当前会话踢掉——登录流程会先发登出请求，对在线会话等于自己踢自己。

可用参数：`-u` 账号、`-p` 密码（不建议写命令行，进程列表里能看到）、`-d` 守护模式、`-i` 检测间隔、`--debug`。

### 配置 `.env`

把 `.env.example` 复制成 `.env`，填上账号密码：

```env
YIT_USERNAME=学号
YIT_PASSWORD=密码
YIT_GATEWAY=10.10.10.5   # 可选，默认就是这个
```

读取顺序：命令行参数 > `YIT_USERNAME` / `YIT_PASSWORD` 环境变量 > `.env` > 手输。网关带不带 `http://`、带不带端口都能认。日志在 `~/.yitwifi/` 下，密码一律写成 `***`。

### 开了代理 / VPN 连不上？

程序已经强制直连网关。还不行的话：关掉 TUN，或者在代理里给 `10.10.10.5` 加条直连规则（Clash 里写 `IP-CIDR,10.10.10.5/32,DIRECT`，放代理规则前面）。

## 🛠️ 安装

需要 Python 3.9 及以上。运行时零依赖，不用装任何第三方包。

```bash
git clone https://github.com/YITCAT/YITWIFI.git
cd YITWIFI
copy .env.example .env    # Linux/macOS: cp .env.example .env
# 编辑 .env 填入账号密码
python main.py
```

### 打包成 exe（别人不用装 Python）

打包需要 PyInstaller，只在打包时用，不进运行时：

```bash
pip install -e ".[dev]"
python build.py             # 出 dist/yitwifi.exe
```

把 exe 和旁边的 `.env.example` 一起拷给别人，对方把 `.env.example` 改名成 `.env`、填好账号就能双击运行。真实 `.env` 不会被打进包里。

其他命令：`python build.py --clean` 清旧产物，`python build.py --target archive` 顺手打个 zip，`python build.py --dry-run` 只看计划。

## 💬 反馈与贡献

有 bug 或者想要新功能，去 [Issues](https://github.com/YITCAT/YITWIFI/issues) 提一个；想聊点什么开个 Discussion。有想法欢迎来改，PR 直接提。

跑测试：

```bash
python -m unittest discover -s tests -v
```

63 个测试，跑完 `OK` 就没问题。
