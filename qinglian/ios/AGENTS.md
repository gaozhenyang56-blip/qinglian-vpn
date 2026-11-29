# 轻连 iOS

用户授权独立iPhone/iPad原生客户端，交付IPA并教证书签名。主要由AI开发的说明保留。先读本目录README.md和SIGNING.md，以及维护仓库最新HANDOFF。

版本独立，首版1.0.0-preview1、build1；不要变更Android/Windows/Ubuntu签名或版本。只有真正arm64设备App+PacketTunnel.appex完成构建、Swift/本地核心测试与IPA结构检查后才能称为IPA交付。未提供用户的Apple证书和设备，不得宣称真机已安装或VPN已验收。

默认交付待重签unsigned-resign.ipa，名字和界面/文档要明确。签名服务必须保留两个目标的packet-tunnel-provider权限及匹配描述文件；不能删除扩展、篡改权限绕过签名限制或声称免费通配符能赋予VPN能力。只有本地resign.py或用户既有服务使用证书/私钥，绝不上传私钥/密码、保存Git或用于其他端。仅需要主App与扩展权限，没有App Groups依赖。

API采用用户原面板bootstrap和ServerBundle格式；公开源码不内置真实接入码。生成Resources/embedded.json、证书和profile保持忽略，显式维护构建可用现有固定SSH工作流读取App bootstrap/公开CA，但不能操作节点或替换服务器。账号Keychain按服务器隔离，密码不持久保存，账户域名永久保留告知必须明确同意。

Go核心固定sing-box1.14.6、Go1.26.0、gomobile0.1.13、go.mod/go.sum与低内存/QUIC/gVisor构建；第三方许可证须随包。只暴露窄接口，不增加任意shell/桥接/SSH/动态代码入口。Go ppof链接使用原上游的-checklinkname=0，不等于取消iOS或TLS保护。

完整Tunnel启动经真实本地HTTP CONNECT代理验证1字节后才成功；不能把直连HTTPS检查算作VPN验证。启动应有界，后台续租沿用原guest，节点revision变更/额度耗尽或连续3次失败应停止，不能重置配额或显示伪造统计。网络接口使用Swift getifaddrs/NWPath，不依赖iOS限制的路由表枚举；服务端/节点TLS严格校验，用户私有CA只限对应API或节点，不安装系统根CA。

首版iOS17+，没有普通App任意应用黑白名单、自动按需连接、App内节点导出/代码热更新/激进HY2/双通道；不要造出无效开关。Shadowsocks仅原生TCP，不把其TLS/WS伪装误转成支持。域名引导DNS必须直达，不能把代理服务器域名解析依赖于该代理本身。HY2头像/OpenAI兼容规则与UDP443兼容出口保留。
