import Foundation
import Vision
// stdin: image paths, one per line -> stdout: path<TAB>joined recognised lines (separated by " | ")
while let path = readLine() {
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.usesLanguageCorrection = false
    req.recognitionLanguages = ["en-US", "ja-JP"]
    let h = VNImageRequestHandler(url: URL(fileURLWithPath: path))
    var out = ""
    if (try? h.perform([req])) != nil {
        out = (req.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined(separator: " | ")
    }
    print("\(path)\t\(out.replacingOccurrences(of: "\t", with: " "))")
}
