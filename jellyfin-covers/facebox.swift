// facebox：用 macOS 自带的 Vision 框架找出图片里的人脸，全程在本机，不联网。
//
// 输出：一行一个人脸，"x y w h"（像素，原点在左上角），按面积从大到小排。
// 一个都没找到就什么都不输出（退出码仍是 0）；图片打不开退出码 1。
//
// 编译：swiftc -O facebox.swift -o facebox
// 用法：./facebox frame.png
import Foundation
import ImageIO
import Vision

guard CommandLine.arguments.count == 2 else {
    FileHandle.standardError.write("用法: facebox <图片>\n".data(using: .utf8)!)
    exit(2)
}

let url = URL(fileURLWithPath: CommandLine.arguments[1])
guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
      let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
    FileHandle.standardError.write("打不开图片: \(url.path)\n".data(using: .utf8)!)
    exit(1)
}

let width = Double(image.width)
let height = Double(image.height)

struct Box { let x, y, w, h: Double }
var faces: [Box] = []

let request = VNDetectFaceRectanglesRequest()
do {
    try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
} catch {
    FileHandle.standardError.write("Vision 出错: \(error)\n".data(using: .utf8)!)
    exit(1)
}

for observation in request.results ?? [] {
    // Vision 给的是 0~1 的归一化坐标，原点在左下角；换成像素、左上角原点
    let b = observation.boundingBox
    faces.append(Box(x: b.minX * width,
                     y: (1 - b.maxY) * height,
                     w: b.width * width,
                     h: b.height * height))
}

for f in faces.sorted(by: { $0.w * $0.h > $1.w * $1.h }) {
    print(Int(f.x.rounded()), Int(f.y.rounded()), Int(f.w.rounded()), Int(f.h.rounded()))
}
