import AppKit
import CryptoKit
import SwiftUI
import WebKit

private struct Settings: Decodable {
    let owner: String
    let source: String?
    let days: Int?

    static func saved() -> Settings? {
        let path = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/TokenQuilt/account.json")
        guard let data = try? Data(contentsOf: path) else { return nil }
        return try? JSONDecoder().decode(Self.self, from: data)
    }
}

enum Runner {
    static func command(_ arguments: [String]) throws -> Process {
        let home = FileManager.default.homeDirectoryForCurrentUser
        let directories = [home.path + "/.local/bin", "/opt/homebrew/bin", "/usr/local/bin",
                           home.path + "/.volta/bin", home.path + "/.bun/bin",
                           "/usr/bin", "/bin", "/usr/sbin", "/sbin"]
        var environment = ProcessInfo.processInfo.environment
        environment["PATH"] = (directories + [environment["PATH"] ?? ""]).joined(separator: ":")
        guard let script = Bundle.main.path(forResource: "tokenquilt", ofType: "py"),
              let python = directories.map({ $0 + "/python3" }).first(where: {
                  FileManager.default.isExecutableFile(atPath: $0) &&
                  ($0 != "/usr/bin/python3" || FileManager.default.fileExists(atPath: "/Library/Developer/CommandLineTools/usr/bin/python3") ||
                   FileManager.default.fileExists(atPath: "/Applications/Xcode.app"))
              }) else {
            throw NSError(domain: "TokenQuilt", code: 1, userInfo: [
                NSLocalizedDescriptionKey: "Install Python 3.9 or newer from python.org or Homebrew, then reopen TokenQuilt."
            ])
        }
        let process = Process()
        process.environment = environment
        process.currentDirectoryURL = home
        process.executableURL = URL(fileURLWithPath: python)
        process.arguments = ["-E", "-s", "-B", script] + arguments
        return process
    }

    static func run(_ arguments: [String]) throws -> Data {
        let process = try command(arguments)
        let pipe = Pipe()
        process.standardOutput = pipe
        process.standardError = pipe
        try process.run()
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        if process.terminationStatus != 0 {
            let message = String(decoding: data, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
            throw NSError(domain: "TokenQuilt", code: 2, userInfo: [
                NSLocalizedDescriptionKey: message.isEmpty ? "The command stopped. Check your CLI logins and try again." : message
            ])
        }
        return data
    }
}

private struct Card: NSViewRepresentable {
    let data: Data
    func makeNSView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.defaultWebpagePreferences.allowsContentJavaScript = false
        let web = WKWebView(frame: .zero, configuration: config)
        web.loadHTMLString("""
        <style>body{margin:0;background:#111b2b}img{display:block;width:100%;height:100%;object-fit:contain}</style>
        <img alt="Token activity" src="data:image/svg+xml;base64,\(data.base64EncodedString())">
        """, baseURL: nil)
        return web
    }
    func updateNSView(_ view: WKWebView, context: Context) {}
}

struct Setup: View {
    @State private var source = "codex"
    @State private var days = 365
    @State private var owner = ""
    @State private var card: Data?
    @State private var busy = false
    @State private var installed = false
    @State private var notice = ""
    @State private var error = ""
    @State private var confirmPublish = false
    @State private var confirmRemove = false

    private let markdown = "[![Token activity](tokenquilt.svg)](https://github.com/nanomader/tokenquilt)"
    private let help = URL(string: "https://github.com/nanomader/tokenquilt#setup")!
    private var options: [String] { ["--source", source, "--days", String(days)] }
    private var login: String { owner.trimmingCharacters(in: .whitespacesAndNewlines) }

    private func resetPreview() {
        card = nil
        notice = ""
        error = ""
    }

