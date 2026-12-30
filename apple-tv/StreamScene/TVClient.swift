// Talks to the StreamScene server. The rules are in streamscene/core/tv.py.
// Foundation only, so it can also be compiled and tested on Linux.
import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

struct Post: Decodable, Equatable, Sendable {
    let id: String
    let version: String  // Changes when the post is edited
}

struct Feed: Decodable, Equatable, Sendable {
    let interval: Double  // Seconds per picture
    let message: String   // Shown when there are no posts
    let posts: [Post]
}

enum Connection: Equatable, Sendable {
    case allowed
    case waiting(number: Int)
    case busy
}

enum TVError: Error, Equatable {
    case unknownAddress
    case notConnected
    case server(Int)
}

struct TVClient: Sendable {
    static let site = URL(string: "https://streamscene.dataandstories.com")!

    let base: URL
    private let session: URLSession

    init(code: String, site: URL = TVClient.site) {
        base = site.appendingPathComponent("tv").appendingPathComponent(code)
        let config = URLSessionConfiguration.ephemeral
        // The secret is kept in the keychain and sent by hand
        config.httpCookieStorage = nil
        config.httpShouldSetCookies = false
        config.timeoutIntervalForRequest = 15
        config.httpAdditionalHeaders = ["User-Agent": "StreamScene/1.0 (Apple TV)"]
        session = URLSession(configuration: config)
    }

    /// The code from what was typed: the code alone, or the whole address.
    static func code(from typed: String) -> String? {
        var text = typed.lowercased().filter { !$0.isWhitespace }
        if let start = text.range(of: "/tv/") { text = String(text[start.upperBound...]) }
        text = String(text.prefix { $0 != "/" && $0 != "?" && $0 != "#" })
        let letters = Set("abcdefghijklmnopqrstuvwxyz0123456789")
        return text.count == 8 && text.allSatisfy(letters.contains) ? text : nil
    }

    /// Asks to connect, or picks up the request this TV already has.
    /// `newSecret` is set when the server gave this TV a secret to keep.
    func connect(secret: String?) async throws -> (connection: Connection, newSecret: String?) {
        struct Answer: Decodable { let status: String; let number: Int? }
        let (data, response) = try await send("POST", "connect", secret: secret)
        let answer = try JSONDecoder().decode(Answer.self, from: data)
        switch (answer.status, answer.number) {
        case ("allowed", _): return (.allowed, nil)
        case ("waiting", let number?): return (.waiting(number: number), Self.secret(in: response))
        case ("busy", _): return (.busy, nil)
        default: throw TVError.server(response.statusCode)
        }
    }

    func feed(secret: String) async throws -> Feed {
        try JSONDecoder().decode(Feed.self, from: await send("GET", "feed", secret: secret).0)
    }

    func picture(_ post: Post, secret: String) async throws -> Data {
        try await send("GET", "image/\(post.id)", secret: secret).0
    }

    private func send(_ method: String, _ path: String, secret: String?) async throws -> (Data, HTTPURLResponse) {
        var request = URLRequest(url: base.appendingPathComponent(path))
        request.httpMethod = method
        if let secret { request.setValue("ss_tv=\(secret)", forHTTPHeaderField: "Cookie") }
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else { throw TVError.server(0) }
        switch http.statusCode {
        case 200: return (data, http)
        case 401: throw TVError.notConnected
        // A picture can be gone while the address is fine
        case 404 where !path.hasPrefix("image/"): throw TVError.unknownAddress
        default: throw TVError.server(http.statusCode)
        }
    }

    private static func secret(in response: HTTPURLResponse) -> String? {
        guard let header = response.value(forHTTPHeaderField: "Set-Cookie"),
              let start = header.range(of: "ss_tv=") else { return nil }
        let value = header[start.upperBound...].prefix { $0 != ";" }
        return value.isEmpty ? nil : String(value)
    }
}
