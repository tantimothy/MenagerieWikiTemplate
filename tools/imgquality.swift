// imgquality: prints "<path>\t<width>\t<height>\t<sharpness>" for each image path argument.
// sharpness = variance of the Laplacian of the image resampled to 400 px wide (grayscale), so images of different sizes are comparable.
// Build: swiftc -O tools/imgquality.swift -o tools/imgqualitybin
import Foundation
import CoreGraphics
import ImageIO

func score(_ path: String) -> (Int, Int, Double)? {
    guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
          let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else { return nil }
    let w0 = img.width, h0 = img.height
    let w = 400, h = max(8, Int((Double(h0) * 400.0 / Double(w0)).rounded()))
    var buf = [UInt8](repeating: 0, count: w * h)
    guard let ctx = CGContext(data: &buf, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w,
                              space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue) else { return nil }
    ctx.interpolationQuality = .high
    ctx.draw(img, in: CGRect(x: 0, y: 0, width: w, height: h))
    var sum = 0.0, sum2 = 0.0, n = 0.0
    for y in 1..<(h - 1) {
        for x in 1..<(w - 1) {
            let i = y * w + x
            let l = -4.0 * Double(buf[i]) + Double(buf[i - 1]) + Double(buf[i + 1]) + Double(buf[i - w]) + Double(buf[i + w])
            sum += l; sum2 += l * l; n += 1
        }
    }
    let mean = sum / n
    return (w0, h0, sum2 / n - mean * mean)
}

for p in CommandLine.arguments.dropFirst() {
    if let (w, h, s) = score(p) { print("\(p)\t\(w)\t\(h)\t\(String(format: "%.1f", s))") }
    else { print("\(p)\t0\t0\t-1") }
}
