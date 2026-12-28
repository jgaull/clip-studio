// Labels a folder of frames with macOS's built-in Vision framework. Used by tools/visual.py, which compiles it.
// Usage: visual-scan <folder of <milliseconds>.jpg>   ->  one line per frame:
//   seconds <tab> faces "cx,cy,w,h;..." <tab> people "cx,cy,w,h;..." <tab> "label:score label:score ..."
// Boxes are fractions of the frame, origin top left.
import Foundation
import Vision
let dir = CommandLine.arguments[1]
let files = try FileManager.default.contentsOfDirectory(atPath: dir).filter { $0.hasSuffix(".jpg") }.sorted()
var out = [String?](repeating: nil, count: files.count)
let lock = NSLock()
func boxes(_ r: [VNDetectedObjectObservation]?) -> String {
  (r ?? []).map { String(format: "%.3f,%.3f,%.3f,%.3f", $0.boundingBox.midX, 1 - $0.boundingBox.midY, $0.boundingBox.width, $0.boundingBox.height) }.joined(separator: ";")
}
DispatchQueue.concurrentPerform(iterations: files.count) { i in
  autoreleasepool {
    let h = VNImageRequestHandler(url: URL(fileURLWithPath: dir + "/" + files[i]))
    let c = VNClassifyImageRequest(), f = VNDetectFaceRectanglesRequest(), p = VNDetectHumanRectanglesRequest()
    p.upperBodyOnly = false
    guard (try? h.perform([c, f, p])) != nil, let ms = Double(files[i].dropLast(4)) else { return }
    let l = (c.results ?? []).filter { $0.confidence >= 0.1 }.map { "\($0.identifier):" + String(format: "%.2f", $0.confidence) }.joined(separator: " ")
    let s = String(format: "%.2f", ms / 1000) + "\t" + boxes(f.results) + "\t" + boxes(p.results) + "\t" + l
    lock.lock(); out[i] = s; lock.unlock()
  }
}
let ok = out.compactMap { $0 }
print(ok.joined(separator: "\n"))
FileHandle.standardError.write("\(ok.count) of \(files.count) frames labelled\n".data(using: .utf8)!)
