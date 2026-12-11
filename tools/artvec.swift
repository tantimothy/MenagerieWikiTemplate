// artvec.swift: small pixel vectors of card images, for tools/artsim.py (no Vision; CoreGraphics only).
//   artvec <image> ...  ->  JSON {"<image>": {"art": [24*24*3 ints], "all": [16*16*3 ints]}}
// "art" is the illustration box of the card (the top-middle part, no name, text or set mark), "all" the whole card.
import Foundation
import CoreGraphics
import ImageIO

func vec(_ img: CGImage, _ rect: CGRect, _ n: Int) -> [Int] {
    guard let crop = img.cropping(to: rect),
          let ctx = CGContext(data: nil, width: n, height: n, bitsPerComponent: 8, bytesPerRow: n * 4, space: CGColorSpaceCreateDeviceRGB(),
                              bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return [] }
    ctx.interpolationQuality = .high
    ctx.draw(crop, in: CGRect(x: 0, y: 0, width: n, height: n))
    guard let d = ctx.data else { return [] }
    let p = d.bindMemory(to: UInt8.self, capacity: n * n * 4)
    var out: [Int] = []
    for i in 0..<(n * n) { out += [Int(p[i * 4]), Int(p[i * 4 + 1]), Int(p[i * 4 + 2])] }
    return out
}

var result: [String: [String: [Int]]] = [:]
for path in CommandLine.arguments.dropFirst() {
    guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
          let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else { continue }
    let w = CGFloat(img.width), h = CGFloat(img.height)
    let art = CGRect(x: w * 0.09, y: h * 0.11, width: w * 0.82, height: h * 0.42)
    result[path] = ["art": vec(img, art, 24), "all": vec(img, CGRect(x: 0, y: 0, width: w, height: h), 16)]
}
let data = try JSONSerialization.data(withJSONObject: result)
FileHandle.standardOutput.write(data)
