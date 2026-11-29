import Foundation
import Darwin
import NetworkExtension
import Network
import Qcore

final class TunnelHost: NSObject, QcoreHostProtocol {
    weak var provider: NEPacketTunnelProvider?
    private let lock = NSLock()
    private let monitor = Network.NWPathMonitor()
    private var current: Network.NWPath?
    init(_ provider: NEPacketTunnelProvider) {
        self.provider = provider; super.init()
        monitor.pathUpdateHandler = { [weak self] path in guard let self = self else { return }; self.lock.lock(); self.current = path; self.lock.unlock() }
        monitor.start(queue: DispatchQueue(label: "qinglian.path"))
    }
    func close() { monitor.cancel() }
    private func snapshot() -> Network.NWPath? { lock.lock(); defer { lock.unlock() }; return current }
    private func selected() -> Network.NWInterface? { let p = snapshot(); return p?.availableInterfaces.first(where: { p?.usesInterfaceType($0.type) == true && $0.type != Network.NWInterface.InterfaceType.loopback }) }
    func interfaceName() -> String { selected()?.name ?? "" }
    func interfaceIndex() -> Int32 { Int32(selected()?.index ?? 0) }
    func interfaceExpensive() -> Bool { snapshot()?.isExpensive ?? false }
    func interfaceConstrained() -> Bool { snapshot()?.isConstrained ?? false }
    func interfacesJSON() -> String {
        var list: UnsafeMutablePointer<ifaddrs>?
        guard getifaddrs(&list) == 0 else { return "[]" }; defer { freeifaddrs(list) }
        var items: [String:JSON] = [:]; var cursor = list
        while let entry = cursor {
            defer { cursor = entry.pointee.ifa_next }
            let record = entry.pointee; guard let address = record.ifa_addr, let mask = record.ifa_netmask else { continue }
            let family = Int32(address.pointee.sa_family); guard family == AF_INET || family == AF_INET6 else { continue }
            let name = String(cString:record.ifa_name); var text = [CChar](repeating:0,count:Int(NI_MAXHOST))
            guard getnameinfo(address,socklen_t(address.pointee.sa_len),&text,socklen_t(text.count),nil,0,NI_NUMERICHOST) == 0 else { continue }
            let host = String(cString:text).components(separatedBy:"%")[0]
            let prefix: Int
            if family == AF_INET { prefix = mask.withMemoryRebound(to:sockaddr_in.self,capacity:1) { $0.pointee.sin_addr.s_addr.nonzeroBitCount } }
            else { prefix = mask.withMemoryRebound(to:sockaddr_in6.self,capacity:1) { pointer in var raw = pointer.pointee.sin6_addr; return withUnsafeBytes(of:&raw) { $0.reduce(0) { $0 + $1.nonzeroBitCount } } } }
            let rawFlags = record.ifa_flags
            var flags = 0
            for (native, mapped) in [(IFF_UP,1),(IFF_BROADCAST,2),(IFF_LOOPBACK,4),(IFF_POINTOPOINT,8),(IFF_MULTICAST,16)] { if rawFlags & UInt32(native) != 0 { flags |= mapped } }
            var item = items[name] ?? ["Name":name,"Index":Int(if_nametoindex(record.ifa_name)),"MTU":1500,"Flags":flags,"Addresses":[String]()]
            var addresses = item["Addresses"] as? [String] ?? []; addresses.append(host + "/" + String(prefix)); item["Addresses"] = addresses; items[name] = item
        }
        guard let data = try? JSONSerialization.data(withJSONObject:Array(items.values)), let json = String(data:data,encoding:.utf8) else { return "[]" }; return json
    }
    func configureTunnel() throws {
        guard let provider = provider else { throw ClientError(code: "I-TUN") }
        let settings = NEPacketTunnelNetworkSettings(tunnelRemoteAddress: "127.0.0.1")
        settings.mtu = 1400
        let ipv4 = NEIPv4Settings(addresses: ["172.19.0.1"], subnetMasks: ["255.255.255.252"]); ipv4.includedRoutes = [.default()]; settings.ipv4Settings = ipv4
        let ipv6 = NEIPv6Settings(addresses: ["fdfe:dcba:9876::1"], networkPrefixLengths: [126]); ipv6.includedRoutes = [.default()]; settings.ipv6Settings = ipv6
        let dns = NEDNSSettings(servers: ["172.19.0.2"]); dns.matchDomains = [""]; dns.matchDomainsNoSearch = true; settings.dnsSettings = dns
        let semaphore = DispatchSemaphore(value: 0); var failed = false
        provider.setTunnelNetworkSettings(settings) { error in failed = error != nil; semaphore.signal() }
        guard semaphore.wait(timeout: .now() + 15) == .success, !failed else { throw ClientError(code: "I-TUN") }
    }
}

