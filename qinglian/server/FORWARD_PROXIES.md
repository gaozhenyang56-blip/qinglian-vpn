# 面板生成 SOCKS5 / HTTP 与其他独立节点

本功能由 OpenAI Codex（AI）依维护者需求开发。

在 HTTPS 面板打开 **轻连 App → 节点 → 生成代理 / 独立节点**，选择所属账号、协议、额度 MiB 和备注，点击生成。账号须已启用，并已在 App 中完成永久域名记录告知和同意；管理员不能代替用户绕过告知。

可选择 SOCKS5、HTTP、VMess TLS、VLESS TLS、Trojan TLS、Shadowsocks、Hysteria2。新增的两个标准代理强制独立随机用户名/密码，SOCKS5 仅支持 TCP；HTTP 支持 HTTPS CONNECT。每个连接使用独立端口及凭据，不改已有 App 或 x-ui 入站。

SOCKS5 和 HTTP 的代理连接本身不加密，用户名/密码认证不等于 TLS。请在可信网络或已有安全隧道中使用。HTTP CONNECT 中 HTTPS 站点仍执行站点 TLS 校验。配置给出真实源站及端口，不能通过普通 CDN 转发；运营商无法到达源站/端口时，需要可达线路或使用受支持的加密通道。

生成后可查看服务器、端口、用户名，主动显示密码，复制标准连接 URI，或下载 JSON（包含标准代理字段、URI及原生客户端配置）。JSON/URI 都含密码，应私下保存。节点列表仅显示元数据；管理员通过 HTTPS 同源请求查看有效导出节点的凭据。过期、撤销、耗尽、账号停用或撤回告知后不再提供凭据。

所有协议共用原有额度规则：每个账号每周一 UTC 00:00 重置 256 GiB **分配额度**，生成时扣除分配量，节点创建后 7 天过期，撤销不退分配量。累计真实用量与分配额分开；原每用户 8 个/总 16 个有效节点上限和主连接、访客限制保留。参数不变的失败重试复用同一幂等键，不重复扣额；更换参数是新的分配请求。

生成后的端口由原导出守护进程管理，沿用真实入站流量统计、到期/耗尽/撤销停用、私网出站拦截和已告知的域名统计。HTTP 日志中的 URL 仅提取主机名，不保存路径、查询参数或 URL 内的凭据。不会把完整 HTTP 请求或 HTTPS 内容写入历史记录。

API（与原面板登录相同的 base path）：

- `POST xui/qinglian/exports`：管理员同源 HTTPS 请求，`userId`、`requestId`（UUID）、`protocol`、`sizeMiB`、`remark`。账号 App 原 `POST api/v1/exports/nodes` 也接受新增协议，但不能用 `userId` 冒充其他用户。
- `GET xui/qinglian/exports/:id/profile`：管理员 HTTPS + `X-Requested-With: XMLHttpRequest`。尚未就绪返回 202；有效返回 200 和不含服务端入站配置的 profile；失效返回 410；账号或告知失效返回 403。
- 原列表与撤销接口继续使用；列出节点不会泄漏连接凭据。

这次扩展的是面板生成和导出，不宣称各端 App 主连接已支持 SOCKS5/HTTP，也不改变旧节点和客户端版本。自托管代码不含可用生产节点或管理凭据。
