// Measures the biggest face in every frame of a folder with macOS's built-in Vision framework. Used by tools/beats.py, which compiles it.
// Usage: face-scan <folder of <frame number>.jpg>   ->  one line per frame, tab separated:
//   frame  cx  cy  w  h  yaw  pitch  roll  mouth_open  mouth_wide  eye_left  eye_right  eye_dark
// cx..h: the face box as fractions of the frame, origin top left. yaw, pitch, roll: degrees.
// mouth_open: gap between the inner lips / face height. mouth_wide: lip width / face width.
// eye_left, eye_right: each eye's height / its width (drops in a blink).
// eye_dark: brightness of the eye area / brightness of the cheeks below it (well under 1 behind dark glasses).
// A frame with no face prints only its number.
import Foundation
import Vision
import CoreGraphics
import ImageIO
let dir = CommandLine.arguments[1]
let files = try FileManager.default.contentsOfDirectory(atPath: dir).filter { $0.hasSuffix(".jpg") }.sorted()
var out = [String](repeating: "", count: files.count)
let lock = NSLock()
func span(_ p: [CGPoint]) -> (w: CGFloat, h: CGFloat, c: CGPoint) {
  guard let x0 = p.map({ $0.x }).min(), let x1 = p.map({ $0.x }).max(), let y0 = p.map({ $0.y }).min(), let y1 = p.map({ $0.y }).max() else { return (0, 0, .zero) }
  return (x1 - x0, y1 - y0, CGPoint(x: (x0 + x1) / 2, y: (y0 + y1) / 2))
}
func deg(_ n: NSNumber?) -> String { n == nil ? "" : String(format: "%.1f", n!.doubleValue * 180 / .pi) }
// mean brightness of a box (image pixels, origin bottom left as Vision gives them)
func luma(_ px: [UInt8], _ W: Int, _ H: Int, _ c: CGPoint, _ w: CGFloat, _ h: CGFloat) -> Double {
  let x0 = max(0, Int(c.x - w / 2)), x1 = min(W - 1, Int(c.x + w / 2)), y0 = max(0, Int(CGFloat(H) - c.y - h / 2)), y1 = min(H - 1, Int(CGFloat(H) - c.y + h / 2))
  if x1 <= x0 || y1 <= y0 { return 0 }
  var s = 0.0, n = 0.0
  for y in y0...y1 { for x in x0...x1 { s += Double(px[y * W + x]); n += 1 } }
  return s / n
}
DispatchQueue.concurrentPerform(iterations: files.count) { i in
  autoreleasepool {
    let name = String(files[i].dropLast(4))
    var line = name
    defer { lock.lock(); out[i] = line; lock.unlock() }
    let url = URL(fileURLWithPath: dir + "/" + files[i])
    guard let src = CGImageSourceCreateWithURL(url as CFURL, nil), let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else { return }
    let W = img.width, H = img.height, size = CGSize(width: W, height: H)
    // Two steps: the newest face detector gives the head's angles as smooth numbers (the landmark request's own detector gives them in coarse steps),
    // then the landmarks are found inside that face.
    let handler = VNImageRequestHandler(cgImage: img), find = VNDetectFaceRectanglesRequest(), req = VNDetectFaceLandmarksRequest()
    guard (try? handler.perform([find])) != nil,
          let face = (find.results ?? []).max(by: { $0.boundingBox.width * $0.boundingBox.height < $1.boundingBox.width * $1.boundingBox.height }) else { return }
    req.inputFaceObservations = [face]
    guard (try? handler.perform([req])) != nil, let f = req.results?.first, let lm = f.landmarks else { return }
    let b = f.boundingBox, fw = b.width * CGFloat(W), fh = b.height * CGFloat(H)
    let inner = span(lm.innerLips?.pointsInImage(imageSize: size) ?? []), outer = span(lm.outerLips?.pointsInImage(imageSize: size) ?? [])
    let le = span(lm.leftEye?.pointsInImage(imageSize: size) ?? []), re = span(lm.rightEye?.pointsInImage(imageSize: size) ?? [])
    var gray = [UInt8](repeating: 0, count: W * H)
    if let ctx = CGContext(data: &gray, width: W, height: H, bitsPerComponent: 8, bytesPerRow: W, space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue) {
      ctx.draw(img, in: CGRect(x: 0, y: 0, width: W, height: H))
    }
    func dark(_ e: (w: CGFloat, h: CGFloat, c: CGPoint)) -> Double {
      if e.w <= 0 { return 0 }
      let eye = luma(gray, W, H, e.c, e.w * 1.2, e.w * 0.6), cheek = luma(gray, W, H, CGPoint(x: e.c.x, y: e.c.y - fh * 0.22), e.w * 1.2, e.w * 0.6)
      return cheek > 0 ? eye / cheek : 0
    }
    let r = { (v: CGFloat) in String(format: "%.4f", Double(v)) }
    line = [name, r(b.midX), r(1 - b.midY), r(b.width), r(b.height), deg(face.yaw), deg(face.pitch), deg(face.roll),
            r(fh > 0 ? inner.h / fh : 0), r(fw > 0 ? outer.w / fw : 0), r(le.w > 0 ? le.h / le.w : 0), r(re.w > 0 ? re.h / re.w : 0),
            String(format: "%.2f", (dark(le) + dark(re)) / 2)].joined(separator: "\t")
  }
}
print(out.joined(separator: "\n"))
