// Connects, then keeps the pictures coming. Runs only while the app is on screen.
import SwiftUI
import UIKit

@MainActor
final class TVModel: ObservableObject {
    enum Screen: Equatable {
        case address(problem: String?)
        case message(title: String, text: String, number: Int?)
        case disconnected
        case pictures
    }

    struct Picture {
        let post: Post
        let image: UIImage
    }

    @Published private(set) var screen: Screen = .message(title: "StreamScene", text: "Connecting.", number: nil)
    @Published private(set) var picture: Picture?

    private var work: Task<Void, Never>?
    private var show = Slideshow()

    /// Called when the app comes on screen.
    func resume() {
        guard work == nil else { return }
        if case .address = screen { return }  // Someone is typing a code
        guard let code = Storage.code else {
            screen = .address(problem: nil)
            return
        }
        let client = TVClient(code: code)
        work = Task { [weak self] in await self?.run(client) }
    }

    /// Called when the app leaves the screen. The last picture stays for when it comes back.
    func pause() {
        work?.cancel()
        work = nil
        UIApplication.shared.isIdleTimerDisabled = false
    }

    func use(address: String) {
        guard let code = TVClient.code(from: address) else {
            screen = .address(problem: "The code is the 8 letters and numbers at the end of the address.")
            return
        }
        if code != Storage.code { Storage.secret = nil }
        Storage.code = code
        restart()
    }

    func changeAddress() {
        pause()
        clear()
        screen = .address(problem: nil)
    }

    func restart() {
        pause()
        clear()
        screen = .message(title: "StreamScene", text: "Connecting.", number: nil)
        resume()
    }

    private func clear() {
        show = Slideshow()
        picture = nil
    }

    private func run(_ client: TVClient) async {
        guard let secret = await connect(client) else { return }
        // Keeps the Apple TV from starting its screen saver
        UIApplication.shared.isIdleTimerDisabled = true
        await play(client, secret: secret)
    }

    /// Waits until the owner allows this TV. Nil when it has to stop trying.
    private func connect(_ client: TVClient) async -> String? {
        while !Task.isCancelled {
            var wait = 3.0
            do {
                let (connection, newSecret) = try await client.connect(secret: Storage.secret)
                guard !Task.isCancelled else { return nil }
                if let newSecret { Storage.secret = newSecret }
                switch connection {
                case .allowed:
                    if let secret = Storage.secret { return secret }
                case .waiting(let number):
                    screen = .message(
                        title: "Allow this TV",
                        text: "On your phone, open Devices in StreamScene and allow the TV with this number.",
                        number: number)
                case .busy:
                    wait = 20
                    screen = .message(
                        title: "Too many TVs are waiting",
                        text: "Answer them on the Devices page in StreamScene. This TV tries again by itself.",
                        number: nil)
                }
            } catch TVError.unknownAddress {
                guard !Task.isCancelled else { return nil }
                stop(.address(problem: "That code doesn't work. Check it on the Devices page in StreamScene."))
                return nil
            } catch {
                guard !Task.isCancelled else { return nil }
                wait = 10
                if picture == nil {
                    screen = .message(title: "No connection", text: "Trying again.", number: nil)
                }
            }
            try? await Task.sleep(for: .seconds(wait))
        }
        return nil
    }

    private func play(_ client: TVClient, secret: String) async {
        var nextFeed = Date.distantPast
        var nextPicture = Date.distantPast
        var interval = 30.0
        while !Task.isCancelled {
            if Date() >= nextFeed {
                nextFeed = Date().addingTimeInterval(30)
                do {
                    let feed = try await client.feed(secret: secret)
                    guard !Task.isCancelled else { return }
                    if feed.interval != interval {
                        interval = feed.interval
                        nextPicture = min(nextPicture, Date().addingTimeInterval(interval))
                    }
                    if show.update(feed.posts) { nextPicture = .distantPast }
                    if feed.posts.isEmpty {
                        picture = nil
                        screen = .message(title: "StreamScene", text: feed.message, number: nil)
                    }
                } catch TVError.notConnected {
                    guard !Task.isCancelled else { return }
                    return stop(.disconnected)
                } catch TVError.unknownAddress {
                    guard !Task.isCancelled else { return }
                    return stop(.disconnected)
                } catch {
                    // Connection trouble: keep showing what we have
                    guard !Task.isCancelled else { return }
                }
            }
            if Date() >= nextPicture, let post = show.next() {
                let loaded = await load(post, client, secret: secret)
                guard !Task.isCancelled else { return }
                // After a failure, don't wait out a long interval
                nextPicture = Date().addingTimeInterval(loaded ? interval : min(interval, 10))
            }
            try? await Task.sleep(for: .seconds(1))
        }
    }

    private func load(_ post: Post, _ client: TVClient, secret: String) async -> Bool {
        if post != picture?.post {
            guard let data = try? await client.picture(post, secret: secret), !Task.isCancelled,
                  let image = UIImage(data: data) else { return false }
            picture = Picture(post: post, image: image)
        }
        screen = .pictures
        return true
    }

    /// Ends the current run from inside it.
    private func stop(_ final: Screen) {
        work = nil
        clear()
        UIApplication.shared.isIdleTimerDisabled = false
        screen = final
    }
}
