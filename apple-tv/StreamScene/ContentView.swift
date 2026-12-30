import SwiftUI

struct ContentView: View {
    @ObservedObject var model: TVModel

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            switch model.screen {
            case .address(let problem):
                AddressView(problem: problem, use: model.use)
            case .message(let title, let text, let number):
                Panel(title: title, text: text, number: number) {
                    Button("Use another code", action: model.changeAddress)
                }
            case .disconnected:
                Panel(title: "This TV is disconnected",
                      text: "To use it again, ask to connect and allow it on the Devices page.",
                      number: nil) {
                    Button("Connect again", action: model.restart)
                    Button("Use another code", action: model.changeAddress)
                }
            case .pictures:
                PictureView(picture: model.picture, changeAddress: model.changeAddress)
            }
        }
    }
}

/// Words on the left of a dark screen, with buttons under them.
private struct Panel<Buttons: View>: View {
    let title: String
    let text: String
    let number: Int?
    @ViewBuilder let buttons: Buttons

    var body: some View {
        VStack(alignment: .leading, spacing: 32) {
            Text(title).font(.system(size: 76, weight: .medium, design: .serif))
            if let number {
                Text(verbatim: "\(number)").font(.system(size: 300, weight: .medium, design: .serif))
            }
            Text(text).font(.system(size: 38)).foregroundStyle(.secondary).frame(maxWidth: 1100, alignment: .leading)
            HStack(spacing: 40) { buttons }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
        .padding(.horizontal, 100)
    }
}

private struct AddressView: View {
    let problem: String?
    let use: (String) -> Void
    @State private var typed = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 32) {
            Text("Connect to StreamScene").font(.system(size: 76, weight: .medium, design: .serif))
            Text("On your phone, open Devices in StreamScene and find your TV address. Type the 8 letters and numbers at the end of it.")
                .font(.system(size: 38)).foregroundStyle(.secondary).frame(maxWidth: 1100, alignment: .leading)
            TextField("Code", text: $typed)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .onSubmit { use(typed) }
                .frame(maxWidth: 800)
            if let problem {
                Text(problem).font(.system(size: 34)).foregroundStyle(Color(red: 1, green: 0.5, blue: 0.4))
            }
            Button("Connect") { use(typed) }.disabled(typed.isEmpty)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
        .padding(.horizontal, 100)
    }
}

/// The pictures, full screen. Play/Pause on the remote opens the options.
private struct PictureView: View {
    let picture: TVModel.Picture?
    let changeAddress: () -> Void
    @State private var optionsOpen = false

    var body: some View {
        ZStack {
            if let picture {
                Image(uiImage: picture.image)
                    .resizable()
                    .scaledToFit()
                    .id(picture.post.id + picture.post.version)
                    .transition(.opacity)
                    .accessibilityLabel("Post from your stream")
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .animation(.easeInOut(duration: 1.2), value: picture?.post)
        .ignoresSafeArea()
        .focusable()
        .onPlayPauseCommand { optionsOpen = true }
        .confirmationDialog("StreamScene", isPresented: $optionsOpen) {
            Button("Use another code", action: changeAddress)
            Button("Cancel", role: .cancel) {}
        }
    }
}
