import Foundation

enum NodeConfig {
    static func outbound(_ node: JSON, tag: String) throws -> JSON {
        func value(_ name: String, max: Int = 8192) throws -> String {
            guard let s = node[name] as? String, !s.isEmpty, s.utf8.count <= max, !s.unicodeScalars.contains(where: { $0.value < 32 }) else { throw ClientError(code: "I-PROFILE") }; return s
        }
        let host = try value("add", max: 253)
        guard !host.contains("/"), !host.contains("@"), !host.contains(" "), let port = node["port"] as? Int, (1...65535).contains(port), node["insecure"] as? Bool != true else { throw ClientError(code: "I-PROFILE") }
        let proto = node["protocol"] as? String ?? "vmess"
        var out: JSON = ["type":proto, "tag":tag, "server":host, "server_port":port, "tcp_keep_alive":"60s", "tcp_keep_alive_interval":"20s"]
        switch proto {
        case "vmess", "vless":
            let id = try value("id", max: 36); guard UUID(uuidString: id) != nil, (node["aid"] as? Int ?? 0) == 0, (node["flow"] as? String ?? "").isEmpty else { throw ClientError(code: "I-PROFILE") }
            out["uuid"] = id; if proto == "vmess" { out["security"] = "auto"; out["alter_id"] = 0 }
        case "trojan": out["password"] = try value("password"); guard node["tls"] as? String == "tls" else { throw ClientError(code: "I-TLS") }
        case "shadowsocks":
            let method = try value("method"); guard ["aes-128-gcm", "aes-256-gcm", "chacha20-ietf-poly1305", "chacha20-poly1305"].contains(method) else { throw ClientError(code: "I-PROFILE") }
            out["method"] = method == "chacha20-poly1305" ? "chacha20-ietf-poly1305" : method; out["password"] = try value("password")
        case "hysteria2": out["password"] = try value("auth")
        default: throw ClientError(code: "I-PROFILE")
        }
        let security = node["tls"] as? String ?? "none"
        if proto == "shadowsocks" {
            guard (node["net"] as? String ?? "tcp") == "tcp", (node["type"] as? String ?? "none") == "none", ["none", ""].contains(security) else { throw ClientError(code: "I-TRANSPORT") }
            return out
        }
        guard ["", "none", "tls"].contains(security) else { throw ClientError(code: "I-TLS") }
        if security == "tls" || proto == "hysteria2" {
            var tls: JSON = ["enabled":true, "server_name":node["sni"] as? String ?? host, "insecure":false]
            if let ca = node["caPem"] as? String, !ca.isEmpty { guard ca.utf8.count <= 32768, !ca.contains("PRIVATE KEY"), !TrustDelegate.certificates(ca).isEmpty else { throw ClientError(code: "I-TLS") }; tls["certificate"] = ca }
            out["tls"] = tls
        }
        let net = node["net"] as? String ?? "tcp"
        if net == "ws" {
            var ws: JSON = ["type":"ws", "path":node["path"] as? String ?? "/"]
            if let h = node["host"] as? String, !h.isEmpty { ws["headers"] = ["Host":h] }; out["transport"] = ws
        } else if net != "tcp" || (node["type"] as? String ?? "none") != "none" { throw ClientError(code: "I-TRANSPORT") }
        return out
    }
    static func build(_ response: JSON, accelerated: Bool, rule: Bool, resources: URL) throws -> String {
        guard response["ready"] as? Bool == true, let compatibility = response["node"] as? JSON else { throw ClientError(code: "I-PROFILE") }
        var outs: [JSON] = []; var rules: [JSON] = [["inbound":["probe"], "action":"route", "outbound":"proxy"], ["action":"sniff"], ["protocol":"dns", "action":"hijack-dns"]]
        if accelerated {
            guard let acceleration = response["acceleration"] as? JSON, let node = acceleration["node"] as? JSON, node["protocol"] as? String == "hysteria2", response["labHy2"] as? Bool != true, node["hy2Performance"] as? String != "aggressive-v1" else { throw ClientError(code: "I-PROFILE") }
            outs.append(try outbound(node, tag: "proxy")); outs.append(try outbound(compatibility, tag: "compatibility"))
            rules.append(["domain_suffix":["googleusercontent.com","ggpht.com","githubusercontent.com","github.com","githubassets.com","chatgpt.com","openai.com","oaistatic.com","oaiusercontent.com"],"action":"route","outbound":"compatibility"])
            rules.append(["network":"udp", "port":443, "action":"route", "outbound":"compatibility"])
        } else { outs.append(try outbound(compatibility, tag: "proxy")) }
        outs.append(["type":"direct", "tag":"direct"])
        var route: JSON = ["final":"proxy", "auto_detect_interface":true, "default_domain_resolver":"local"]
        var dns: JSON = ["servers":[["type":"tcp","tag":"remote","server":"1.1.1.1","detour":"proxy"], ["type":"udp","tag":"local","server":"223.5.5.5","detour":"direct"]],"final":"remote","strategy":"ipv4_only","independent_cache":true]
        if rule {
            var sets: [JSON] = []
            for tag in ["geoip-cn","geosite-cn"] {
                let path = resources.appendingPathComponent(tag + ".srs").path
                guard FileManager.default.fileExists(atPath: path) else { throw ClientError(code: "I-CONFIG") }
                sets.append(["type":"local","tag":tag,"format":"binary","path":path])
            }
            route["rule_set"] = sets
            rules += [["ip_is_private":true,"action":"route","outbound":"direct"], ["rule_set":["geoip-cn","geosite-cn"],"action":"route","outbound":"direct"]]
            dns["rules"] = [["rule_set":"geosite-cn","server":"local"]]
        }
        route["rules"] = rules
        let config: JSON = ["log":["disabled":true],"dns":dns,"route":route,"inbounds":[["type":"tun","tag":"tun","address":["172.19.0.1/30","fdfe:dcba:9876::1/126"],"mtu":1400,"auto_route":true,"stack":"gvisor"], ["type":"mixed","tag":"probe","listen":"127.0.0.1","listen_port":10809]],"outbounds":outs]
        return String(data: try JSONSerialization.data(withJSONObject: config, options: .sortedKeys), encoding: .utf8)!
    }
}
