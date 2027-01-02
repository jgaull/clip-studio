import Foundation
import Vision
import CoreImage
// usage: lips <dir of jpgs> -> "index openness facesize" per frame
let dir = CommandLine.arguments[1]
let files = try! FileManager.default.contentsOfDirectory(atPath: dir).filter{$0.hasSuffix(".jpg")}.sorted()
var out = [String](repeating: "", count: files.count)
let lock = NSLock()
DispatchQueue.concurrentPerform(iterations: 6) { w in
  for i in stride(from: w, to: files.count, by: 6) { autoreleasepool {
    let req = VNDetectFaceLandmarksRequest()
    let h = VNImageRequestHandler(url: URL(fileURLWithPath: dir + "/" + files[i]))
    try? h.perform([req])
    var s = "\(i) nan 0"
    if let f = req.results?.max(by: {$0.boundingBox.width < $1.boundingBox.width}), let il = f.landmarks?.innerLips, let ol = f.landmarks?.outerLips {
      let sz = CGSize(width: 1000, height: 1000)
      func ext(_ r: VNFaceLandmarkRegion2D) -> (CGFloat) { let p = r.normalizedPoints; let ys = p.map{$0.y}; return (ys.max()! - ys.min()!) }
      _ = sz
      s = "\(i) \(ext(il)) \(f.boundingBox.width) \(ext(ol))"
    }
    lock.lock(); out[i] = s; lock.unlock()
  } }
}
print(out.joined(separator: "\n"))
