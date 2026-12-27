"""Opt-in, no-storage OCR. Only trusted, local commands receive pixels via stdin."""
from __future__ import annotations

import asyncio
import json
import shutil
import struct
import sys
from pathlib import Path

# The system Vision framework handles both Chinese and Latin text. Only pass
# image bytes via stdin, never interpolate a file name or user text into code.
_VISION = """
import Foundation
import Vision
import ImageIO
let data = FileHandle.standardInput.readDataToEndOfFile()
guard let source = CGImageSourceCreateWithData(data as CFData, nil),
      let props = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
      let w = props[kCGImagePropertyPixelWidth] as? Int,
      let h = props[kCGImagePropertyPixelHeight] as? Int,
      w > 0, h > 0, w <= 8192, h <= 8192, w * h <= 16000000 else { exit(2) }
let request = VNRecognizeTextRequest()
request.recognitionLanguages = ["zh-Hans", "en-US"]
request.recognitionLevel = .accurate
request.usesLanguageCorrection = false
do {
    try VNImageRequestHandler(data: data).perform([request])
    let lines = (request.results ?? []).prefix(100).compactMap { $0.topCandidates(1).first }
    let rows = lines.map { ["text": String($0.string.prefix(1000)), "confidence": $0.confidence] as [String:Any] }
    FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: rows))
} catch { exit(3) }
"""
_slots = asyncio.Semaphore(2)


def _engine():
    if sys.platform == "darwin" and Path("/usr/bin/swift").is_file() and (
        Path("/Library/Developer/CommandLineTools/usr/bin/swift").is_file() or
        Path("/Applications/Xcode.app/Contents/Developer/usr/bin/swift").is_file()
    ):
        return "Vision", ["/usr/bin/swift", "-e", _VISION]
    if binary := shutil.which("tesseract"):
        return "Tesseract", [binary, "stdin", "stdout", "-l", "chi_sim+eng", "--psm", "6"]
    raise RuntimeError("未安装本机识别工具。可对照原图录入文字。")


async def recognize(data: bytes) -> dict:
    # All UI input formats are decoded and cropped in the browser. Enforce the
    # pixel budget again here before either backend can allocate a raster.
    if len(data) < 33 or data[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
        raise ValueError("Expected a PNG selection")
    width, height = struct.unpack_from(">II", data, 16)
    if not 0 < width <= 8192 or not 0 < height <= 8192 or width*height > 16_000_000:
        raise ValueError("Image dimensions exceed the recognition limit")
    engine, command = _engine()
    async with _slots:
        proc = await asyncio.create_subprocess_exec(
            *command, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL)
        try:
            raw, _ = await asyncio.wait_for(proc.communicate(data), timeout=25)
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
    if proc.returncode or len(raw) > 512000:
        raise RuntimeError("本机识别失败，请检查图片、裁剪后重试或手动录入。")
    lines = json.loads(raw) if engine == "Vision" else [
        {"text": line, "confidence": None} for line in raw.decode().splitlines()[:100] if line.strip()]
    return {"engine": engine, "lines": lines}
