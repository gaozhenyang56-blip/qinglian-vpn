# iOS preview1 交付验证

设备 arm64 与模拟器完整构建、Swift 安全/五协议/规则与全局/HY2兼容配置、本地核心配置验证、实际 loopback HTTP CONNECT/TLS 与目标鉴权、证书描述文件校验测试和 IPA 结构检查均通过。

- 原内置面板构建：[46318792968](https://github.com/gaozhenyang56-blip/redmi-game-toolbox-port/actions/runs/46318792968)，源码3e93e33。
- 公开无服务器预设构建：[46318798733](https://github.com/gaozhenyang56-blip/qinglian-vpn/actions/runs/46318798733)，源码02cf0bd。两者App与扩展代码一致，构建时接入配置不同。
- 交付IPA来自原内置面板构建，发布在维护仓库；公开仓库提供对应源代码和签名教程。实际ZIP解压/CRC、主应用与扩展arm64、可执行权限、两个大陆规则集、内置bootstrap存在及不含.p12/签名描述文件均已复核。

IPA大小18,699,233字节，SHA256：`ce67f6e6e3408212b47d96bae7c0fc253fec5900eea43b46a685ad6563449040`。

这不是已签名可直接安装包。尚未使用用户的Apple证书/描述文件在其iPhone上安装或联网；编译成功和loopback测试不能冒充真机VPN验收。实际开启VPN取决于两份匹配描述文件的packet-tunnel-provider权限及设备允许范围。完整步骤见[SIGNING.md](SIGNING.md)。

官方内置面板版本：[IPA发布页](https://github.com/gaozhenyang56-blip/redmi-game-toolbox-port/releases/tag/qinglian-ios-v1.0.0-preview1)。
