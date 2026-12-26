import SwiftUI
import AppKit
import UniformTypeIdentifiers

let mint = Color(red: 0.34, green: 0.89, blue: 0.78)
let ink = Color(red: 0.062, green: 0.070, blue: 0.084)
let panel = Color(red: 0.105, green: 0.114, blue: 0.132)
let lineColor = Color.white.opacity(0.10)
let secondary = Color(white: 0.71)

struct ActionStyle: ButtonStyle {
    var primary = false
    @Environment(\.isEnabled) var enabled
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.font(.system(size: 13, weight: .semibold))
            .padding(.horizontal, 15).frame(height: 34)
            .foregroundStyle(primary ? ink : .white)
            .background(primary ? mint : Color.white.opacity(0.085), in: RoundedRectangle(cornerRadius: 9))
            .opacity(enabled ? (configuration.isPressed ? 0.62 : 1) : 0.4)
    }
}

struct Brand: View {
    var body: some View {
        HStack(spacing: 10) {
            ZStack {
                RoundedRectangle(cornerRadius: 10).fill(Color.black.opacity(0.85))
                Group {
                    Circle().fill(Color(red: 0.06, green: 0.80, blue: 0.70)).offset(x: -4, y: -3)
                    Circle().fill(Color(red: 0.78, green: 0.14, blue: 0.57)).offset(x: 4, y: 3).blendMode(.screen)
                }.frame(width: 19, height: 19)
            }.frame(width: 36, height: 36).compositingGroup()
            Text("Anaglyph Icon Maker").font(.system(size: 17, weight: .semibold)).tracking(-0.4)
        }
    }
}

struct Picture: View {
    let data: Data?
    let size: CGFloat
    var radius: CGFloat = 10
    var loading = false
    var body: some View {
        ZStack {
            Color.black
            if let data, let image = NSImage(data: data) {
                Image(nsImage: image).resizable().interpolation(.high).scaledToFit()
            } else if loading {
                ProgressView().controlSize(.small)
            } else {
                Image(systemName: "photo").foregroundStyle(secondary)
            }
        }
        .frame(width: size, height: size)
        .clipShape(RoundedRectangle(cornerRadius: radius))
        .overlay(RoundedRectangle(cornerRadius: radius).strokeBorder(lineColor))
    }
}

struct WorkspaceView: View {
    @EnvironmentObject var studio: Studio
    @ViewState private var confirmClear = false
    var body: some View {
        VStack(spacing: 0) {
            header
            Divider()
            if studio.page == .edit, let icon = studio.current {
                Editor(icon: icon).id(icon.id)
            } else {
                QuickDrop()
            }
            Divider()
            footer
        }
        .background(ink)
        .foregroundStyle(.white)
        .tint(mint)
        .preferredColorScheme(.dark)
        .frame(minWidth: 930, minHeight: 655)
        .overlay {
            if studio.dropTarget {
                RoundedRectangle(cornerRadius: 12).fill(mint.opacity(0.08))
                    .strokeBorder(mint, lineWidth: 2).padding(6).allowsHitTesting(false)
            }
        }
        .onDrop(of: [.fileURL], isTargeted: $studio.dropTarget) { studio.acceptDrop($0) }
        .sheet(isPresented: $studio.showDeck) { KeypadPreview().environmentObject(studio) }
        .alert("Anaglyph Icon Maker", isPresented: Binding(get: { studio.message != nil }, set: { if !$0 { studio.message = nil } })) {
            Button("OK") { studio.message = nil }
        } message: { Text(studio.message ?? "") }
        .confirmationDialog("Clear this batch?", isPresented: $confirmClear) {
            Button("Clear batch", role: .destructive) { studio.clear() }
            Button("Cancel", role: .cancel) {}
        } message: { Text("Originals, saved adjustments and exports will stay on disk.") }
    }

