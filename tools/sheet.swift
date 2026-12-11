import AppKit
// usage: sheet out.jpg label1 photo1 clean1 label2 photo2 clean2 ... (up to 6 pairs; 2 cols x 3 rows)
let a = CommandLine.arguments
let out = a[1]
var items: [(String,String,String)] = []
var i = 2
while i+2 < a.count { items.append((a[i],a[i+1],a[i+2])); i += 3 }
let cellW = 900, cellH = 460, lab = 28
let W = cellW*2, H = cellH*3
let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: W, pixelsHigh: H, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
NSColor.white.setFill(); NSRect(x:0,y:0,width:W,height:H).fill()
for (n,it) in items.enumerated() {
  let col = n%2, row = n/2
  let x0 = col*cellW, y0 = H - (row+1)*cellH
  let attrs: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: 20), .foregroundColor: NSColor.black]
  (it.0 as NSString).draw(at: NSPoint(x: x0+6, y: y0+cellH-lab+2), withAttributes: attrs)
  for (k,path) in [it.1,it.2].enumerated() {
    if let img = NSImage(contentsOfFile: path) {
      let availH = CGFloat(cellH-lab-4), availW = CGFloat(cellW/2-8)
      let s = min(availH/img.size.height, availW/img.size.width)
      let w = img.size.width*s, h = img.size.height*s
      img.draw(in: NSRect(x: CGFloat(x0+k*(cellW/2)+4), y: CGFloat(y0)+availH-h+2, width: w, height: h))
    }
  }
}
NSGraphicsContext.restoreGraphicsState()
let data = rep.representation(using: .jpeg, properties: [.compressionFactor: 0.8])!
try! data.write(to: URL(fileURLWithPath: out))
