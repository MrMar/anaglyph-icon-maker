import SwiftUI
import AppKit
import UniformTypeIdentifiers

// A source build lives beside its renderer. The standalone app carries its own
// renderer and read-only resources, and stores preferences outside the bundle.
let bundledRenderer = Bundle.main.url(forAuxiliaryExecutable: "IconRenderer")
let project = bundledRenderer == nil
    ? Bundle.main.bundleURL.deletingLastPathComponent()
    : Bundle.main.bundleURL.appendingPathComponent("Contents/Resources")
let defaultSettingsURL = bundledRenderer == nil
    ? project.appendingPathComponent(".studio/settings.json")
    : URL.applicationSupportDirectory.appendingPathComponent("Anaglyph Icon Maker/settings.json")
let fileManager = FileManager.default

struct Placement: Codable, Equatable {
    var x = 0, y = 0, angle = 0
    var mirror = false, flip = false

    mutating func move(x: Int, y: Int) {
        self.x = min(64, max(-64, x))
        self.y = min(64, max(-64, y))
    }

    mutating func turn(_ degrees: Int) {
        angle = (angle + degrees) % 360
        if angle > 180 { angle -= 360 }
        if angle < -180 { angle += 360 }
    }

    mutating func reflect(horizontal: Bool) {
        // Reflect in the displayed axes even after a previous rotation.
        angle = -angle
        if horizontal { mirror.toggle() } else { flip.toggle() }
    }
}

struct Controls: Codable, Equatable {
    var mode: String
    var canvas: Bool
    var size, split, brightness, vignette, detail, overlap, threshold: Double
    var glow, protect, invert: Bool
    // Missing in older presets. Store the identity as nil so resetting also
    // clears the per-file override when all other controls are at defaults.
    var placement: Placement?
    var position: Placement {
        get { placement ?? Placement() }
        set { placement = newValue == Placement() ? nil : newValue }
    }
}

struct Request: Encodable {
    let path: String
    let operation: String
    let controls: Controls?
    var frame = 0
    var frames: [Data]?
    var durations: [Int]?
    var plays: Int?
}

struct Response: Decodable {
    var original, deck, master, mask, small, gif: Data?
    var durations: [Int]?
    var plays: Int?
    var defaults: Controls?
    var identity, error: String?
}

struct StudioError: LocalizedError {
    var message: String
    var errorDescription: String? { message }
    init(_ text: String) { message = text }
}

