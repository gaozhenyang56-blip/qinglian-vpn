import Foundation
func expectFailure(_ label: String, _ action: () throws -> Void) { do { try action(); fatalError(label) } catch {} }
let resources = URL(fileURLWithPath: CommandLine.arguments[1]); let output = URL(fileURLWithPath: CommandLine.arguments[2]); try FileManager.default.createDirectory(at: output,withIntermediateDirectories:true)
let b = Bootstrap(url:"https://example.com/api/v1/profile",clientToken:String(repeating:"a",count:64)); try b.validate()
expectFailure("HTTP bootstrap accepted") { try Bootstrap(url:"http://example.com/api/v1/profile",clientToken:String(repeating:"a",count:64)).validate() }
expectFailure("Invalid CA accepted") { try Bootstrap(url:b.url,clientToken:b.clientToken,caPem:"not-a-cert").validate() }
expectFailure("Credentials in URL accepted") { try Bootstrap(url:"https://user:secret@example.com/api/v1/profile",clientToken:b.clientToken).validate() }
expectFailure("Foreign node import accepted") { _ = try ServerBundle.parse(Data("{\"protocol\":\"vmess\"}".utf8)) }
let common: JSON = ["add":"192.0.2.1","port":443,"id":"00000000-0000-4000-8000-000000000001","aid":0,"net":"ws","tls":"tls","sni":"example.com","path":"/test","host":"example.com","password":"fixture-password","auth":"fixture-auth","method":"aes-128-gcm"]
var index = 0
for proto in ["vmess","vless","trojan","shadowsocks","hysteria2"] {
    var node = common; node["protocol"] = proto
    if proto == "hysteria2" { node["net"] = "tcp" }; if proto == "shadowsocks" { node["net"] = "tcp"; node["tls"] = "none" }
    for rule in [false,true] {
        let config = try NodeConfig.build(["ready":true,"node":node],accelerated:false,rule:rule,resources:resources)
        let value = try JSONSerialization.jsonObject(with:Data(config.utf8)) as! JSON
        let first = (value["outbounds"] as! [JSON])[0]
        if proto != "shadowsocks" { precondition((first["tls"] as? JSON)?["insecure"] as? Bool == false) }
        let rules = (value["route"] as! JSON)["rules"] as! [JSON]
        precondition(rules.first?["inbound"] as? [String] == ["probe"])
        try config.write(to:output.appendingPathComponent("config-\(index).json"),atomically:true,encoding:.utf8); index += 1
    }
}
var insecure = common; insecure["insecure"] = true
expectFailure("TLS bypass accepted") { _ = try NodeConfig.outbound(insecure,tag:"proxy") }
var old = common; old["aid"] = 64
expectFailure("Old VMess authentication accepted") { _ = try NodeConfig.outbound(old,tag:"proxy") }
var hy = common; hy["protocol"] = "hysteria2"; hy["net"] = "tcp"
var compat = common; compat["protocol"] = "vmess"
let pair: JSON = ["ready":true,"node":compat,"acceleration":["node":hy],"labHy2":false]
let config = try NodeConfig.build(pair,accelerated:true,rule:true,resources:resources)
try config.write(to:output.appendingPathComponent("config-hy2.json"),atomically:true,encoding:.utf8)
expectFailure("Unconfirmed aggressive memory settings accepted") { _ = try NodeConfig.build(["ready":true,"node":compat,"acceleration":["node":hy],"labHy2":true],accelerated:true,rule:false,resources:resources) }
print("Swift bootstrap safety, strict TLS, all five protocols, routing and HY2 compatibility fixtures passed")
