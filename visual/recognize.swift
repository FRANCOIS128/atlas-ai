// Offline Apple Vision adapter. Each invocation consumes one upright PNG.
import Foundation
import ImageIO
import Vision

struct Line: Encodable {
    let text: String
    let confidence: Float
    let x, y, width, height: Double

    var midpoint: Double { y + height / 2 }

    init?(_ observation: VNRecognizedTextObservation) {
        guard let best = observation.topCandidates(1).first else { return nil }
        let bounds = observation.boundingBox
        text = best.string
        confidence = best.confidence
        x = bounds.minX
        y = 1 - bounds.maxY
        width = bounds.width
        height = bounds.height
    }
}

// Group before sorting horizontally so small baseline differences between cells
// cannot reverse the order of columns. A row uses its first line as its anchor.
func readingOrder(_ lines: [Line]) -> [Line] {
    var output: [Line] = []
    var row: [Line] = []
    for line in lines.sorted(by: { $0.midpoint < $1.midpoint }) {
        if let first = row.first, line.midpoint - first.midpoint > min(first.height, line.height) / 2 {
            output.append(contentsOf: row.sorted { $0.x < $1.x })
            row.removeAll(keepingCapacity: true)
        }
        row.append(line)
    }
    return output + row.sorted { $0.x < $1.x }
}

let input = FileHandle.standardInput.readData(ofLength: 16_777_217)
guard input.count <= 16_777_216, input.starts(with: [137,80,78,71,13,10,26,10]),
      let source = CGImageSourceCreateWithData(input as CFData, nil),
      let info = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
      let width = info[kCGImagePropertyPixelWidth] as? Int,
      let height = info[kCGImagePropertyPixelHeight] as? Int,
      (1...3500).contains(width), (1...3500).contains(height), width * height <= 4_000_000
else { exit(2) }

let request = VNRecognizeTextRequest()
request.revision = 3
request.recognitionLevel = CommandLine.arguments.dropFirst().first == "fast" ? .fast : .accurate
request.recognitionLanguages = ["en-US"]
request.usesLanguageCorrection = false
do {
    try VNImageRequestHandler(data: input).perform([request])
    let lines = (request.results ?? []).compactMap(Line.init)
    FileHandle.standardOutput.write(try JSONEncoder().encode(readingOrder(lines)))
} catch {
    exit(3)
}
