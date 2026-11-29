import Foundation
import Combine
import NetworkExtension

@MainActor final class AppModel: ObservableObject {
    @Published var serverName = "尚未配置服务器"
    @Published var accountName = "访客"
    @Published var message = "导入轻连面板的服务器配置后连接"
    @Published var busy = false
    @Published var state: NEVPNStatus = .disconnected
    @Published var online = "待接入"
    @Published var remaining = "待接入"
    @Published var sessionUsage = "连接后显示"
    @Published var cumulative = "待刷新"
    @Published var exportRemaining = "待刷新"
    @Published var accelerated = false
    @Published var rule = true
    @Published var consent = false
    var bootstrap: Bootstrap?
    private var token: String?
    private var manager: NETunnelProviderManager?
    private var observer: NSObjectProtocol?
    private var polling: Task<Void,Never>?
    var active: Bool { [.connected,.connecting,.reasserting,.disconnecting].contains(state) }
    var statusText: String { switch state { case .connected:return "已连接"; case .connecting,.reasserting:return "连接中"; case .disconnecting:return "正在断开"; default:return "未连接" } }
    init() {
        do {
            if let data = Vault.read("server") { try setServer(ServerBundle.parse(data), save: false) }
            else if let url = Bundle.main.url(forResource: "embedded", withExtension: "json"), let data = try? Data(contentsOf: url), let s = try? ServerBundle.parse(data) { try setServer(s, save: false) }
        } catch { message = ClientError(code: "I-SERVER").localizedDescription }
        observer = NotificationCenter.default.addObserver(forName: .NEVPNStatusDidChange, object: nil, queue: .main) { [weak self] _ in Task { @MainActor in self?.vpnChanged() } }
        Task {
            let managers = try? await NETunnelProviderManager.loadAllFromPreferences()
            manager = managers?.first(where: { ($0.protocolConfiguration as? NETunnelProviderProtocol)?.providerBundleIdentifier == Bundle.main.bundleIdentifier! + ".PacketTunnel" }); state = manager?.connection.status ?? .disconnected
            await refresh()
        }
        polling = Task { [weak self] in
            while !Task.isCancelled { try? await Task.sleep(nanoseconds: 15_000_000_000); guard let self = self else { return }; await self.refresh() }
        }
    }
    private func vpnChanged() {
        let before = state; state = manager?.connection.status ?? .disconnected
        if state == .connected { message = "代理链路已验证" }
        else if state == .disconnected && before == .connecting { message = "VPN 启动未完成，请检查签名权限或尝试兼容通道 [I-START]" }
        else if state == .disconnected { message = "已断开" }
    }
    func setServer(_ bundle: ServerBundle, save: Bool = true) throws {
        guard !active else { throw ClientError(code: "I-DISCONNECT") }
        try bundle.profile.validate()
        if save { try Vault.write("server", JSONEncoder().encode(bundle)) }
        bootstrap = bundle.profile; serverName = bundle.name; accountName = "访客"; token = nil
        if let data = Vault.read("account-" + bundle.profile.scope), let j = try? JSONSerialization.jsonObject(with: data) as? JSON, let t = j["token"] as? String { token = t; accountName = j["username"] as? String ?? "已登录" }
        message = "服务器配置已就绪"; online = "待刷新"; remaining = "待刷新"; sessionUsage = "连接后显示"
    }
    func importServer(_ url: URL) {
        perform {
            let access = url.startAccessingSecurityScopedResource(); defer { if access { url.stopAccessingSecurityScopedResource() } }
            let attributes = try FileManager.default.attributesOfItem(atPath: url.path)
            guard ((attributes[.size] as? NSNumber)?.intValue ?? 65537) <= 65536 else { throw ClientError(code: "I-SERVER") }
            try self.setServer(ServerBundle.parse(Data(contentsOf: url))); await self.refresh()
        }
    }
    private func api() throws -> PanelAPI {
        guard let b = bootstrap else { throw ClientError(code: "I-SERVER") }; return PanelAPI(b, device: try Vault.identity(), token: token)
    }
    func perform(_ work: @escaping @MainActor () async throws -> Void) {
        guard !busy else { return }; busy = true
        Task { do { try await work() } catch { message = (error as? ClientError ?? ClientError(code: "I-NETWORK")).localizedDescription }; busy = false }
    }
    func toggle() {
        if active { manager?.connection.stopVPNTunnel(); message = "正在断开"; return }
        perform {
            guard let b = self.bootstrap else { throw ClientError(code: "I-SERVER") }
            let m = self.manager ?? NETunnelProviderManager(); let proto = NETunnelProviderProtocol()
            proto.providerBundleIdentifier = Bundle.main.bundleIdentifier! + ".PacketTunnel"; proto.serverAddress = self.serverName
            proto.providerConfiguration = ["schema":1]; proto.disconnectOnSleep = false
            m.protocolConfiguration = proto; m.localizedDescription = "轻连 VPN"; m.isEnabled = true; m.isOnDemandEnabled = false
            do { try await m.saveToPreferences(); try await m.loadFromPreferences() } catch { throw ClientError(code: "I-SIGN") }
            self.manager = m
            let input = TunnelStart(bootstrap: b, device: try Vault.identity(), token: self.token, accelerated: self.accelerated, rule: self.rule)
            let text = String(data: try JSONEncoder().encode(input), encoding: .utf8)!
            do { try (m.connection as? NETunnelProviderSession)?.startTunnel(options: ["request":text as NSString]) } catch { throw ClientError(code: "I-SIGN") }
            self.state = m.connection.status; self.message = "正在分配节点并验证代理链路…"
        }
    }
    func auth(_ action: String, username: String, password: String) {
        guard !active else { message = "请先断开 VPN 再切换账号"; return }
        guard consent else { message = "请先阅读并同意域名记录告知"; return }
        perform {
            let a = try self.api(); defer { a.close() }
            let result = try await a.request("exports/" + action, body: ["username":username,"password":password,"historyConsent":"domains-permanent-v1"])
            guard let t = result["token"] as? String, t.range(of: "^[0-9a-f]{64}$", options: .regularExpression) != nil else { throw ClientError(code: "I-AUTH") }
            try Vault.write("account-" + a.bootstrap.scope, JSONSerialization.data(withJSONObject: ["token":t,"username":username]))
            self.token = t; self.accountName = username; self.message = "账号操作成功"; await self.refresh()
        }
    }
    func logout() {
        guard !active else { message = "请先断开 VPN"; return }
        perform {
            let a = try self.api(); defer { a.close() }; _ = try? await a.request("exports/logout", body: [:])
            try Vault.write("account-" + a.bootstrap.scope, nil); self.token = nil; self.accountName = "访客"; self.cumulative = "待刷新"; self.exportRemaining = "待刷新"; self.message = "已退出本机账号"
        }
    }
    static func bytes(_ value: Any?) -> String {
        guard let n = value as? NSNumber, n.int64Value >= 0 else { return "不可用" }; return ByteCountFormatter.string(fromByteCount: n.int64Value, countStyle: .binary)
    }
    func refresh() async {
        guard let a = try? api() else { return }; defer { a.close() }
        if let j = try? await a.request("online", bootstrapAuth: true), let n = j["online"] as? Int, n >= 0 { online = String(n) } else { online = "暂不可用" }
        if let j = try? await a.request("quota", bootstrapAuth: true), let total = j["total"] as? Int64, let up = j["upload"] as? Int64, let down = j["download"] as? Int64, total >= 0, up >= 0, down >= 0 { remaining = total == 0 ? "不限量" : Self.bytes(NSNumber(value: max(0, total - min(total,up) - min(total,down)))) } else { remaining = "暂不可用" }
        if token != nil, let q = try? await a.request("exports/quota") { cumulative = Self.bytes(q["cumulativeTotalBytes"]); exportRemaining = Self.bytes(q["remainingBytes"]) }
        if let s = manager?.connection as? NETunnelProviderSession, s.status == .connected {
            try? s.sendProviderMessage(Data("status".utf8)) { [weak self] data in
                guard let d = data, let j = try? JSONSerialization.jsonObject(with: d) as? JSON, let quota = j["quota"] as? JSON else { return }
                Task { @MainActor in self?.sessionUsage = Self.bytes(quota["usedBytes"] ?? quota["cumulativeTotalBytes"]) }
            }
        }
    }
}
