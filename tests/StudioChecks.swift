import Foundation

// Compile with desktop/Studio.swift and desktop/DeckLayout.swift into .build/StudioChecks.
@main
@MainActor
struct StudioChecks {
    static func waitForRender(_ studio: Studio) async throws {
        for _ in 0..<1000 {
            if studio.busy == 0 {
                precondition(studio.icons.allSatisfy(\.ready), "Render failed: \(studio.icons.compactMap(\.error))")
                return
            }
            try await Task.sleep(for: .milliseconds(10))
        }
        fatalError("Renderer timed out")
    }

    static func main() async throws {
        let scratch = fileManager.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try fileManager.createDirectory(at: scratch, withIntermediateDirectories: false)
        defer { try? fileManager.removeItem(at: scratch) }
        let studio = Studio(settingsURL: scratch.appendingPathComponent("settings.json"))
        let svg = project.appendingPathComponent("sources/examples/bolt.svg")
        studio.add([svg])
        try await waitForRender(studio)
        let initial = studio.icons[0]
        precondition(initial.defaults?.mode == "light")
        studio.select(initial.id)
        studio.savePreset("Bolt")
        var intermediate = false
        for size in 52...100 {
            studio.change { $0.size = Double(size) }
            precondition(!studio.icons[0].ready)
            try await Task.sleep(for: .milliseconds(6))
            if studio.icons[0].working && studio.icons[0].preview?.deck != initial.preview?.deck {
                intermediate = true
            }
        }
        try await waitForRender(studio)
        precondition(intermediate, "No live frame during slider movement")
        let updated = studio.icons[0]
        precondition(studio.preferences.icons[initial.identity!]?.size == 100)
        let expected = try await Renderer().request(svg, "render", updated.controls)
        precondition(expected.master == updated.preview?.master && expected.deck == updated.preview?.deck)
        studio.change { $0 = initial.defaults! }
        try await waitForRender(studio)
        precondition(studio.preferences.icons.isEmpty && studio.preferences.presets["Bolt"] == initial.defaults)
        precondition(studio.icons[0].preview?.master == initial.preview?.master)

        // Existing presets omit placement. A modified preset must round-trip
        // without changing the saved copy of the old one.
        let legacy = try JSONEncoder().encode(initial.defaults!)
        precondition(!String(decoding: legacy, as: UTF8.self).contains("placement"))
        let decoded = try JSONDecoder().decode(Controls.self, from: legacy)
        precondition(decoded.position == Placement())
        studio.change {
            $0.position.move(x: 12, y: -7)
            $0.position.turn(90)
            $0.position.turn(1)
            $0.position.reflect(horizontal: true)
        }
        try await waitForRender(studio)
        let moved = studio.icons[0]
        let position = Placement(x: 12, y: -7, angle: -91, mirror: true)
        precondition(moved.controls?.placement == position)
        precondition(moved.preview?.deck != initial.preview?.deck)
        studio.savePreset("Moved")
        let restored = Studio(settingsURL: scratch.appendingPathComponent("settings.json"))
        precondition(restored.preferences.presets["Moved"]?.position == position)
        precondition(restored.preferences.presets["Bolt"]?.placement == nil)
        precondition(restored.preferences.icons[initial.identity!]?.position == position)
        let export = try await writeBatch([moved], into: scratch)
        let exported = try Data(contentsOf: export.appendingPathComponent("Stream Deck/bolt.png"))
        precondition(exported == moved.preview?.deck)
        let manifest = try Data(contentsOf: export.appendingPathComponent("Settings.json"))
        let settings = try JSONDecoder().decode([String: Controls].self, from: manifest)
        precondition(settings["bolt.png"]?.position == position)
        studio.change { $0.position.move(x: 0, y: 0) }
        precondition(studio.current?.controls?.position == Placement(angle: -91, mirror: true))
        studio.change { $0.position = Placement() }
        try await waitForRender(studio)
        precondition(studio.preferences.icons.isEmpty && studio.current?.controls == initial.defaults)

        let png = project.appendingPathComponent("docs/samples/planet.png")
        let copies = try (1...15).map { number in
            let url = scratch.appendingPathComponent("\(number).png")
            try fileManager.copyItem(at: png, to: url)
            return url
        }
        studio.add(copies)
        let order = studio.icons.map(\.id)
        precondition(studio.deck.pageCount == 2)
        precondition(!studio.moveKey(initial.id, to: 30))
        precondition(studio.moveKey(initial.id, to: 15))
        precondition(studio.deck.item(at: 0) == order[15])
        precondition(studio.moveKey(order[1], to: 29))
        precondition(studio.deck.item(at: 1) == nil && studio.deck.item(at: 29) == order[1])
        precondition(studio.icons.map(\.id) == order)
        studio.scene = 1
        studio.remove(initial.id)
        precondition(studio.scene == 1 && studio.deck.item(at: 29) == order[1])
        studio.resetLayout()
        precondition(studio.scene == 0 && studio.deck.slots.compactMap { $0 } == Array(order.dropFirst()))
        studio.clear()
        precondition(studio.deck.slots.isEmpty && studio.icons.isEmpty)
        for sample in ["orbit-source.gif", "levels-source.webp"] {
            let input = project.appendingPathComponent("previews/animation-samples/").appendingPathComponent(sample)
            studio.add([input])
            try await waitForRender(studio)
            studio.change { $0.position = Placement(x: 4, y: -3, angle: 30) }
            try await waitForRender(studio)
            let clip = studio.icons[0]
            precondition(clip.animated && clip.frames.count > 5)
            let selected = clip.frames[5]
            precondition(selected.deck != clip.frames[0].deck)
            let still = try await writeBatch([clip], into: scratch, frameIndex: 5)
            let file = clip.name + " - frame 6.png"
            for (folder, bytes) in [("Stream Deck", selected.deck), ("Masters", selected.master)] {
                let directory = still.appendingPathComponent(folder)
                let names = try fileManager.contentsOfDirectory(atPath: directory.path)
                precondition(names == [file])
                let image = try Data(contentsOf: directory.appendingPathComponent(file))
                precondition(image == bytes && image.starts(with: [137, 80, 78, 71]))
            }
            let json = try Data(contentsOf: still.appendingPathComponent("Settings.json"))
            let saved = try JSONDecoder().decode([String: Controls].self, from: json)
            precondition(saved[file] == clip.controls && studio.current?.animated == true)
            do {
                _ = try await writeBatch([clip], into: scratch, frameIndex: clip.frameCount)
                fatalError("Export accepted an out-of-range frame")
            } catch is StudioError {}
            studio.clear()
        }
        studio.samples()
        try await waitForRender(studio)
        precondition(studio.icons.count == 8)
        for icon in studio.icons {
            let path = project.appendingPathComponent("docs/samples/").appendingPathComponent(icon.name + ".png")
            let example = try Data(contentsOf: path)
            precondition(example.starts(with: [137, 80, 78, 71]))
        }
        print("Eight samples, live previews, reset, presets, layout and selected-frame PNG exports passed")
    }
}
