import SwiftUI
import AppKit

final class Delegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

@main
struct AnaglyphApp: App {
    @NSApplicationDelegateAdaptor(Delegate.self) var delegate
    @StateObject private var studio = Studio()

    var body: some Scene {
        Window("Anaglyph Icon Maker", id: "studio") {
            WorkspaceView().environmentObject(studio)
                .onOpenURL { url in studio.add([url]) }
        }
        .defaultSize(width: 1120, height: 790)
        .windowResizability(.contentMinSize)
        .commands {
            CommandGroup(replacing: .newItem) {
                Button("Add icons…") { studio.browse() }.keyboardShortcut("o")
                Button("Try sample icons") { studio.samples() }
                Divider()
                Button("Export selected icon…") {
                    if let item = studio.current { studio.export([item]) }
                }.disabled(studio.current?.ready != true).keyboardShortcut("e")
                Button("Show exports") {
                    if let url = studio.lastExport { NSWorkspace.shared.open(url) }
                }.disabled(studio.lastExport == nil)
            }
        }
    }
}
