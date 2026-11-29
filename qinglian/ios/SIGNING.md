# iPhone 证书签名与侧载

先下载Release中的`*-unsigned-resign.ipa`。它不能直接安装；需要签名服务提供的证书/描述文件，或者自己的付费Apple Developer账号。不要把.p12私钥、证书密码、Apple ID密码上传到公开仓库或发给陌生签名网站。

## 已有签名服务：最适合Windows/iPhone用户

把下面这段要求交给服务方确认：

> 我需要签一个带Packet Tunnel扩展的VPN App，必须保留com.apple.developer.networking.networkextension里的packet-tunnel-provider。请同时签主App和PlugIns/QinglianTunnel.appex，两者同团队。默认Bundle ID分别为com.gzy.qinglian.ios和com.gzy.qinglian.ios.PacketTunnel。如果改ID，扩展ID必须为新主ID加.PacketTunnel，需分别匹配描述文件；不能删除扩展或移除VPN权限。

1. 确认服务支持以上能力，并按其合法分发方式登记你的设备UDID（如需要）。仅有普通通配符描述文件不够。
2. 在服务已有的签名工具中导入此IPA、.p12及密码，并分别匹配主App和VPN扩展描述文件。如果工具仅允许一份通配符描述文件，先让服务方处理；不要勾“移除扩展/插件”“删除全部权限”。
3. 让服务方检查签名后主App与扩展的Network Extension权限均保留，再使用其正规安装方式安装。不同工具菜单不同，不能保证任意重签工具支持这种结构。
4. iOS提示需要时，在“设置→通用→VPN与设备管理”检查对应开发者或配置；开发签名若要求开发者模式，按系统提示在“设置→隐私与安全→开发者模式”开启。仅信任你确认过的签名服务，不要安装无关根证书。
5. 打开轻连，导入面板服务器JSON（内置版可直接使用），点连接并允许系统添加VPN配置。先试兼容通道，再试HY2。

“无法验证App/完整性无法验证”常见于证书撤销/过期、描述文件过期、UDID未登记或签名不匹配；请服务方重新核验。“能安装但VPN启动失败/I-SIGN”应重点检查两个目标的VPN权限和描述文件，不要通过关闭证书校验处理。

## 有Mac：本地签名，不上传私钥

准备同团队的有效.p12，以及两份包含packet-tunnel-provider的描述文件（开发、Ad Hoc或适用分发方式，非仅App Store描述文件）。扩展Bundle ID必须为主App ID加`.PacketTunnel`。

1. 双击.p12导入macOS“钥匙串访问”，在本机输入证书密码，确认证书下有私钥。
2. 打开终端查找签名证书SHA1：

```sh
security find-identity -v -p codesigning
```

3. 在源码仓库运行，替换实际文件路径和40位SHA1：

```sh
python3 qinglian/ios/Scripts/resign.py \
  ~/Downloads/Qinglian-1.0.0-preview1-ios-arm64-unsigned-resign.ipa \
  --identity 这里填写证书40位SHA1 \
  --app-profile ~/Downloads/Qinglian.mobileprovision \
  --tunnel-profile ~/Downloads/QinglianTunnel.mobileprovision \
  --output ~/Downloads/Qinglian-signed.ipa
```

脚本只使用本机Keychain，检查有效期、签名证书与两份描述文件、显式Bundle ID、同团队与VPN权限，按需更新主/扩展ID，然后从内向外签名并校验。不会上传文件，不要求你在命令行写.p12密码，不会替你生成新的Apple证书。签名后生成的IPA才可交给Apple Configurator、Xcode的Devices窗口（支持的安装格式）或签名服务工具安装；仍需描述文件允许该设备和分发方式。

## 如果服务不支持VPN扩展

换支持这种扩展的签名服务，或者使用自己的付费Apple Developer账号生成匹配描述文件。单纯换工具/改后缀/重签不能获得Apple没有授予的权限；免费Apple ID重签通常不适用于此VPN扩展。

暂时可从App Store安装支持所选协议的代理客户端，再导入轻连面板导出的对应节点/兼容订阅；是否可下载取决于地区和客户端支持，订阅格式必须匹配。网页/PWA不能替代设备级VPN。

参考：[Apple配置Network Extension](https://developer.apple.com/documentation/xcode/configuring-network-extensions/)、[Packet Tunnel权限](https://developer.apple.com/documentation/networkextension/nepackettunnelprovider)、[签名嵌套代码](https://developer.apple.com/documentation/xcode/using-the-latest-code-signature-format)。
