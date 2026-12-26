import SwiftUI

struct PositionControls: View {
    @EnvironmentObject var studio: Studio
    let position: Placement
    @Binding var expanded: Bool

    var body: some View {
        DisclosureGroup(isExpanded: $expanded) {
            VStack(spacing: 12) {
                HStack(spacing: 8) {
                    axis(horizontal: true)
                    axis(horizontal: false)
                    Spacer(minLength: 0)
                    Button("Centre") { studio.change { $0.position.move(x: 0, y: 0) } }
                        .disabled(position.x == 0 && position.y == 0)
                        .help("Clear just the X and Y offsets")
                }
                HStack(spacing: 6) {
                    tool("Mirror", "arrow.left.and.right", active: position.mirror) {
                        studio.change { $0.position.reflect(horizontal: true) }
                    }.help("Mirror left to right")
                    tool("Flip", "arrow.up.and.down", active: position.flip) {
                        studio.change { $0.position.reflect(horizontal: false) }
                    }.help("Flip top to bottom")
                    tool("90°", "rotate.left") { studio.change { $0.position.turn(-90) } }
                        .accessibilityLabel("Rotate left 90 degrees").help("Rotate left 90°")
                    tool("90°", "rotate.right") { studio.change { $0.position.turn(90) } }
                        .accessibilityLabel("Rotate right 90 degrees").help("Rotate right 90°")
                }
                HStack {
                    Text("Angle")
                    degreeButton(-1)
                    Slider(value: Binding(get: { Double(position.angle) }, set: { value in
                        studio.change { $0.position.angle = Int(value.rounded()) }
                    }), in: -180...180)
                        .controlSize(.small).accessibilityLabel("Rotation angle")
                        .accessibilityValue("\(position.angle)°")
                    degreeButton(1)
                    Text("\(position.angle)°").monospacedDigit().foregroundStyle(mint)
                        .frame(width: 45, alignment: .trailing)
                }
                HStack {
                    Text("X and Y use the 128 px key").foregroundStyle(secondary)
                    Spacer()
                    Button("Reset transforms") { studio.change { $0.position = Placement() } }
                        .buttonStyle(.link).disabled(position == Placement())
                }.font(.caption)
            }.padding(.top, 9).padding(.bottom, 4)
        } label: {
            HStack {
                Text("Position & rotation").fontWeight(.medium)
                Spacer()
                if !expanded && position != Placement() {
                    Text("\(position.x), \(position.y) px  ·  \(position.angle)°")
                        .font(.caption).foregroundStyle(mint)
                }
            }.contentShape(Rectangle()).onTapGesture { expanded.toggle() }
        }
    }

    private func degreeButton(_ delta: Int) -> some View {
        let label = delta < 0 ? "Rotate left 1°" : "Rotate right 1°"
        return Button {
            studio.change { $0.position.turn(delta) }
        } label: {
            Image(systemName: delta < 0 ? "minus" : "plus")
                .font(.caption.bold()).frame(width: 21, height: 21)
                .background(ink, in: RoundedRectangle(cornerRadius: 5))
        }.buttonStyle(.plain).buttonRepeatBehavior(.enabled)
            .accessibilityLabel(label).help(label)
    }

    private func axis(horizontal: Bool) -> some View {
        let value = horizontal ? position.x : position.y
        return HStack(spacing: 0) {
            nudge(horizontal ? "left" : "up", horizontal ? -1 : 0, horizontal ? 0 : -1)
                .disabled(value <= -64)
            Text("\(horizontal ? "X" : "Y") \(value)").monospacedDigit()
                .frame(width: 45).font(.system(size: 12, weight: .medium))
            nudge(horizontal ? "right" : "down", horizontal ? 1 : 0, horizontal ? 0 : 1)
                .disabled(value >= 64)
        }.background(ink, in: RoundedRectangle(cornerRadius: 7))
    }

    private func nudge(_ direction: String, _ dx: Int, _ dy: Int) -> some View {
        Button {
            studio.change { $0.position.move(x: $0.position.x + dx, y: $0.position.y + dy) }
        } label: {
            Image(systemName: "arrow." + direction).font(.caption.bold())
                .frame(width: 26, height: 28).contentShape(Rectangle())
        }.buttonStyle(.plain).buttonRepeatBehavior(.enabled)
            .accessibilityLabel("Move \(direction) one pixel").help("Move \(direction) 1 px")
    }

    private func tool(_ title: String, _ symbol: String, active: Bool = false,
                      action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 5) { Image(systemName: symbol); Text(title) }
                .font(.system(size: 12, weight: .medium)).frame(maxWidth: .infinity, minHeight: 28)
                .foregroundStyle(active ? mint : .white)
                .background(active ? mint.opacity(0.13) : Color.white.opacity(0.08),
                            in: RoundedRectangle(cornerRadius: 7))
                .contentShape(Rectangle())
        }.buttonStyle(.plain)
    }
}

/// Convert the accumulated pointer translation to key pixels just once per
/// event. Keep the starting offsets fixed as the preview rerenders.
struct MoveArtwork: ViewModifier {
    @EnvironmentObject var studio: Studio
    let size: CGFloat
    @Binding var expanded: Bool
    @ViewState private var origin: Placement?
    @GestureState private var dragging = false

    func body(content: Content) -> some View {
        content
            .overlay {
                if dragging {
                    Path { path in
                        path.move(to: CGPoint(x: size / 2, y: 0))
                        path.addLine(to: CGPoint(x: size / 2, y: size))
                        path.move(to: CGPoint(x: 0, y: size / 2))
                        path.addLine(to: CGPoint(x: size, y: size / 2))
                    }.stroke(mint, style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
                        .shadow(color: .black, radius: 1).allowsHitTesting(false)
                }
            }
            .contentShape(Rectangle())
            .gesture(DragGesture(minimumDistance: 2)
                .updating($dragging) { _, state, _ in state = true }
                .onChanged { value in
                    guard let start = origin ?? studio.current?.controls?.position else { return }
                    if origin == nil {
                        origin = start
                        expanded = true
                    }
                    let dx = Int((128 * value.translation.width / size).rounded())
                    let dy = Int((128 * value.translation.height / size).rounded())
                    studio.change { $0.position.move(x: start.x + dx, y: start.y + dy) }
                }
                .onEnded { _ in origin = nil })
            .onChange(of: dragging) { _, active in if !active { origin = nil } }
            .help("Drag to move the artwork inside the key")
    }
}
