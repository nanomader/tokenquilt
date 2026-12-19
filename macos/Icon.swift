import AppKit

let directory = URL(fileURLWithPath: CommandLine.arguments[1])
for size in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let n = size * scale
        let image = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: n, pixelsHigh: n, bitsPerSample: 8,
            samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
            bytesPerRow: 0, bitsPerPixel: 0)!
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: image)
        let factor = CGFloat(n) / 1024
        NSGraphicsContext.current!.cgContext.scaleBy(x: factor, y: factor)
        let base = NSBezierPath(roundedRect: NSRect(x: 96, y: 96, width: 832, height: 832), xRadius: 184, yRadius: 184)
        NSGradient(starting: NSColor(srgbRed: 0.14, green: 0.22, blue: 0.35, alpha: 1),
                   ending: NSColor(srgbRed: 0.04, green: 0.07, blue: 0.14, alpha: 1))!.draw(in: base, angle: -90)
        let colors = [0x5cdafa, 0x2689f5, 0xff7843, 0xffbf61]
        for (i, c) in colors.enumerated() {
            let square = NSRect(x: 222 + i % 2 * 306, y: 528 - i / 2 * 306, width: 274, height: 274)
            let patch = NSBezierPath(roundedRect: square, xRadius: 46, yRadius: 46)
            NSColor(srgbRed: CGFloat(c >> 16)/255, green: CGFloat(c >> 8 & 255)/255,
                    blue: CGFloat(c & 255)/255, alpha: 1).setFill()
            patch.fill()
            if n >= 128 {
                let stitches = NSBezierPath(roundedRect: square.insetBy(dx: 20, dy: 20), xRadius: 32, yRadius: 32)
                stitches.setLineDash([12, 12], count: 2, phase: 0)
                stitches.lineWidth = 5
                NSColor.white.withAlphaComponent(0.55).setStroke()
                stitches.stroke()
            }
        }
        NSGraphicsContext.current = nil
        let name = "icon_\(size)x\(size)" + (scale == 2 ? "@2x" : "") + ".png"
        try image.representation(using: .png, properties: [:])!.write(to: directory.appendingPathComponent(name))
    }
}
