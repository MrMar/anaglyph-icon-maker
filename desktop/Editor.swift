import SwiftUI

struct Editor: View {
    @EnvironmentObject var studio: Studio
    let icon: Icon
    @ViewState private var mask = false
    @ViewState private var zoom = false
    @ViewState private var playback = Playback()
    @ViewState private var positioning = false
    @ViewState private var advanced = false
    @ViewState private var presetName = ""
    @ViewState private var saving = false
    @ViewState private var deleting: String?
    private let methods = [("auto","Auto"), ("alpha","Default"), ("light","Near-white")]

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 0) {
                stage
                Divider()
                if let controls = icon.controls {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 12) {
                            presets
                            Divider()
                            VStack(alignment: .leading, spacing: 10) {
                                Text("Background removal").font(.headline)
                                HStack(spacing: 9) {
                                    ForEach(methods, id: \.0) { method in
                                        choice(method.0, method.1, selected: controls.mode == method.0)
                                    }
                                }
                            }
                            if controls.mode == "light" {
                                slider("White threshold", \.threshold, 0...254, suffix: "")
                            }
                            slider("Icon size", \.size, 10...150)
                            PositionControls(position: controls.position, expanded: $positioning)
                            slider("Colour separation", \.split, 0...12, step: 0.5, suffix: " px")
                            slider("Brightness", \.brightness, 25...175)
                            slider("Vignette", \.vignette, 0...100)
                            Divider()
                            HStack {
                                Toggle("Glow", isOn: studio.binding(\.glow, false))
                                Spacer()
                                Toggle("Protect cutouts", isOn: studio.binding(\.protect, true))
                                    .help("Reduce colour bleed inside holes and enclosed lines")
                            }.toggleStyle(.switch).controlSize(.small)
                            DisclosureGroup("More controls", isExpanded: $advanced) {
                                VStack(alignment: .leading, spacing: 14) {
                                    slider("Small detail offset", \.detail, 0...100)
                                    slider("Overlap in gaps", \.overlap, 0...100)
                                    Toggle("Preserve original canvas", isOn: studio.binding(\.canvas, false))
                                        .help("Keep related symbols aligned using the source canvas")
                                    Toggle("Invert cutout", isOn: studio.binding(\.invert, false))
                                }.padding(.top, 10)
                            }
                        }.padding(.horizontal, 22).padding(.vertical, 16)
                    }.frame(width: 350).background(panel)
                }
            }
            Divider()
            tray
        }
        .alert("Save preset", isPresented: $saving) {
            TextField("Preset name", text: $presetName)
            Button("Cancel", role: .cancel) {}
            Button("Save") { studio.savePreset(cleanName) }
                .disabled(cleanName.isEmpty || studio.preferences.presets[cleanName] != nil)
        } message: { Text("Choose a unique name for this combination of settings.") }
        .confirmationDialog("Delete this preset?", isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } }),
                            presenting: deleting) { name in
            Button("Delete “\(name)”", role: .destructive) { studio.deletePreset(name) }
            Button("Cancel", role: .cancel) {}
        }
    }

    var cleanName: String { presetName.trimmingCharacters(in: .whitespacesAndNewlines) }

    private var resetTitle: String {
        guard let mode = methods.first(where: { $0.0 == icon.defaults?.mode }) else { return "Reset icon" }
        return "Reset to " + mode.1
    }

    var presets: some View {
        HStack {
            Menu {
                Button("Save as preset…") { presetName = ""; saving = true }.disabled(!icon.ready)
                if !studio.preferences.presets.isEmpty {
                    Divider()
                    ForEach(studio.preferences.presets.keys.sorted(), id: \.self) { name in
                        Button(name) {
                            if let value = studio.preferences.presets[name] { studio.change { $0 = value } }
                        }
                    }
                    Divider()
                    Menu("Delete preset") {
                        ForEach(studio.preferences.presets.keys.sorted(), id: \.self) { name in
                            Button(name) { deleting = name }
                        }
                    }
                }
            } label: { Label("Presets", systemImage: "slider.horizontal.3") }.fixedSize()
            Spacer()
            Button {
                if let defaults = icon.defaults {
                    studio.change { $0 = defaults }
                    mask = false
                }
            } label: { Label(resetTitle, systemImage: "arrow.counterclockwise") }
                .buttonStyle(.plain).foregroundStyle(secondary)
                .help("Restore all starting settings for this file. Named presets stay saved.")
        }
    }

    func choice(_ mode: String, _ title: String, selected: Bool) -> some View {
        let missing = icon.unavailable.contains(mode)
        let pic = selected ? icon.preview?.deck : icon.alternatives[mode]
        return Button {
            studio.change { $0.mode = mode }
        } label: {
            VStack(spacing: 6) {
                if missing && pic == nil {
                    Text("No detail").font(.caption).foregroundStyle(secondary).frame(width: 68, height: 68)
                } else {
                    Picture(data: pic, size: 68, radius: 8, loading: pic == nil)
                }
                Text(title).font(.system(size: 12, weight: .medium))
            }.frame(maxWidth: .infinity).padding(.vertical, 9)
            .foregroundStyle(selected ? mint : .white)
            .background(selected ? mint.opacity(0.08) : ink.opacity(0.5), in: RoundedRectangle(cornerRadius: 10))
            .overlay(RoundedRectangle(cornerRadius: 10).strokeBorder(selected ? mint : lineColor, lineWidth: selected ? 1.5 : 1))
            .contentShape(Rectangle())
        }.buttonStyle(.plain)
        .help(mode == "auto" ? "Separate the symbol from its background" :
              mode == "alpha" ? "Use transparency or, for opaque images, brightness" : "Keep only near-white artwork")
    }

    func slider(_ label: String, _ path: WritableKeyPath<Controls, Double>, _ range: ClosedRange<Double>,
                step: Double = 1, suffix: String = "%") -> some View {
        let value = studio.binding(path, range.lowerBound)
        let display = value.wrappedValue.formatted(.number.precision(.fractionLength(0...1))) + suffix
        return VStack(spacing: 2) {
            HStack {
                Text(label)
                Spacer()
                Text(display).foregroundStyle(mint).monospacedDigit()
            }
            Slider(value: Binding(get: { value.wrappedValue }, set: {
                value.wrappedValue = ($0 / step).rounded() * step
            }), in: range).controlSize(.small)
                .accessibilityLabel(label).accessibilityValue(display)
        }
    }

    var stage: some View {
        let visible = icon.displayFrame(playback.frame)
        return VStack(spacing: icon.animated ? 10 : 16) {
            HStack(spacing: 12) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(icon.url.lastPathComponent).font(.system(size: 20, weight: .semibold))
                        .lineLimit(1).truncationMode(.middle).help(icon.url.path)
                    Text(mask ? "White areas become the icon" : "Drag a preview to reposition the artwork")
                        .foregroundStyle(secondary).font(.system(size: 12))
                }
                Spacer()
                if icon.working { ProgressView().controlSize(.small) }
                Button { zoom.toggle() } label: {
                    Image(systemName: zoom ? "minus.magnifyingglass" : "plus.magnifyingglass")
                        .frame(width: 32, height: 32).background(panel, in: RoundedRectangle(cornerRadius: 8))
                }.buttonStyle(.plain).help(zoom ? "Show key sizes" : "Inspect the master")
            }
            Spacer()
            if let error = icon.error {
                Image(systemName: "exclamationmark.triangle").font(.title).foregroundStyle(.orange)
                Text(error).multilineTextAlignment(.center).foregroundStyle(secondary).textSelection(.enabled)
                if icon.controls == nil {
                    Button("Try again") { studio.start(icon.id) }.buttonStyle(ActionStyle())
                }
            } else if zoom {
                GeometryReader { geo in
                    sample(mask ? visible?.mask : visible?.master, min(380, min(geo.size.width, max(60, geo.size.height-37))),
                           mask ? "Cutout" : "512 px master")
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                }
            } else {
                HStack(spacing: 26) {
                    sample(visible?.original ?? icon.original, 114, "Original", movable: false)
                    Image(systemName: "arrow.right").foregroundStyle(secondary)
                    sample(mask ? visible?.mask : visible?.deck, 128, "128 px")
                    sample(mask ? visible?.mask : visible?.small, 72, "72 px")
                }
            }
            Spacer()
            if icon.animated && icon.error == nil {
                Transport(icon: icon, playback: $playback)
            }
            Toggle("Show cutout", isOn: $mask).toggleStyle(.switch).controlSize(.small)
                .padding(.bottom, 12).disabled(icon.error != nil)
        }.padding(25).frame(maxWidth: .infinity, maxHeight: .infinity)
        .modifier(PlaybackClock(icon: icon, playback: $playback))
        .onChange(of: playback.frame, initial: true) { _, value in
            studio.playhead = (icon.id, value)
        }
    }

    func sample(_ data: Data?, _ size: CGFloat, _ label: String, movable: Bool = true) -> some View {
        let image = Picture(data: data, size: size, radius: size * 0.12, loading: icon.working)
        return VStack(spacing: 12) {
            Group {
                if movable { image.modifier(MoveArtwork(size: size, expanded: $positioning)) }
                else { image }
            }
                .shadow(color: .black.opacity(0.25), radius: 10, y: 5)
                .frame(height: zoom ? size : 128)
            Text(label).font(.system(size: 12)).foregroundStyle(secondary)
        }
    }

    var tray: some View {
        HStack(spacing: 14) {
            Button { studio.browse() } label: {
                Image(systemName: "plus").font(.title3).foregroundStyle(mint)
                    .frame(width: 45, height: 52)
                    .background(mint.opacity(0.07), in: RoundedRectangle(cornerRadius: 9))
            }.buttonStyle(.plain).help("Add files")
            ScrollViewReader { reader in
                ScrollView(.horizontal, showsIndicators: true) {
                    LazyHStack(spacing: 9) {
                        ForEach(studio.icons) { item in
                            Button { studio.select(item.id) } label: {
                                HStack(spacing: 8) {
                                    Picture(data: item.preview?.deck ?? item.original, size: 46, radius: 6, loading: item.working)
                                    Text(item.name).lineLimit(1).truncationMode(.middle).font(.system(size: 12, weight: .medium))
                                }.frame(width: 139, alignment: .leading).padding(6)
                                .background(item.id == icon.id ? mint.opacity(0.08) : panel, in: RoundedRectangle(cornerRadius: 9))
                                .overlay(RoundedRectangle(cornerRadius: 9).strokeBorder(item.id == icon.id ? mint : lineColor))
                                .contentShape(Rectangle())
                            }.buttonStyle(.plain).id(item.id).help(item.url.lastPathComponent)
                            .contextMenu { Button("Remove from batch") { studio.remove(item.id) } }
                        }
                    }.padding(.vertical, 10)
                }.onAppear { reader.scrollTo(icon.id, anchor: .center) }
            }
        }.padding(.horizontal, 22).frame(height: 88)
    }
}

