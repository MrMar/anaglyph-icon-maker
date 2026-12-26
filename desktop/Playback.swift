import SwiftUI

/// A playhead local to one view. The editor shares one clock across all three
/// images, while each key in the deck follows its own timeline.
struct Playback {
    var frame = 0
    var playing = true
    var finished = false
    var completedPlays = 0

    mutating func seek(_ index: Int) {
        frame = index
        playing = false
        finished = false
        completedPlays = 0
    }

    mutating func toggle() {
        if finished { seek(0) }
        playing.toggle()
    }

    mutating func advance(count: Int, plays: Int) {
        if frame + 1 < count {
            frame += 1
        } else {
            completedPlays += 1
            if plays > 0 && completedPlays >= plays {
                playing = false
                finished = true
            } else {
                frame = 0
            }
        }
    }
}

struct PlaybackClock: ViewModifier {
    let icon: Icon
    @Binding var playback: Playback

    func body(content: Content) -> some View {
        let running = icon.animated && icon.ready && playback.playing
        content.task(id: running) {
            guard running else { return }
            let clock = ContinuousClock()
            var next = clock.now
            while playback.playing && !Task.isCancelled {
                next += .milliseconds(icon.durations[playback.frame])
                do { try await clock.sleep(until: next) } catch { return }
                guard !Task.isCancelled && playback.playing else { return }
                playback.advance(count: icon.frameCount, plays: icon.plays)
            }
        }
    }
}

extension Icon {
    func displayFrame(_ index: Int) -> Response? {
        ready && frames.indices.contains(index) ? frames[index] : preview
    }
}

struct PlayingKey: View {
    let icon: Icon
    let size: CGFloat
    let radius: CGFloat
    @ViewState private var playback = Playback()

    var body: some View {
        let response = icon.displayFrame(playback.frame)
        Picture(data: (size <= 72 ? response?.small : response?.deck) ?? icon.original,
                size: size, radius: radius, loading: icon.working)
            .modifier(PlaybackClock(icon: icon, playback: $playback))
    }
}

struct Transport: View {
    @EnvironmentObject var studio: Studio
    let icon: Icon
    @Binding var playback: Playback

    var body: some View {
        VStack(spacing: 7) {
            HStack(spacing: 12) {
                Button { playback.toggle() } label: {
                    Image(systemName: playback.finished ? "arrow.counterclockwise" :
                            playback.playing ? "pause.fill" : "play.fill")
                        .frame(width: 28, height: 28).background(mint.opacity(0.13), in: Circle())
                        .foregroundStyle(mint)
                }.buttonStyle(.plain)
                    .accessibilityLabel(playback.finished ? "Replay" : playback.playing ? "Pause" : "Play")
                Slider(value: Binding(get: { Double(playback.frame) },
                                      set: { playback.seek(Int($0.rounded())) }),
                       in: 0...Double(icon.frameCount - 1), step: 1)
                    .accessibilityLabel("Animation frame")
                Text("\(playback.frame + 1) / \(icon.frameCount)").monospacedDigit().foregroundStyle(secondary)
            }.disabled(!icon.ready)
            HStack {
                if icon.working {
                    Text(icon.progress)
                } else {
                    Button {
                        playback.playing = false
                        studio.export([icon], frameIndex: playback.frame)
                    } label: {
                        Label("Export frame as PNG…", systemImage: "square.and.arrow.up")
                            .font(.system(size: 12, weight: .medium))
                            .foregroundStyle(mint)
                            .padding(.vertical, 3).contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .disabled(!icon.ready || studio.exporting)
                    .help("Save just this frame with your edits at 128 px and 512 px")
                }
                Spacer()
                let duration = Double(icon.durations.reduce(0, +)) / 1000
                Text("\(duration, specifier: "%.2f") s  ·  \(icon.plays == 0 ? "Loop" : icon.plays == 1 ? "Play once" : "Play \(icon.plays) times")")
            }.font(.caption).foregroundStyle(secondary)
        }.frame(maxWidth: 402)
    }
}
