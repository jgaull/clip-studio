// Reads the text in every picture in a folder. Prints: file <tab> x,y,w,h (shares of the picture, from its top left) <tab> text
import Foundation
import Vision
let dir = CommandLine.arguments[1]
let files = try! FileManager.default.contentsOfDirectory(atPath: dir).filter { $0.hasSuffix(".jpg") }.sorted()
var out = [[String]](repeating: [], count: files.count); let lock = NSLock(); var failed = false
let q = OperationQueue(); q.maxConcurrentOperationCount = 4
for (i, f) in files.enumerated() { q.addOperation { autoreleasepool {
    let r = VNRecognizeTextRequest(); r.recognitionLevel = .accurate; r.usesLanguageCorrection = true
    do { try VNImageRequestHandler(url: URL(fileURLWithPath: dir + "/" + f)).perform([r]) } catch { lock.lock(); failed = true; lock.unlock(); return }
    let s = (r.results ?? []).compactMap { o -> String? in
        guard let t = o.topCandidates(1).first?.string else { return nil }; let b = o.boundingBox
        return String(format: "%@\t%.4f,%.4f,%.4f,%.4f\t%@", f, b.minX, 1 - b.maxY, b.width, b.height, t)
    }
    lock.lock(); out[i] = s; lock.unlock()
} } }
q.waitUntilAllOperationsAreFinished()
for s in out { for l in s { print(l) } }
exit(failed ? 1 : 0)