struct KeypadPreview: View {
    @EnvironmentObject var studio: Studio
    @ViewState private var moving: UUID?
    @GestureState private var drag: DragGesture.Value?
    private let columns = 5
    private let keySize: CGFloat = 72
    private let gap: CGFloat = 14

    private func position(_ point: CGPoint) -> Int? {
        let pitch = keySize + gap
        let col = Int(floor((point.x + gap / 2) / pitch))
        let row = Int(floor((point.y + gap / 2) / pitch))
        guard (0..<columns).contains(col), (0..<(DeckLayout.capacity / columns)).contains(row) else { return nil }
        return studio.scene * DeckLayout.capacity + row * columns + col
    }

    private var dragKeys: some Gesture {
        DragGesture(minimumDistance: 4)
            .updating($drag) { value, state, _ in
                if let origin = position(value.startLocation), studio.deck.item(at: origin) != nil {
                    state = value
                }
            }
            .onEnded { value in
                guard let origin = position(value.startLocation), let id = studio.deck.item(at: origin),
                      let target = position(value.location) else { return }
                moving = nil
                studio.moveKey(id, to: target)
            }
    }
    private var pageCount: Int { studio.deck.pageCount }

    var body: some View {
        VStack(spacing: 18) {
            HStack {
                VStack(alignment: .leading, spacing: 4) {
                    Text("Deck preview").font(.title2.bold())
                    Text(moving == nil ? "Drag to move or swap. Click to fine-tune." :
                            "Click a destination on any page.").foregroundStyle(secondary)
                }
                Spacer()
                if moving != nil { Button("Cancel move") { moving = nil } }
                Button("Done") { studio.showDeck = false }.keyboardShortcut(.defaultAction)
            }
            LazyVGrid(columns: Array(repeating: GridItem(.fixed(keySize), spacing: gap), count: columns), spacing: gap) {
                ForEach(0..<DeckLayout.capacity, id: \.self) { pos in
                    key(at: studio.scene * DeckLayout.capacity + pos)
                }
            }
            .frame(width: CGFloat(columns) * (keySize + gap) - gap)
            .highPriorityGesture(dragKeys)
            .padding(27).background(Color(white: 0.17), in: RoundedRectangle(cornerRadius: 25))
            HStack {
                Button { studio.scene -= 1 } label: { Image(systemName: "chevron.left") }
                    .disabled(studio.scene == 0).accessibilityLabel("Previous page")
                Text("Page \(studio.scene + 1) of \(pageCount)").frame(width: 92)
                Button { studio.scene += 1 } label: { Image(systemName: "chevron.right") }
                    .disabled(studio.scene + 1 >= pageCount).accessibilityLabel("Next page")
                Spacer()
                Button("Reset layout") {
                    moving = nil
                    studio.resetLayout()
                }.help("Return the preview to batch order")
            }
            Text("72 px keys  ·  Preview only  ·  Right-click a key to move it across pages")
                .font(.caption).foregroundStyle(secondary)
        }.padding(25).frame(width: 530).background(ink).preferredColorScheme(.dark)
    }

