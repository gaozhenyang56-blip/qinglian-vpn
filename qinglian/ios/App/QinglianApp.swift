import SwiftUI
import UniformTypeIdentifiers

@main struct QinglianApp: App {
    @StateObject private var model = AppModel()
    @AppStorage("appearance") private var appearance = 0
    var body: some Scene { WindowGroup { RootView().environmentObject(model).preferredColorScheme(appearance == 1 ? .light : appearance == 2 ? .dark : nil) } }
}
struct RootView: View {
    @EnvironmentObject var model: AppModel
    @State private var importing = false
    @State private var username = ""
    @State private var password = ""
    @AppStorage("appearance") private var appearance = 0
    private var background: some View { LinearGradient(colors: [Color.cyan.opacity(0.18),Color.blue.opacity(0.06),Color.mint.opacity(0.16)], startPoint: .topLeading, endPoint: .bottomTrailing).ignoresSafeArea() }
    private func notice(_ text: String) -> some View { Text(text).font(.footnote).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
    var body: some View {
        TabView {
            NavigationStack {
                ScrollView {
                    VStack(spacing: 24) {
                        VStack(spacing: 16) {
                            Image(systemName: model.state == .connected ? "checkmark.shield.fill" : "shield.lefthalf.filled").font(.system(size: 58, weight: .light)).foregroundStyle(model.state == .connected ? Color.mint : Color.cyan).scaleEffect(model.state == .connected ? 1.06 : 1).animation(.spring(), value: model.state)
                            Text(model.statusText).font(.title2.bold())
                            Text(model.serverName).foregroundStyle(.secondary)
                            Button(action: model.toggle) { Text(model.active ? "断开连接" : "连接 VPN").font(.headline).frame(maxWidth: .infinity).padding(.vertical, 10) }.buttonStyle(.borderedProminent).tint(model.active ? .secondary : .blue).disabled(model.busy)
                        }.padding(28).frame(maxWidth: .infinity).background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 28))
                        VStack(spacing: 18) {
                            Picker("通道", selection: $model.accelerated) { Text("兼容").tag(false); Text("HY2 加速").tag(true) }.pickerStyle(.segmented)
                            Picker("模式", selection: $model.rule) { Text("规则").tag(true); Text("全局").tag(false) }.pickerStyle(.segmented)
                            notice("规则模式绕过大陆和私网；HY2 为低内存保守参数，部分服务通过兼容通道。修改选项需断开后重连。")
                        }.padding(22).background(.thinMaterial, in: RoundedRectangle(cornerRadius: 24)).disabled(model.active)
                        HStack { metric("在线设备",model.online); Divider(); metric("服务器剩余",model.remaining) }.frame(height: 76).padding().background(.thinMaterial,in:RoundedRectangle(cornerRadius:24))
                        notice(model.accountName == "访客" ? "访客连接每次 64 GiB，续租不重置额度，不记录域名。" : "当前账号：" + model.accountName)
                        LabeledContent("服务端累计用量", value: model.sessionUsage).font(.footnote)
                        notice(model.message).accessibilityIdentifier("statusMessage")
                    }.padding(20)
                }.background(background).navigationTitle("轻连").toolbar { Button { Task { await model.refresh() } } label: { Image(systemName:"arrow.clockwise") } }
            }.tabItem { Label("连接",systemImage:"network") }
            NavigationStack {
                Form {
                    Section("当前账号：" + model.accountName) {
                        TextField("用户名",text:$username).textInputAutocapitalization(.never).autocorrectionDisabled()
                        SecureField("密码",text:$password)
                        Text(historyConsent).font(.footnote)
                        Toggle("我已阅读并同意以上告知",isOn:$model.consent)
                        HStack { Button("登录") { model.auth("login",username:username,password:password); password = "" }; Spacer(); Button("注册") { model.auth("register",username:username,password:password); password = "" }; Spacer(); Button("退出",role:.destructive,action:model.logout) }.disabled(model.busy || model.active)
                    }
                    Section("服务端统计") { LabeledContent("累计流量",value:model.cumulative); LabeledContent("本周剩余导出额度",value:model.exportRemaining); notice("导出额度与 VPN 剩余流量分别统计。独立节点导出可在面板操作；本版暂不提供 App 内导出。") }
                    Section { notice("同一账号可用于多设备；iOS 使用 Keychain 保存的应用设备标识，不读取 IMEI。更换签名团队、抹除设备等操作可能改变标识，不能保证硬件级唯一。") }
                    Section { notice(model.message) }
                }.navigationTitle("账号").refreshable { await model.refresh() }
            }.tabItem { Label("账号",systemImage:"person.crop.circle") }
            NavigationStack {
                Form {
                    Section("轻连服务器") { Text(model.serverName); Button("导入面板服务器配置") { importing = true }.disabled(model.active); notice("在轻连面板导出服务器 JSON 后导入。不支持任意第三方节点订阅，切换服务器前先断开。") }
                    Section("外观") { Picker("主题",selection:$appearance) { Text("跟随系统").tag(0); Text("亮色").tag(1); Text("暗色").tag(2) } }
                    Section("iOS 平台") { notice("使用系统 Packet Tunnel VPN。普通侧载安装不提供 Android 式任意 App 黑白名单；未启用自动按需连接，请从轻连手动连接。") }
                    Section { notice(model.message) }
                }.navigationTitle("设置")
            }.tabItem { Label("设置",systemImage:"slider.horizontal.3") }
            NavigationStack {
                List {
                    Section { Label("轻连 VPN",systemImage:"leaf.fill").font(.title2); Text("iOS 1.0.0-preview1"); Text("原生 SwiftUI · sing-box 1.14.6") }
                    Section("安装与签名") { notice("本包须使用支持 packet-tunnel-provider 的证书和两份匹配描述文件重签。仅成功安装不代表已获得 VPN 权限；签名失效后需重新签名。") }
                    Section("开源与开发说明") { Text("主要由 OpenAI Codex（AI）依维护者需求开发。GPL-3.0，第三方组件保留原作者与许可证。"); Link("源代码与签名教程",destination:URL(string:"https://github.com/gaozhenyang56-blip/qinglian-vpn/tree/main/qinglian/ios")!); Text("连接需由你的设备实测；未在此 iPhone 上验收。") }
                }.navigationTitle("关于")
            }.tabItem { Label("关于",systemImage:"info.circle") }
        }.fileImporter(isPresented:$importing,allowedContentTypes:[.json],allowsMultipleSelection:false) { result in
            switch result { case .success(let urls): if let u = urls.first { model.importServer(u) }; case .failure: model.message = "未导入配置" }
        }
    }
    private func metric(_ title: String,_ value: String) -> some View { VStack(spacing:8) { Text(value).font(.headline).monospacedDigit(); Text(title).font(.caption).foregroundStyle(.secondary) }.frame(maxWidth:.infinity) }
}
