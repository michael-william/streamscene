import SwiftUI

@main
struct StreamSceneApp: App {
    @StateObject private var model = TVModel()
    @Environment(\.scenePhase) private var phase

    var body: some Scene {
        WindowGroup {
            ContentView(model: model)
                .preferredColorScheme(.dark)
                .task { model.resume() }
        }
        .onChange(of: phase) { now in
            switch now {
            case .active: model.resume()
            case .background: model.pause()
            default: break
            }
        }
    }
}