    private func key(at index: Int) -> some View {
        let id = studio.deck.item(at: index)
        let item = studio.icons.first { $0.id == id }
        let dragging = drag.flatMap { position($0.startLocation) } == index
        let highlight = drag.flatMap { position($0.location) } == index || (moving != nil && moving == id)
        return ZStack {
            RoundedRectangle(cornerRadius: 12).fill(Color.black)
            if let item {
                PlayingKey(icon: item, size: keySize, radius: 12).id(item.id)
                    .opacity(dragging ? 0.72 : 1)
                    .offset(dragging ? drag?.translation ?? .zero : .zero)
                    .contextMenu { Button("Move key…") { moving = item.id } }
            }
        }
        .frame(width: keySize, height: keySize)
        .zIndex(dragging ? 1 : 0)
        .overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(highlight ? mint : .clear, lineWidth: 2)
            .allowsHitTesting(false))
        .contentShape(Rectangle())
        .onTapGesture {
            if let moving {
                studio.moveKey(moving, to: index)
                self.moving = nil
            } else if let id {
                studio.showDeck = false
                studio.select(id)
            }
        }
        .help(item?.name ?? "Empty key")
        .accessibilityLabel(item?.name ?? "Empty key")
        .accessibilityAddTraits(.isButton)
    }
}
