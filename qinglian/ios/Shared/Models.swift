import Foundation
import Security
import CryptoKit

typealias JSON = [String: Any]
struct ClientError: LocalizedError {
    let code: String
    var errorDescription: String? {
        let descriptions = ["I-SERVER":"请导入面板导出的轻连服务器配置", "I-TLS":"证书校验失败，未放宽 HTTPS 验证", "I-AUTH":"账号或接入凭据无效", "I-QUOTA":"配额不足或设备注册受限", "I-NETWORK":"网络请求失败", "I-PROFILE":"未获取有效节点，请在面板检查通道", "I-TRANSPORT":"该节点传输暂不支持，请使用面板的 WSS 兼容通道", "I-VERIFY":"代理链路验证失败，请尝试兼容通道", "I-SIGN":"VPN 启动失败，请检查证书的 Network Extension 权限", "I-LEASE":"节点变更、额度耗尽或续租失败，请重新连接"]
        return (descriptions[code] ?? "操作未完成") + " [\(code)]"
    }
}
struct Bootstrap: Codable {
    var url: String
    var clientToken: String
    var caPem: String?
    var cdnUrl: String?
    func validate() throws {
        func valid(_ text: String) -> URL? {
            guard text.utf8.count < 2048, !text.unicodeScalars.contains(where: { $0.value < 33 }), let u = URLComponents(string: text), u.scheme == "https", u.host != nil, u.user == nil, u.password == nil, u.query == nil, u.fragment == nil, u.path.hasSuffix("/api/v1/profile"), u.port.map({ (1...65535).contains($0) }) ?? true else { return nil }; return u.url
        }
        guard let primary = valid(url), clientToken.range(of: "^[0-9a-f]{64}$", options: .regularExpression) != nil else { throw ClientError(code: "I-SERVER") }
        if let cdn = cdnUrl { guard let u = valid(cdn), u.host != primary.host, u.path == primary.path, u.port == nil || u.port == 443 else { throw ClientError(code: "I-SERVER") } }
        if let ca = caPem { guard ca.utf8.count <= 32768, !ca.contains("PRIVATE KEY"), !TrustDelegate.certificates(ca).isEmpty else { throw ClientError(code: "I-TLS") } }
    }
    var scope: String { SHA256.hash(data: Data(url.utf8)).map { String(format: "%02x", $0) }.joined() }
    var origin: URL { URL(string: url)!.deletingLastPathComponent() }
    var entry: URL { URL(string: cdnUrl ?? url)!.deletingLastPathComponent() }
}
struct ServerBundle: Codable {
    var schema: Int
    var kind: String
    var name: String
    var profile: Bootstrap
    static func parse(_ data: Data) throws -> ServerBundle {
        guard data.count <= 65536, let j = try JSONSerialization.jsonObject(with: data) as? JSON, Set(j.keys).isSubset(of: ["schema", "kind", "name", "profile"]), let p = j["profile"] as? JSON, Set(p.keys).isSubset(of: ["url", "clientToken", "caPem", "cdnUrl"]) else { throw ClientError(code: "I-SERVER") }
        let s = try JSONDecoder().decode(ServerBundle.self, from: data)
        guard s.schema == 1, s.kind == "qinglian-server", (1...80).contains(s.name.count), !s.name.unicodeScalars.contains(where: { $0.value < 32 }) else { throw ClientError(code: "I-SERVER") }
        try s.profile.validate(); return s
    }
}
struct TunnelStart: Codable { let bootstrap: Bootstrap; let device: String; let token: String?; let accelerated: Bool; let rule: Bool }
let historyConsent = "账号主连接和导出节点的连接域名、时间将永久保存在服务器，管理员和本人可查看，包含后台请求；不记录 HTTPS 路径、查询或内容，不解密 HTTPS。访客不记录域名。"