    var header: some View {
        ZStack {
            HStack {
                Brand()
                Spacer()
                if !studio.icons.isEmpty {
                    Button { studio.showDeck = true } label: { Label("Deck preview", systemImage: "square.grid.3x3") }
                        .buttonStyle(ActionStyle())
                }
            }
            HStack(spacing: 2) {
                ForEach(Workspace.allCases, id: \.self) { tab in
                    let chosen = studio.page == tab
                    Button {
                        if tab == .edit, let id = studio.active { studio.select(id) }
                        else { studio.page = tab }
                    } label: {
                        Label(tab.rawValue, systemImage: tab == .drop ? "square.and.arrow.down" : "slider.horizontal.3")
                            .font(.system(size: 13, weight: .medium))
                            .frame(width: 118, height: 30)
                            .foregroundStyle(chosen ? .white : secondary)
                            .background(chosen ? Color.white.opacity(0.12) : .clear, in: RoundedRectangle(cornerRadius: 7))
                            .contentShape(Rectangle())
                    }.buttonStyle(.plain)
                        .disabled(tab == .edit && studio.active == nil)
                        .help(tab == .edit && studio.active == nil ? "Add an icon to start editing" : tab.rawValue)
                }
            }.padding(4).background(ink, in: RoundedRectangle(cornerRadius: 10))
        }.padding(.horizontal, 24).frame(height: 68).background(panel)
    }

    var footer: some View {
        HStack(spacing: 14) {
            if studio.icons.isEmpty {
                Label("Local processing", systemImage: "lock").foregroundStyle(secondary)
            } else {
                if studio.busy > 0 {
                    ProgressView().controlSize(.small)
                    Text("Rendering \(studio.busy)…")
                } else {
                    Image(systemName: "checkmark.circle.fill").foregroundStyle(mint)
                    Text("\(studio.ready.count) of \(studio.icons.count) ready")
                }
                if let url = studio.lastExport {
                    Button("Show last export") { NSWorkspace.shared.open(url) }
                        .buttonStyle(.link)
                } else if studio.page == .drop {
                    Button("Clear batch") { confirmClear = true }.buttonStyle(.plain).foregroundStyle(secondary)
                } else if studio.current?.controls != studio.current?.defaults && studio.current?.ready == true {
                    Text("Adjustments saved").foregroundStyle(secondary)
                }
            }
            Spacer()
            if studio.exporting {
                ProgressView().controlSize(.small)
                Text("Exporting…")
            } else if studio.icons.isEmpty {
                Text("128 px keys  ·  512 px masters").foregroundStyle(secondary)
            } else {
                if studio.page == .edit, let item = studio.current {
                    Button("Export icon…") { studio.export([item]) }
                        .buttonStyle(ActionStyle()).disabled(!item.ready || studio.exporting)
                }
                Button {
                    studio.export(studio.ready)
                } label: {
                    Label(studio.ready.count == studio.icons.count ? "Export all…" : "Export ready (\(studio.ready.count))…",
                          systemImage: "square.and.arrow.up")
                }
                .buttonStyle(ActionStyle(primary: true))
                .disabled(studio.ready.isEmpty || studio.busy > 0 || studio.exporting)
                .keyboardShortcut("e", modifiers: [.command, .shift])
            }
        }.font(.system(size: 13)).padding(.horizontal, 24).frame(height: 62).background(panel)
    }
}

struct QuickDrop: View {
    @EnvironmentObject var studio: Studio

