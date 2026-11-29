import Foundation
import Security

enum Vault {
    static func read(_ key: String) -> Data? {
        let query: [String:Any] = [kSecClass as String:kSecClassGenericPassword, kSecAttrService as String:Bundle.main.bundleIdentifier ?? "Qinglian", kSecAttrAccount as String:key, kSecReturnData as String:true, kSecMatchLimit as String:kSecMatchLimitOne]
        var result: CFTypeRef?; guard SecItemCopyMatching(query as CFDictionary, &result) == errSecSuccess else { return nil }; return result as? Data
    }
    static func write(_ key: String, _ data: Data?) throws {
        let query: [String:Any] = [kSecClass as String:kSecClassGenericPassword, kSecAttrService as String:Bundle.main.bundleIdentifier ?? "Qinglian", kSecAttrAccount as String:key]
        if let data = data {
            let fields: [String:Any] = [kSecValueData as String:data,kSecAttrAccessible as String:kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly]
            let result = SecItemUpdate(query as CFDictionary, fields as CFDictionary)
            if result == errSecItemNotFound { guard SecItemAdd(query.merging(fields) { _,new in new } as CFDictionary, nil) == errSecSuccess else { throw ClientError(code: "I-KEYCHAIN") } }
            else if result != errSecSuccess { throw ClientError(code: "I-KEYCHAIN") }
        } else { SecItemDelete(query as CFDictionary) }
    }
    static func identity() throws -> String {
        if let d = read("device"), let id = String(data: d, encoding: .utf8), id.range(of: "^[0-9a-f]{64}$", options: .regularExpression) != nil { return id }
        let id = (UUID().uuidString + UUID().uuidString).replacingOccurrences(of: "-", with: "").lowercased()
        try write("device", Data(id.utf8)); return id
    }
}
