// What this TV remembers: the address code, and its secret in the keychain.
import Foundation
import Security

enum Storage {
    private static let codeKey = "code"

    static var code: String? {
        get { UserDefaults.standard.string(forKey: codeKey) }
        set { UserDefaults.standard.set(newValue, forKey: codeKey) }
    }

    private static let item: [String: Any] = [
        kSecClass as String: kSecClassGenericPassword,
        kSecAttrService as String: "StreamScene",
        kSecAttrAccount as String: "tv",
    ]

    static var secret: String? {
        get {
            var query = item
            query[kSecReturnData as String] = true
            var result: CFTypeRef?
            guard SecItemCopyMatching(query as CFDictionary, &result) == errSecSuccess,
                  let data = result as? Data else { return nil }
            return String(data: data, encoding: .utf8)
        }
        set {
            SecItemDelete(item as CFDictionary)
            guard let newValue else { return }
            var new = item
            new[kSecValueData as String] = Data(newValue.utf8)
            new[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlock
            SecItemAdd(new as CFDictionary, nil)
        }
    }
}