    var body: some View {
        if studio.icons.isEmpty {
            VStack(spacing: 0) {
                Spacer()
                VStack(spacing: 16) {
                    HStack(spacing: -10) {
                        ForEach(["waveform", "bolt", "planet"], id: \.self) { name in
                            let center = name == "bolt"
                            Picture(data: try? Data(contentsOf: project.appendingPathComponent("docs/samples/\(name).png")),
                                    size: center ? 120 : 98, radius: 21)
                                .shadow(color: .black.opacity(0.34), radius: 10, y: 5)
                                .rotationEffect(.degrees(center ? 0 : (name == "waveform" ? -12 : 12)))
                                .offset(y: center ? -7 : 6).zIndex(center ? 1 : 0)
                        }
                    }.padding(.bottom, 10)
                    Text("Drop your icons here").font(.system(size: 28, weight: .semibold)).tracking(-0.7)
                    Text("Add PNG, SVG, JPG, GIF or WebP files. Animated icons keep their motion.")
                        .foregroundStyle(secondary).multilineTextAlignment(.center).font(.system(size: 14))
                    HStack(spacing: 12) {
                        Button { studio.browse() } label: { Label("Choose files…", systemImage: "plus") }
                            .buttonStyle(ActionStyle(primary: true))
                        Button("Try 8 sample icons") { studio.samples() }.buttonStyle(ActionStyle())
                    }.padding(.top, 8)
                }.frame(maxWidth: 750).padding(.vertical, 62)
                .background(RadialGradient(colors: [Color(red: 0.12,green: 0.16,blue: 0.18), panel],
                                           center: .top, startRadius: 20, endRadius: 390),
                            in: RoundedRectangle(cornerRadius: 22))
                .overlay(RoundedRectangle(cornerRadius: 22).strokeBorder(Color.white.opacity(0.22),
                         style: StrokeStyle(lineWidth: 1.4, dash: [6, 6])))
                Spacer()
            }.padding(32).frame(maxWidth: .infinity, maxHeight: .infinity)
        } else {
            VStack(alignment: .leading, spacing: 16) {
                HStack {
                    VStack(alignment: .leading, spacing: 5) {
                        Text("Quick Drop").font(.system(size: 23, weight: .semibold))
                        Text("Drop more files anywhere or select an icon to fine-tune it.").foregroundStyle(secondary)
                    }
                    Spacer()
                    Button { studio.browse() } label: { Label("Add files…", systemImage: "plus") }
                        .buttonStyle(ActionStyle())
                }.padding(.horizontal, 25).padding(.top, 22)
                ScrollView {
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 181), spacing: 14)], spacing: 14) {
                        ForEach(studio.icons) { item in
                            VStack(spacing: 9) {
                                Button {
                                    studio.select(item.id)
                                } label: {
                                    VStack(spacing: 10) {
                                        if let error = item.error, item.controls == nil {
                                            VStack(spacing: 8) {
                                                Image(systemName: "exclamationmark.triangle").foregroundStyle(.orange)
                                                Text(error).font(.caption).lineLimit(5).multilineTextAlignment(.center)
                                            }.frame(width: 128, height: 128)
                                        } else {
                                            PlayingKey(icon: item, size: 128, radius: 16)
                                        }
                                        Text(item.name).fontWeight(.medium).lineLimit(1).truncationMode(.middle)
                                    }.frame(maxWidth: .infinity).contentShape(Rectangle())
                                }.buttonStyle(.plain).help(item.url.path)
                                if item.error != nil {
                                    Button(item.controls == nil ? "Retry" : "Review settings") {
                                        if item.controls == nil { studio.start(item.id) } else { studio.select(item.id) }
                                    }.buttonStyle(.plain).foregroundStyle(.orange).help(item.error ?? "")
                                } else {
                                    Button { studio.select(item.id) } label: {
                                        Text(item.working ? (item.animated ? item.progress : "Rendering…") : (item.animated ? "GIF  ·  Fine-tune  ›" : "Fine-tune  ›")).font(.system(size: 12, weight: .medium))
                                    }.buttonStyle(.plain).foregroundStyle(mint)
                                }
                            }.padding(.vertical, 17).padding(.horizontal, 10)
                            .background(panel, in: RoundedRectangle(cornerRadius: 15))
                            .overlay(alignment: .topTrailing) {
                                Button { studio.remove(item.id) } label: {
                                    Image(systemName: "xmark").font(.system(size: 10, weight: .semibold))
                                        .frame(width: 23, height: 23).background(ink.opacity(0.95), in: Circle())
                                }.buttonStyle(.plain).help("Remove from batch").padding(6)
                            }
                        }
                    }.padding(.horizontal, 24).padding(.bottom, 24)
                }
            }
        }
    }
}