// A long-lived worker keeps Python imports and mask caches warm. Its pipe is
// private to the app and each request has exactly one newline-delimited reply.
actor Renderer {
    private var process: Process?
    private var input: FileHandle?
    private var output: FileHandle?

    func request(_ url: URL, _ operation: String, _ controls: Controls? = nil, frame: Int = 0) throws -> Response {
        try send(Request(path: url.path, operation: operation, controls: controls, frame: frame))
    }

    func encode(_ frames: [Data], durations: [Int], plays: Int) throws -> Data {
        let response = try send(Request(path: "", operation: "encode", controls: nil,
                                        frames: frames, durations: durations, plays: plays))
        guard let data = response.gif else { throw StudioError(response.error ?? "Couldn’t create the GIF.") }
        return data
    }

    private func send(_ request: Request) throws -> Response {
        try Task.checkCancellation()
        if process?.isRunning != true {
            let worker = Process(), stdin = Pipe(), stdout = Pipe()
            worker.currentDirectoryURL = project
            worker.standardInput = stdin
            worker.standardOutput = stdout
            var env = ProcessInfo.processInfo.environment
            if let bundledRenderer {
                worker.executableURL = bundledRenderer
                env["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin"
                env["DYLD_FALLBACK_LIBRARY_PATH"] = nil
                env["DYLD_LIBRARY_PATH"] = nil
            } else {
                worker.executableURL = project.appendingPathComponent(".venv/bin/python")
                worker.arguments = ["-u", "-m", "anaglyph_icons.studio"]
                env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
                env["DYLD_FALLBACK_LIBRARY_PATH"] = "/opt/homebrew/lib:/usr/local/lib:/usr/lib"
                env["PYTHONNOUSERSITE"] = "1"
            }
            worker.environment = env
            try worker.run()
            process = worker
            input = stdin.fileHandleForWriting
            output = stdout.fileHandleForReading
        }
        var bytes = try JSONEncoder().encode(request)
        bytes.append(10)
        do {
            try input!.write(contentsOf: bytes)
            var reply = Data()
            while reply.last != 10 {
                let part = output!.availableData
                if part.isEmpty { throw StudioError("The renderer stopped. Try reopening Anaglyph Icon Maker.") }
                reply.append(part)
            }
            return try JSONDecoder().decode(Response.self, from: reply)
        } catch {
            if process?.isRunning == true { process?.terminate() }
            process = nil
            throw error
        }
    }
}

struct Icon: Identifiable {
    let id = UUID()
    let url: URL
    var name: String { url.deletingPathExtension().lastPathComponent }
    var original: Data?
    var identity: String?
    var defaults, controls: Controls?
    var preview: Response?
    var frames: [Response] = []
    var durations: [Int] = []
    var plays = 0
    var completed = 0
    var animated: Bool { durations.count > 1 }
    var frameCount: Int { max(1, durations.count) }
    var progress: String { "Rendering " + String(completed) + " of " + String(frameCount) }
    var outputExtension: String { animated ? ".gif" : ".png" }
    var alternatives = [String: Data]()
    var unavailable = Set<String>()
    var revision = 0
    var working = true
    var error: String?
    var ready: Bool {
        !working && error == nil && preview?.master != nil && preview?.deck != nil
            && (!animated || frames.count == frameCount)
    }
}

struct Preferences: Codable {
    var presets: [String: Controls] = [:]
    var icons: [String: Controls] = [:]
}

enum Workspace: String, CaseIterable {
    case drop = "Quick Drop", edit = "Fine-tune"
}

@MainActor
final class Studio: ObservableObject {
    @Published var icons: [Icon] = []
    @Published var active: UUID?
    @Published var page = Workspace.drop
    @Published var preferences = Preferences()
    @Published var message: String?
    @Published var lastExport: URL?
    @Published var exporting = false
    @Published var showDeck = false
    @Published private(set) var deck = DeckLayout()
    @Published var scene = 0
    @Published var dropTarget = false
    // Playback is local to the visible views. Only read the playhead when
    // starting a render so every animation tick doesn't redraw the workspace.
    var playhead: (id: UUID, frame: Int)?
    private let renderer = Renderer()
    private static let artworkExtensions: Set<String> = ["png", "svg", "jpg", "jpeg", "webp", "gif"]
    private var jobs: [UUID: Task<Void, Never>] = [:]
    private var comparisons: Task<Void, Never>?
    private let settingsURL: URL
    private var writable = true

    var current: Icon? { icons.first { $0.id == active } }
    var ready: [Icon] { icons.filter(\.ready) }
    var busy: Int { icons.filter(\.working).count }

    init(settingsURL: URL = defaultSettingsURL) {
        self.settingsURL = settingsURL
        if fileManager.fileExists(atPath: settingsURL.path) {
            do { preferences = try JSONDecoder().decode(Preferences.self, from: Data(contentsOf: settingsURL)) }
            catch {
                writable = false
                message = "Couldn’t load settings.json. Changes will last for this session only."
            }
        }
    }

    private func persist() {
        guard writable else { return }
        do {
            try fileManager.createDirectory(at: settingsURL.deletingLastPathComponent(), withIntermediateDirectories: true)
            try JSONEncoder().encode(preferences).write(to: settingsURL, options: .atomic)
        } catch { message = "Couldn’t save your settings. " + error.localizedDescription }
    }

    func browse() {
        let picker = NSOpenPanel()
        picker.allowsMultipleSelection = true
        picker.allowedContentTypes = [.png, .svg, .jpeg, .webP, .gif]
        picker.canChooseDirectories = false
        picker.prompt = "Add icons"
        if picker.runModal() == .OK { add(picker.urls) }
    }

    func samples() {
        do {
            let files = try fileManager.contentsOfDirectory(at: project.appendingPathComponent("sources/examples"),
                                                          includingPropertiesForKeys: nil)
            add(files.filter { Self.artworkExtensions.contains($0.pathExtension.lowercased()) }.sorted { $0.path < $1.path })
        } catch { message = error.localizedDescription }
    }

    func acceptDrop(_ providers: [NSItemProvider]) -> Bool {
        let files = providers.filter { $0.hasItemConformingToTypeIdentifier(UTType.fileURL.identifier) }
        guard !files.isEmpty else { return false }
        Task {
            var urls: [URL] = []
            for file in files {
                let url: URL? = await withCheckedContinuation { continuation in
                    file.loadDataRepresentation(forTypeIdentifier: UTType.fileURL.identifier) { data, _ in
                        continuation.resume(returning: data.flatMap { URL(dataRepresentation: $0, relativeTo: nil) })
                    }
                }
                if let url { urls.append(url) }
            }
            add(urls)
            if urls.count != files.count { message = "Some dropped files couldn’t be read. Try Choose files." }
        }
        return true
    }

    func add(_ urls: [URL]) {
        var seen = Set(icons.map { $0.url })
        var first: UUID?
        var skipped = 0
        for raw in urls {
            let url = raw.standardizedFileURL.resolvingSymlinksInPath()
            guard url.isFileURL, Self.artworkExtensions.contains(url.pathExtension.lowercased()) else {
                skipped += 1
                continue
            }
            guard seen.insert(url).inserted else {
                if first == nil { first = icons.first(where: { $0.url == url })?.id }
                continue
            }
            let icon = Icon(url: url)
            if first == nil { first = icon.id }
            icons.append(icon)
            deck.add(icon.id)
            start(icon.id)
        }
        if skipped > 0 { message = "Skipped \(skipped) unsupported file(s). Choose PNG, SVG, JPEG, GIF or WebP artwork." }
        if let first {
            if page == .edit { select(first) } else { active = first }
            lastExport = nil
        }
    }

    private func index(_ id: UUID) -> Int? { icons.firstIndex { $0.id == id } }

    func start(_ id: UUID) {
        guard let i = index(id) else { return }
        let url = icons[i].url
        icons[i].working = true
        icons[i].error = nil
        jobs[id]?.cancel()
        jobs[id] = Task {
            do {
                let response = try await renderer.request(url, "inspect")
                guard !Task.isCancelled, let i = index(id) else { return }
                guard let defaults = response.defaults, let identity = response.identity else {
                    throw StudioError(response.error ?? "Couldn’t read this icon.")
                }
                icons[i].durations = response.durations ?? []
                icons[i].plays = response.plays ?? 0
                icons[i].identity = identity
                icons[i].original = response.original
                icons[i].defaults = defaults
                icons[i].controls = preferences.icons[identity] ?? defaults
                jobs[id] = nil
                refresh(id)
            } catch {
                if !Task.isCancelled, let i = index(id) {
                    jobs[id] = nil
                    icons[i].working = false
                    icons[i].error = error.localizedDescription
                }
            }
        }
    }

    private func refresh(_ id: UUID) {
        guard let i = index(id), icons[i].controls != nil else { return }
        let url = icons[i].url
        icons[i].working = true
        icons[i].error = nil
        icons[i].revision += 1
        icons[i].completed = 0
        // Keep one render in flight. While dragging, display each completed frame
        // and skip straight to the latest controls. Only that frame can export.
        guard jobs[id] == nil else { return }
        jobs[id] = Task {
            defer { if !Task.isCancelled { jobs[id] = nil } }
            renderLoop: while !Task.isCancelled, let i = index(id), let controls = icons[i].controls {
                let revision = icons[i].revision
                let count = icons[i].frameCount
                let first = playhead?.id == id ? min(playhead?.frame ?? 0, count - 1) : 0
                var frames = Array(repeating: Response(), count: count)
                var failure: String?
                for offset in 0..<count {
                    // Request one frame at a time so other edits can interrupt
                    // a long render without waiting for the whole clip.
                    let frame = (first + offset) % count
                    let response: Response
                    do {
                        response = try await renderer.request(url, "render", controls, frame: frame)
                    } catch {
                        guard !Task.isCancelled else { return }
                        response = Response(error: error.localizedDescription)
                    }
                    guard !Task.isCancelled, let j = index(id) else { return }
                    if offset == 0 && response.error == nil { icons[j].preview = response }
                    if icons[j].revision != revision { continue renderLoop }
                    if let error = response.error {
                        failure = error
                        break
                    }
                    frames[frame] = response
                    if count > 1 { icons[j].completed = offset + 1 }
                }
                guard let j = index(id) else { return }
                if failure == nil {
                    icons[j].frames = count > 1 ? frames : []
                    icons[j].preview = frames[first]
                } else {
                    icons[j].preview = nil
                    icons[j].frames = []
                }
                icons[j].error = failure
                icons[j].working = false
                if let identity = icons[j].identity, icons[j].ready {
                    let saved = controls == icons[j].defaults ? nil : controls
                    if preferences.icons[identity] != saved {
                        preferences.icons[identity] = saved
                        persist()
                    }
                }
                if active == id && page == .edit { compare(id) }
                return
            }
        }
    }

    private func compare(_ id: UUID) {
        comparisons?.cancel()
        guard let icon = current, let controls = icon.controls, !icon.working else { return }
        let url = icon.url
        let frame = playhead?.id == id ? min(playhead?.frame ?? 0, icon.frameCount - 1) : 0
        comparisons = Task {
            // Leave the worker free for the live preview until input settles.
            try? await Task.sleep(for: .milliseconds(120))
            for mode in ["auto", "alpha", "light"] {
                guard !Task.isCancelled, let j = index(id), active == id else { return }
                if mode == controls.mode {
                    icons[j].alternatives[mode] = icon.preview?.deck
                    if icon.ready { icons[j].unavailable.remove(mode) }
                    else { icons[j].unavailable.insert(mode) }
                    continue
                }
                var alternative = controls
                alternative.mode = mode
                do {
                    let result = try await renderer.request(url, "thumbnail", alternative, frame: frame)
                    guard !Task.isCancelled, active == id, let i = index(id) else { return }
                    icons[i].alternatives[mode] = result.deck
                    if result.deck == nil { icons[i].unavailable.insert(mode) }
                    else { icons[i].unavailable.remove(mode) }
                } catch { return }
            }
        }
    }

    func select(_ id: UUID) {
        active = id
        page = .edit
        compare(id)
    }

    func change(_ update: (inout Controls) -> Void) {
        guard let id = active, let i = index(id), var controls = icons[i].controls else { return }
        update(&controls)
        guard controls != icons[i].controls else { return }
        comparisons?.cancel()
        icons[i].controls = controls
        lastExport = nil
        refresh(id)
    }

    func binding<T>(_ key: WritableKeyPath<Controls, T>, _ fallback: T) -> Binding<T> {
        Binding(get: { self.current?.controls?[keyPath: key] ?? fallback },
                set: { value in self.change { $0[keyPath: key] = value } })
    }

    func savePreset(_ name: String) {
        guard let item = current, item.ready, let c = item.controls else { return }
        preferences.presets[name] = c
        persist()
    }

    func deletePreset(_ name: String) {
        preferences.presets[name] = nil
        persist()
    }

    @discardableResult
    func moveKey(_ id: UUID, to target: Int) -> Bool {
        guard deck.move(id, to: target) else { return false }
        scene = min(scene, deck.pageCount - 1)
        return true
    }

    func resetLayout() {
        var layout = DeckLayout()
        for icon in icons { layout.add(icon.id) }
        deck = layout
        scene = min(scene, deck.pageCount - 1)
    }

    func remove(_ id: UUID) {
        guard let i = index(id) else { return }
        jobs.removeValue(forKey: id)?.cancel()
        icons.remove(at: i)
        deck.remove(id)
        if active == id {
            comparisons?.cancel()
            active = icons.isEmpty ? nil : icons[min(i, icons.count - 1)].id
            if let active, page == .edit { compare(active) }
        }
        if icons.isEmpty { page = .drop }
        scene = min(scene, deck.pageCount - 1)
    }

    func clear() {
        jobs.values.forEach { $0.cancel() }
        comparisons?.cancel()
        jobs.removeAll()
        active = nil
        playhead = nil
        icons = []
        deck = DeckLayout()
        scene = 0
        page = .drop
    }

    func export(_ items: [Icon], frameIndex: Int? = nil) {
        guard !exporting, !items.isEmpty, items.allSatisfy(\.ready) else { return }
        let picker = NSOpenPanel()
        picker.canChooseFiles = false
        picker.canChooseDirectories = true
        picker.canCreateDirectories = true
        picker.prompt = "Export here"
        if let frameIndex {
            picker.message = "Save frame \(frameIndex + 1) of \(items[0].name) as 128 px and 512 px PNGs in a new folder."
        } else {
            picker.message = "Create a new folder with Stream Deck keys, 512 px masters and settings."
        }
        if picker.runModal() == .OK, let url = picker.url {
            exporting = true
            Task {
                do {
                    lastExport = try await Task.detached {
                        try await writeBatch(items, into: url, frameIndex: frameIndex)
                    }.value
                    if let lastExport { NSWorkspace.shared.open(lastExport.appendingPathComponent("Stream Deck")) }
                } catch { message = error.localizedDescription }
                exporting = false
            }
        }
    }
}

func writeBatch(_ items: [Icon], into destination: URL, frameIndex: Int? = nil) async throws -> URL {
    if let frameIndex {
        guard items.count == 1, items[0].ready, items[0].animated,
              items[0].frames.indices.contains(frameIndex) else {
            throw StudioError("Choose a frame from one finished animation.")
        }
    }
    let name = "Anaglyph Icon Maker " + Date().formatted(.iso8601.year().month().day().time(includingFractionalSeconds: false))
        .replacingOccurrences(of: ":", with: "-")
    var folder = destination.appendingPathComponent(name)
    var suffix = 1
    while fileManager.fileExists(atPath: folder.path) {
        suffix += 1
        folder = destination.appendingPathComponent("\(name) (\(suffix))")
    }
    try fileManager.createDirectory(at: folder, withIntermediateDirectories: false)
    let keys = folder.appendingPathComponent("Stream Deck")
    let masters = folder.appendingPathComponent("Masters")
    try fileManager.createDirectory(at: keys, withIntermediateDirectories: false)
    try fileManager.createDirectory(at: masters, withIntermediateDirectories: false)
    var settings = [String: Controls]()
    let encoderWorker = Renderer()
    for item in items {
        // Take both PNGs from the same rendered frame before GIF quantization.
        let rendered = frameIndex.map { item.frames[$0] } ?? item.preview
        guard item.ready, var deck = rendered?.deck, var master = rendered?.master else {
            throw StudioError("An icon hasn’t finished rendering.")
        }
        if item.animated && frameIndex == nil {
            deck = try await encoderWorker.encode(item.frames.compactMap(\.deck), durations: item.durations, plays: item.plays)
            master = try await encoderWorker.encode(item.frames.compactMap(\.master), durations: item.durations, plays: item.plays)
        }
        let base = item.name + (frameIndex.map { " - frame \($0 + 1)" } ?? "")
        let ext = frameIndex == nil ? item.outputExtension : ".png"
        var file = base + ext
        var number = 1
        while fileManager.fileExists(atPath: keys.appendingPathComponent(file).path) {
            number += 1
            file = "\(base) (\(number))" + ext
        }
        try deck.write(to: keys.appendingPathComponent(file), options: .withoutOverwriting)
        try master.write(to: masters.appendingPathComponent(file), options: .withoutOverwriting)
        settings[file] = item.controls
    }
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
    try encoder.encode(settings).write(to: folder.appendingPathComponent("Settings.json"))
    return folder
}

// Use the property wrapper on command-line SDKs without the SwiftUI macro plugin.
typealias ViewState<Value> = SwiftUI.State<Value>
