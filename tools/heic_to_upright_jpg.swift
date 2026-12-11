// usage: heic_to_upright_jpg in.(heic|jpg) out.jpg  — bakes EXIF orientation into pixels, writes JPEG with NO orientation tag
import Foundation
import ImageIO
import UniformTypeIdentifiers
let a = CommandLine.arguments
guard a.count == 3, let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: a[1]) as CFURL, nil) else { print("bad input"); exit(1) }
let opts: [CFString: Any] = [kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceCreateThumbnailWithTransform: true, kCGImageSourceThumbnailMaxPixelSize: 8000]
guard let img = CGImageSourceCreateThumbnailAtIndex(src, 0, opts as CFDictionary) else { print("decode failed"); exit(1) }
guard let dst = CGImageDestinationCreateWithURL(URL(fileURLWithPath: a[2]) as CFURL, UTType.jpeg.identifier as CFString, 1, nil) else { exit(1) }
CGImageDestinationAddImage(dst, img, [kCGImageDestinationLossyCompressionQuality: 0.92] as CFDictionary)
if !CGImageDestinationFinalize(dst) { print("write failed"); exit(1) }
print("\(img.width)x\(img.height)")
