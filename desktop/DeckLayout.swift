import Foundation

/// A temporary arrangement of batch identities. Empty spaces stay where the
/// user put them, independent of the order used by the editor and exports.
struct DeckLayout {
    static let capacity = 15
    private(set) var slots: [UUID?] = []

    var pageCount: Int { max(1, slots.count / Self.capacity) }

    func item(at index: Int) -> UUID? {
        slots.indices.contains(index) ? slots[index] : nil
    }

    mutating func add(_ id: UUID) {
        if let empty = slots.firstIndex(of: nil) {
            slots[empty] = id
        } else {
            slots.append(id)
            slots.append(contentsOf: repeatElement(nil, count: Self.capacity - 1))
        }
    }

    mutating func remove(_ id: UUID) {
        guard let index = slots.firstIndex(of: id) else { return }
        slots[index] = nil
        trim()
    }

    @discardableResult
    mutating func move(_ id: UUID, to target: Int) -> Bool {
        guard let origin = slots.firstIndex(of: id), slots.indices.contains(target) else { return false }
        slots.swapAt(origin, target)
        trim()
        return true
    }

    private mutating func trim() {
        while !slots.isEmpty && slots.suffix(Self.capacity).allSatisfy({ $0 == nil }) {
            slots.removeLast(Self.capacity)
        }
    }
}
