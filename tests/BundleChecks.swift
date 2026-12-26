import Foundation
@main @MainActor
struct BundleChecks {
    static func main() async throws {
        precondition(bundledRenderer != nil, "App could not locate its helper")
        precondition(defaultSettingsURL.path.contains("Application Support/Anaglyph Icon Maker/"))
        let scratch = fileManager.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try fileManager.createDirectory(at: scratch, withIntermediateDirectories: false)
        let studio = Studio(settingsURL: scratch.appendingPathComponent("settings.json"))
        defer { try? fileManager.removeItem(at: scratch) }
        studio.samples()
        for _ in 0..<1200 {
            if studio.busy == 0 { break }
            try await Task.sleep(for: .milliseconds(20))
        }
        precondition(studio.ready.count == 8, "Unexpected icons: \(studio.icons.compactMap(\.error))")
        let bolt = studio.ready.first { $0.name == "bolt" }!
        precondition(bolt.controls?.overlap == 100)
        let folder = try await writeBatch(studio.ready, into: scratch)
        let output = try Data(contentsOf: folder.appendingPathComponent("Stream Deck/bolt.png"))
        precondition(output == bolt.preview?.deck)
        print("Swift app bundle found renderer, loaded 8 sample keys and exported corrected bolt.")
    }
}