actor TunnelSession {
    let provider: PacketTunnelProvider
    let host: TunnelHost
    private var api: PanelAPI?
    private var core: QcoreEngine?
    private var lease: Task<Void, Never>?
    private var stopped = false
    private var revision = ""
    private var quota: JSON = [:]
    private var phase = "connecting"
    private let started = ProcessInfo.processInfo.systemUptime
    init(_ provider: PacketTunnelProvider, host: TunnelHost) { self.provider = provider; self.host = host }
    private func check() throws { if stopped || Task.isCancelled { throw CancellationError() }; if ProcessInfo.processInfo.systemUptime - started > 45 { throw ClientError(code: "I-TIMEOUT") } }
    private func nodeRevision(_ profile: JSON, accelerated: Bool) -> String {
        let base = String(describing: profile["revision"] ?? "")
        return base + (accelerated ? ":" + String(describing: (profile["acceleration"] as? JSON)?["revision"] ?? "") : "")
    }
    func start(_ input: TunnelStart) async throws {
        do {
            try input.bootstrap.validate()
            guard input.device.range(of: "^[0-9a-f]{64}$", options: .regularExpression) != nil else { throw ClientError(code: "I-DEVICE") }
            for _ in 0..<40 { if !host.interfaceName().isEmpty { break }; try await Task.sleep(nanoseconds: 100_000_000) }
            guard !host.interfaceName().isEmpty else { throw ClientError(code: "I-NETWORK") }; try check()
            let api = PanelAPI(input.bootstrap, device: input.device, token: input.token); self.api = api
            try await api.begin(); try check()
            var profile: JSON = [:]
            for _ in 0..<20 {
                profile = try await api.current("profile", body: ["labHy2":false,"cdnCompatibility":true]); try check()
                if profile["ready"] as? Bool == true { break }; try await Task.sleep(nanoseconds: 1_000_000_000)
            }
            let config = try NodeConfig.build(profile, accelerated: input.accelerated, rule: input.rule, resources: Bundle.main.resourceURL!)
            revision = nodeRevision(profile, accelerated: input.accelerated)
            let work = FileManager.default.temporaryDirectory.appendingPathComponent("qinglian-" + UUID().uuidString)
            try FileManager.default.createDirectory(at: work, withIntermediateDirectories: true, attributes: [.protectionKey:FileProtectionType.completeUntilFirstUserAuthentication, .posixPermissions:0o700])
            var error: NSError?
            guard let engine = QcoreNewEngine(host, work.path, &error) else { throw ClientError(code: "I-CORE") }; core = engine
            try await Task.detached { try engine.start(config) }.value; try check()
            let token = input.token ?? api.guest ?? ""
            let speed = input.bootstrap.origin.appendingPathComponent((input.token == nil ? "guest" : "exports") + "/speed").absoluteString + "?bytes=1"
            guard ProcessInfo.processInfo.systemUptime - started < 40 else { throw ClientError(code: "I-TIMEOUT") }
            try await Task.detached {
                var error: NSError?
                guard QcoreVerify(speed, token, input.device, input.bootstrap.caPem ?? "", &error) else { throw ClientError(code: "I-VERIFY") }
            }.value
            try check(); phase = "connected"; quota = profile["quota"] as? JSON ?? [:]
            lease = Task { [weak self] in
                var failures = 0
                while !Task.isCancelled {
                    do { try await Task.sleep(nanoseconds: 15_000_000_000) } catch { return }
                    guard let self = self else { return }
                    do { try await self.renew(input); failures = 0 }
                    catch { failures += 1; if failures >= 3 { await self.failed(); return } }
                }
            }
        } catch { await stop(); throw error }
    }
    private func renew(_ input: TunnelStart) async throws {
        try check(); guard let api = api else { throw ClientError(code: "I-LEASE") }
        let p = try await api.current("profile", body: ["labHy2":false,"cdnCompatibility":true]); try check()
        guard p["ready"] as? Bool == true, revision == nodeRevision(p, accelerated: input.accelerated) else { throw ClientError(code: "I-LEASE") }
        quota = try await api.current("quota")
        if input.token == nil, (quota["remainingBytes"] as? Int64 ?? 1) <= 0 { throw ClientError(code: "I-LEASE") }
    }
    private func failed() async { provider.cancelTunnelWithError(ClientError(code: "I-LEASE")); await stop() }
    func stop() async {
        stopped = true; phase = "stopped"; lease?.cancel(); lease = nil
        let engine = core; core = nil; await Task.detached { engine?.close() }.value
        if let api = api { await api.end() }; api = nil; host.close()
    }
    func snapshot() -> Data? { try? JSONSerialization.data(withJSONObject: ["phase":phase,"quota":quota]) }
}

final class PacketTunnelProvider: NEPacketTunnelProvider {
    private var session: TunnelSession?
    private var startup: Task<Void, Never>?
    override func startTunnel(options: [String: NSObject]?, completionHandler: @escaping (Error?) -> Void) {
        guard let text = options?["request"] as? NSString, text.length <= 131072, let data = (text as String).data(using: .utf8), let input = try? JSONDecoder().decode(TunnelStart.self, from: data) else { completionHandler(ClientError(code: "I-SIGN")); return }
        let s = TunnelSession(self, host: TunnelHost(self)); session = s
        startup = Task {
            do { try await s.start(input); completionHandler(nil) }
            catch { completionHandler(error is CancellationError ? ClientError(code: "I-CANCEL") : (error as? ClientError ?? ClientError(code: "I-CORE"))) }
        }
    }
    override func stopTunnel(with reason: NEProviderStopReason, completionHandler: @escaping () -> Void) {
        startup?.cancel(); startup = nil
        let s = session; session = nil
        Task { await s?.stop(); completionHandler() }
    }
    override func handleAppMessage(_ messageData: Data, completionHandler: ((Data?) -> Void)? = nil) {
        guard messageData == Data("status".utf8) else { completionHandler?(nil); return }
        let s = session; Task { completionHandler?(await s?.snapshot()) }
    }
}
