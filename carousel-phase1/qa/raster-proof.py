"""Independently inspect and rasterize the exported PDF, then make the preview sheet."""
import json
from pathlib import Path
import sys

from PIL import Image
import pypdfium2 as pdfium
from pypdf import PdfReader


def proof(folder):
    source = folder / "payment-journal.pdf"
    reader = PdfReader(source)
    report = {"pageSizePt": [810, 1012.5], "rasterizer": "PDFium", "pages": []}
    if len(reader.pages) != 8:
        raise ValueError(f"Expected 8 PDF pages; got {len(reader.pages)}")
    sheet = Image.new("RGB", (4*324 + 5*16, 2*405 + 3*16), "#E4D8B8")
    with pdfium.PdfDocument(source) as pdf:
        for index, (page, inspected) in enumerate(zip(pdf, reader.pages), start=1):
            text = inspected.extract_text() or ""
            size = [float(inspected.mediabox.width), float(inspected.mediabox.height)]
            if size != report["pageSizePt"] or len(text.strip()) < 30:
                raise ValueError(f"Page {index} failed text or PDF geometry inspection")
            bitmap = page.render(scale=4/3)
            try:
                image = bitmap.to_pil().convert("RGB")
            finally:
                bitmap.close()
                page.close()
            if image.size != (1080, 1350):
                raise ValueError(f"Page {index} raster dimensions: {image.size}")
            if image.getextrema()[0][0] == image.getextrema()[0][1]:
                raise ValueError(f"Empty render: page {index}")
            image.save(folder / f"slide-{index:02d}.png")
            col, row = (index-1) % 4, (index-1) // 4
            thumb = image.resize((324, 405), Image.Resampling.LANCZOS)
            sheet.paste(thumb, (16+col*340, 16+row*421))
            report["pages"].append({"page": index, "searchableCharacters": len(text), "pngPixels": list(image.size)})
    sheet.save(folder / "contact-sheet.png")
    return report


if __name__ == "__main__":
    print(json.dumps(proof(Path(sys.argv[1]))))