final class TrustDelegate: NSObject, URLSessionDelegate, URLSessionTaskDelegate {
    let bootstrap: Bootstrap
    init(_ b: Bootstrap) { bootstrap = b }
    static func certificates(_ pem: String) -> [SecCertificate] {
        pem.components(separatedBy: "-----BEGIN CERTIFICATE-----").dropFirst().compactMap { part in
            let raw = part.components(separatedBy: "-----END CERTIFICATE-----")[0].filter { !$0.isWhitespace }
            guard let data = Data(base64Encoded: raw) else { return nil }; return SecCertificateCreateWithData(nil, data as CFData)
        }
    }
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }
    func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge, completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        guard challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust else { completionHandler(.performDefaultHandling, nil); return }
        guard challenge.protectionSpace.host == URL(string: bootstrap.url)?.host, let ca = bootstrap.caPem, let trust = challenge.protectionSpace.serverTrust else { completionHandler(.performDefaultHandling, nil); return }
        let certificates = Self.certificates(ca)
        guard !certificates.isEmpty else { completionHandler(.cancelAuthenticationChallenge, nil); return }
        SecTrustSetPolicies(trust, SecPolicyCreateSSL(true, challenge.protectionSpace.host as CFString))
        SecTrustSetAnchorCertificates(trust, certificates as CFArray); SecTrustSetAnchorCertificatesOnly(trust, true)
        if SecTrustEvaluateWithError(trust, nil) { completionHandler(.useCredential, URLCredential(trust: trust)) } else { completionHandler(.cancelAuthenticationChallenge, nil) }
    }
}
final class PanelAPI {
    let bootstrap: Bootstrap; let device: String; let accountToken: String?
    var guest: String?
    private let session: URLSession
    init(_ b: Bootstrap, device: String, token: String? = nil) {
        bootstrap = b; self.device = device; accountToken = token
        let config = URLSessionConfiguration.ephemeral; config.timeoutIntervalForRequest = 8; config.timeoutIntervalForResource = 10; config.httpCookieStorage = nil; config.urlCache = nil
        session = URLSession(configuration: config, delegate: TrustDelegate(b), delegateQueue: nil)
    }
    func close() { session.invalidateAndCancel() }
    func request(_ path: String, body: JSON? = nil, token: String? = nil, bootstrapAuth: Bool = false) async throws -> JSON {
        guard !path.contains(".."), !path.hasPrefix("/") else { throw ClientError(code: "I-SERVER") }
        var r = URLRequest(url: bootstrap.entry.appendingPathComponent(path)); r.httpMethod = body == nil ? "GET" : "POST"
        r.setValue("application/json", forHTTPHeaderField: "Content-Type"); r.setValue("Qinglian/iOS-preview1", forHTTPHeaderField: "User-Agent"); r.setValue(device, forHTTPHeaderField: "X-Qinglian-Device")
        if let t = bootstrapAuth ? bootstrap.clientToken : (token ?? accountToken) { r.setValue("Bearer " + t, forHTTPHeaderField: "Authorization") }
        if let body = body { r.httpBody = try JSONSerialization.data(withJSONObject: body) }
        do {
            let (bytes, response) = try await session.bytes(for: r)
            guard let h = response as? HTTPURLResponse else { throw ClientError(code: "I-NETWORK") }
            guard h.statusCode == 200 else { throw ClientError(code: h.statusCode == 401 ? "I-AUTH" : h.statusCode == 403 ? "I-QUOTA" : "HTTP-\(h.statusCode)") }
            var data = Data(); for try await byte in bytes { data.append(byte); if data.count > 524288 { throw ClientError(code: "I-PROFILE") } }
            guard let j = try JSONSerialization.jsonObject(with: data) as? JSON else { throw ClientError(code: "I-PROFILE") }; return j
        } catch let error as ClientError { throw error }
        catch let error as URLError { throw ClientError(code: [-1200,-1201,-1202,-1203,-1204].contains(error.errorCode) ? "I-TLS" : "I-NETWORK") }
        catch { throw ClientError(code: "I-NETWORK") }
    }
    func begin() async throws {
        if accountToken == nil {
            let key = (0..<2).map { _ in UUID().uuidString.replacingOccurrences(of: "-", with: "").lowercased() }.joined()
            _ = try await request("guest/start", body: ["requestId":UUID().uuidString, "sessionKey":key], bootstrapAuth: true); guest = key
        }
    }
    func current(_ path: String, body: JSON? = nil) async throws -> JSON { try await request((accountToken == nil ? "guest/" : "exports/") + path, body: body, token: guest) }
    func end() async { if guest != nil { _ = try? await current("stop", body: [:]); guest = nil }; close() }
}
