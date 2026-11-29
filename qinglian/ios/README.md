# 轻连 iOS 1.0.0-preview1

原生 SwiftUI iPhone/iPad 客户端（iOS 17+、arm64），主要由 OpenAI Codex（AI）依维护者需求开发。采用系统 Packet Tunnel + 固定 sing-box 1.14.6；GPL-3.0，第三方组件保留原作者及许可证。

首版包括：轻连面板服务器 JSON 导入、可内置默认面板、VMess/VLESS/Trojan/Shadowsocks 兼容通道、HY2 保守加速、规则/全局、原生材质玻璃和系统/亮/暗主题、账号登录/注册及明确的永久域名记录告知、访客单次64GiB、服务端额度与累计用量。账号按服务器隔离保存在 Keychain；不读取IMEI，不上传密码日志。账号与访客沿用原服务器API/配额，不替换节点。

HY2中Google/GitHub头像和OpenAI相关域名经兼容通道，UDP443经兼容通道；不关闭TLS/ECH，不承诺运营商UDP一定可用。iOS扩展有内存限制，首版不启用Android的激进参数/多HY2。只有经本地核心代理完成真实1字节服务端验证后，才报告隧道启动成功。每15秒沿用原会话续租，连续三次失败停止；不反复创建访客会话。

规则模式内置固定版本的大陆域名/IP集合，绕过大陆和私网。非TLS/安全字段不会静默放宽；不支持旧alterId、XTLS/Reality、gRPC及TCP HTTP伪装；Shadowsocks首版仅原生TCP，不支持额外TLS/WS包装，请使用面板的WSS兼容通道。普通iOS侧载不提供Android式任意App黑白名单；首版不提供App内节点导出或代码热更新，不开启自动按需连接，请从App手动连接。旧版本安装/签名失效后需要重新签名。

## 下载与安装

发布的 `Qinglian-1.0.0-preview1-ios-arm64-unsigned-resign.ipa` 是真实设备构建、包含完整VPN扩展的待重签包，**不是已签名可直接安装包**。先按 [证书签名教程](SIGNING.md) 完成签名。不得把单纯构建成功当作iPhone现场VPN验收；实际安装与联网需要你的证书权限和真机复测。

## 自行构建

在macOS/Xcode（iOS17+ SDK）上安装Python3、Go1.26.0后运行：

```sh
bash qinglian/ios/Scripts/build.sh
```

脚本验证固定摘要XcodeGen2.44.1及大陆规则，Go依赖固定go.mod/go.sum，gomobile固定0.1.13；运行Swift安全/多协议转换测试及本地核心配置检查、构建iPhone和模拟器，并检查IPA内arm64主程序、Packet Tunnel扩展、规则和无证书/私钥。输出到`build/delivery/`。

公开构建不内置服务器凭据，首次导入面板“导出客户端服务器配置”JSON。维护仓库可通过显式工作流恢复原内置App bootstrap（无管理员账号/SSH/签名材料）；这些生成文件被Git忽略。自定义内置：先用`Scripts/embedded.py /私有bootstrap目录`读取包含profile.json和公开CA的本地资产，再构建。不要把接入码、账号会话、证书私钥放入Git。

设备标识是Keychain中的应用随机ID，不是硬件级不可变标识。更换签名团队、删除Keychain或抹除设备可能改变它；描述文件过期/撤销会影响运行。iOS出站由Network Extension管理，不修改系统根证书、解密HTTPS或移除系统保护。
