// Which picture is next. Same behaviour as the web page, streamscene/api/tv.html.

struct Slideshow: Equatable {
    private(set) var posts: [Post] = []
    private var position = -1

    /// Takes the latest feed. True when the picture should change now instead of at the next turn.
    mutating func update(_ latest: [Post]) -> Bool {
        guard latest != posts else { return false }
        // Something new is shown straight away; otherwise carry on where we were
        if latest.first != posts.first || position >= latest.count { position = -1 }
        posts = latest
        return !posts.isEmpty
    }

    mutating func next() -> Post? {
        guard !posts.isEmpty else { return nil }
        position = (position + 1) % posts.count
        return posts[position]
    }
}
