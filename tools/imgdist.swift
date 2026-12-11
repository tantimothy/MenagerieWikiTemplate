import Foundation
import Vision
// stdin: lines "a<TAB>b"  ->  stdout: "a<TAB>b<TAB>distance"
func fp(_ path: String) -> VNFeaturePrintObservation? {
    let req = VNGenerateImageFeaturePrintRequest()
    let h = VNImageRequestHandler(url: URL(fileURLWithPath: path))
    do { try h.perform([req]) } catch { return nil }
    return req.results?.first
}
var cache: [String: VNFeaturePrintObservation] = [:]
while let line = readLine() {
    let p = line.split(separator: "\t").map(String.init)
    guard p.count == 2 else { continue }
    let a = cache[p[0]] ?? fp(p[0]); let b = cache[p[1]] ?? fp(p[1])
    if let a = a { cache[p[0]] = a }; if let b = b { cache[p[1]] = b }
    var d: Float = -1
    if let a = a, let b = b { try? a.computeDistance(&d, to: b) }
    print("\(p[0])\t\(p[1])\t\(d)")
}
