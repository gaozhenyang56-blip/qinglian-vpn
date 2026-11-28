# 轻连 Windows

支持关于页导入轻连面板服务器，或使用构建时内置默认。部署、构建和账号/隐私边界见 [自托管文档](../selfhost/README.md)。

## Windows preview8：Codex 侧边浏览器直连

连接页开启 TUN，在 ChatGPT 页勾选“自动识别 Codex/ChatGPT 浏览器 PID”后重新连接。然后完全退出 Codex/ChatGPT，选择其 exe，点击“为 TUN 浏览器直连启动”。默认关闭，不强杀用户程序；已经运行的实例可能忽略新参数。

采用浏览器原生 PAC + TUN PID 识别。固定本地 PAC 将 OpenAI、ChatGPT、oaistatic、oaiusercontent、Auth0 域名送到本地代理（没有 DIRECT 兜底），普通网页使用 DIRECT。TUN 初始全部代理，只有本地 PAC 已被加载，且连接所属的网络服务 PID / Windows 用户 / 安装路径 / 父进程 PAC 启动参数匹配时才直连，其他程序继续代理。PID 重启后重新识别，不手动填写数字。

启动只为该实例移除继承的显式代理环境，并设置 `--proxy-pac-url=http://127.0.0.1:端口/随机值/browser.pac --disable-quic`。保留 ECH、TLS 证书校验、沙箱，不解密 TLS 或读取网页首包。浏览器 UDP 443 回退 TCP；其他 UDP 仍代理。仅识别当前 Windows 用户在 Program Files/WindowsApps 安装的 OpenAI Codex/ChatGPT，其他安装路径保持代理。

连接期间临时关闭本用户系统代理/PAC，让 TUN 获得原始连接 PID；断开、退出或崩溃后恢复原值。其他软件改过的代理配置不会被覆盖。“恢复全部代理”关闭已有直连连接，新连接恢复代理，不重启整个 VPN；重新开启需重连。该模式不是断网保护。

PID 和聚合计数仅本机显示；PAC 不记录或上传请求。网页直连数据不会计入 VPN 服务器流量。主要由 OpenAI Codex（AI）依维护者需求开发。

引擎 `browser_tun/` 使用 Go 1.23.12、`GOOS=windows GOARCH=amd64 GOAMD64=v1 CGO_ENABLED=0`、`-trimpath -buildvcs=false -ldflags="-s -w -buildid="` 构建，并按 `browser_pins.py` 的固定 SHA256 校验后提权运行。底层 tun2socks v2.6.0、Wintun 0.14.1 及既有核心锁定；不开放任意命令、目的路由或远程 PAC 输入。