    private func perform(_ arguments: [String], success: @escaping (Data) -> Void) {
        busy = true
        notice = ""
        error = ""
        Task {
            defer { busy = false }
            do {
                let result = try await Task.detached { try Runner.run(arguments) }.value
                success(result)
            } catch {
                installed = Settings.saved() != nil
                self.error = error.localizedDescription
            }
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(spacing: 12) {
                Image(nsImage: NSApp.applicationIconImage).resizable().frame(width: 48, height: 48)
                VStack(alignment: .leading, spacing: 2) {
                    Text("TokenQuilt").font(.title.bold())
                    Text("Your token activity on GitHub").foregroundStyle(.secondary)
                }
                Spacer()
                Link("Setup guide", destination: help)
            }
            HStack(spacing: 16) {
                Picker("Show", selection: $source) {
                    Text("ChatGPT").tag("codex")
                    Text("Claude Code").tag("claude")
                    Text("Both").tag("both")
                }.pickerStyle(.segmented).onChange(of: source) { _ in resetPreview() }
                Spacer()
                Picker("Period", selection: $days) {
                    Text("12 months").tag(365)
                    Text("90 days").tag(90)
                }.pickerStyle(.segmented).frame(width: 226).onChange(of: days) { _ in resetPreview() }
            }
            ZStack {
                RoundedRectangle(cornerRadius: 10).fill(Color(red: 0.065, green: 0.105, blue: 0.17))
                if let card {
                    Card(data: card).id(card).clipShape(RoundedRectangle(cornerRadius: 10))
                } else if busy {
                    ProgressView("Reading local usage…").colorScheme(.dark)
                } else {
                    VStack(spacing: 8) {
                        Image(systemName: "calendar").font(.title)
                        Text("Preview your banner before publishing").font(.headline)
                        Text("Preview stays on this Mac.").foregroundStyle(.secondary)
                    }.foregroundStyle(.white).colorScheme(.dark)
                }
            }.frame(width: 714, height: 204)
            HStack {
                Text(source == "codex" ? "Uses Codex and Work totals from your ChatGPT workspace." :
                    "Claude Code includes all accounts in the local logs and counts cache reads and writes.")
                    .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                Spacer()
                Button("Preview") { perform(["preview"] + options) { card = $0 } }
                    .controlSize(.large).buttonStyle(.borderedProminent)
            }
            Divider()
            HStack {
                Text("GitHub login")
                TextField("octocat", text: $owner).textFieldStyle(.roundedBorder).frame(width: 195)
                Spacer()
                if busy { ProgressView().controlSize(.small) }
                if installed { Button("Remove updater") { confirmRemove = true } }
                Button("Publish and update daily") { confirmPublish = true }
                    .disabled(card == nil || login.isEmpty).controlSize(.large)
            }
            Text("Add this line to your profile README once.").foregroundStyle(.secondary)
            HStack {
                Text(markdown).font(.system(size: 12, design: .monospaced)).textSelection(.enabled)
                Spacer()
                Button("Copy") {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(markdown, forType: .string)
                    notice = "README line copied."
                }
            }.padding(10).background(Color.secondary.opacity(0.08), in: RoundedRectangle(cornerRadius: 8))
            if !error.isEmpty { Text(error).foregroundStyle(.red).textSelection(.enabled).fixedSize(horizontal: false, vertical: true) }
            else if !notice.isEmpty { Text(notice).foregroundStyle(.secondary) }
        }
        .padding(24).frame(width: 762).disabled(busy)
        .onAppear {
            if let settings = Settings.saved() {
                installed = true
                owner = settings.owner
                source = settings.source ?? "codex"
                days = settings.days ?? 365
            }
        }
        .alert("Publish to \(login)/\(login)?", isPresented: $confirmPublish) {
            Button("Cancel", role: .cancel) {}
            Button("Publish") {
                guard let card else { return }
                let digest = SHA256.hash(data: card).map { String(format: "%02x", $0) }.joined()
                perform(["install", login] + options + ["--expected-preview", digest]) { _ in
                    installed = true
                    notice = "Published tokenquilt.svg. This Mac will refresh it each morning."
                }
            }
        } message: {
            Text("Anyone can see this card and its history. TokenQuilt will update tokenquilt.svg daily while you are signed in. Your README stays unchanged.")
        }
        .alert("Remove the local updater?", isPresented: $confirmRemove) {
            Button("Cancel", role: .cancel) {}
            Button("Remove", role: .destructive) {
                perform(["uninstall"]) { _ in
                    installed = false
                    resetPreview()
                    notice = "Updater removed. The public image is unchanged."
                }
            }
        } message: {
            Text("This also deletes saved Claude counts. Expired sessions cannot be restored from local logs.")
        }
    }
}

struct TokenQuiltApp: App {
    var body: some Scene {
        Window("TokenQuilt", id: "setup") {
            Setup()
        }.windowResizability(.contentSize)
    }
}
