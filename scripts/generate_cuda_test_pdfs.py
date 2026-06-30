from __future__ import annotations

from pathlib import Path
from textwrap import wrap

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas


OUT_DIR = Path("storage/test_pdfs")


CUDA_PARAGRAPHS = [
    "CUDA optimization basics include memory coalescing, shared memory usage, occupancy tuning, and reducing warp divergence.",
    "Profiling should begin with Nsight Systems for timeline analysis and Nsight Compute for kernel-level bottlenecks.",
    "For matrix multiplication, tiled kernels improve L2 reuse and reduce global memory pressure compared to naive implementations.",
    "When migrating from CUDA 11.x to 12.x, verify toolkit-driver compatibility and re-check PTX and architecture flags.",
]


def _draw_wrapped_text(
    c: canvas.Canvas,
    text: str,
    x: float,
    y: float,
    max_chars: int = 90,
    line_height: float = 14,
    font_name: str = "Helvetica",
    font_size: int = 11,
) -> float:
    c.setFont(font_name, font_size)
    for line in wrap(text, width=max_chars):
        c.drawString(x, y, line)
        y -= line_height
    return y


def make_tier1_text_layer(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setTitle("tier1_text_layer_cuda")
    c.setFont("Helvetica-Bold", 16)
    c.drawString(20 * mm, h - 20 * mm, "CUDA Course Notes - Tier 1 Text Layer")
    y = h - 30 * mm
    for p in CUDA_PARAGRAPHS * 4:
        y = _draw_wrapped_text(c, p, 20 * mm, y)
        y -= 6
        if y < 25 * mm:
            c.showPage()
            c.setFont("Helvetica-Bold", 14)
            c.drawString(20 * mm, h - 20 * mm, "CUDA Course Notes (cont.)")
            y = h - 30 * mm
    c.save()


def make_tier2_mixed_layout(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setTitle("tier2_mixed_layout_cuda")
    c.setFont("Helvetica-Bold", 15)
    c.drawString(15 * mm, h - 18 * mm, "CUDA Mixed Layout - Tier 2")

    # Two-column text
    left_x = 15 * mm
    right_x = 110 * mm
    y_left = h - 28 * mm
    y_right = h - 28 * mm
    for i, p in enumerate(CUDA_PARAGRAPHS * 3):
        if i % 2 == 0:
            y_left = _draw_wrapped_text(c, p, left_x, y_left, max_chars=42, line_height=12)
            y_left -= 4
        else:
            y_right = _draw_wrapped_text(c, p, right_x, y_right, max_chars=42, line_height=12)
            y_right -= 4

    # Simple table
    top = 95 * mm
    c.setStrokeColor(colors.black)
    c.rect(15 * mm, top, 180 * mm, 45 * mm)
    for i in range(1, 4):
        c.line(15 * mm, top + i * 11.25 * mm, 195 * mm, top + i * 11.25 * mm)
    c.line(70 * mm, top, 70 * mm, top + 45 * mm)
    c.line(130 * mm, top, 130 * mm, top + 45 * mm)
    c.setFont("Helvetica", 10)
    c.drawString(18 * mm, top + 35 * mm, "Kernel")
    c.drawString(74 * mm, top + 35 * mm, "Metric")
    c.drawString(134 * mm, top + 35 * mm, "Value")
    rows = [
        ("sgemm_tile_16", "Occupancy", "68%"),
        ("sgemm_tile_32", "Occupancy", "72%"),
        ("attention_f16", "L2 hit rate", "81%"),
    ]
    row_y = top + 24 * mm
    for r in rows:
        c.drawString(18 * mm, row_y, r[0])
        c.drawString(74 * mm, row_y, r[1])
        c.drawString(134 * mm, row_y, r[2])
        row_y -= 11.25 * mm

    # Code block
    c.setFillColor(colors.lightgrey)
    c.rect(15 * mm, 20 * mm, 180 * mm, 60 * mm, fill=1, stroke=0)
    c.setFillColor(colors.black)
    code = [
        "__global__ void saxpy(int n, float a, const float* x, float* y) {",
        "    int i = blockIdx.x * blockDim.x + threadIdx.x;",
        "    if (i < n) y[i] = a * x[i] + y[i];",
        "}",
    ]
    c.setFont("Courier", 10)
    y = 70 * mm
    for line in code:
        c.drawString(18 * mm, y, line)
        y -= 5 * mm
    c.save()


def make_tier2_rotated(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setTitle("tier2_rotated_blocks_cuda")
    c.setFont("Helvetica-Bold", 15)
    c.drawString(20 * mm, h - 20 * mm, "CUDA Rotated Blocks - Tier 2")
    y = h - 30 * mm
    for p in CUDA_PARAGRAPHS * 2:
        y = _draw_wrapped_text(c, p, 20 * mm, y)
        y -= 4

    c.saveState()
    c.translate(170 * mm, 120 * mm)
    c.rotate(90)
    c.setFont("Helvetica", 9)
    c.drawString(
        0,
        0,
        "For matrix multiplication, tiled kernels improve L2 reuse and reduce global memory pressure compared to naive implementations.",
    )
    c.restoreState()

    c.saveState()
    c.translate(38 * mm, 75 * mm)
    c.rotate(-35)
    c.setFont("Helvetica", 9)
    c.drawString(
        0,
        0,
        "Profiling should begin with Nsight Systems for timeline analysis and Nsight Compute for kernel-level bottlenecks.",
    )
    c.restoreState()
    c.save()


def make_tier3_rotated_scanned(path: Path, tmp_dir: Path) -> None:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    png = tmp_dir / "tier3_rotated_scanned_page.png"
    img = Image.new("RGB", (1654, 2339), "white")
    d = ImageDraw.Draw(img)
    f = ImageFont.load_default()

    d.text((70, 70), "CUDA Rotated Blocks - Scanned-like", fill="black", font=f)
    d.text((70, 100), "Image-only page with rotated/diagonal paragraph content", fill="black", font=f)

    y = 170
    for p in CUDA_PARAGRAPHS * 2:
        for line in wrap(p, width=90):
            d.text((80, y), line, fill="black", font=f)
            y += 24
        y += 10

    # Render rotated paragraph content (same semantic content as normal paragraph)
    rot = Image.new("RGBA", (1200, 120), (255, 255, 255, 0))
    rd = ImageDraw.Draw(rot)
    rd.text(
        (0, 40),
        "For matrix multiplication, tiled kernels improve L2 reuse and reduce global memory pressure compared to naive implementations.",
        fill="black",
        font=f,
    )
    rot90 = rot.rotate(90, expand=True)
    img.paste(rot90, (1280, 700), rot90)

    diag = Image.new("RGBA", (1300, 120), (255, 255, 255, 0))
    dd = ImageDraw.Draw(diag)
    dd.text(
        (0, 40),
        "Profiling should begin with Nsight Systems for timeline analysis and Nsight Compute for kernel-level bottlenecks.",
        fill="black",
        font=f,
    )
    diag35 = diag.rotate(-32, expand=True)
    img.paste(diag35, (120, 1400), diag35)
    img.save(png)

    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setTitle("tier3_rotated_scanned_cuda")
    c.drawImage(str(png), 10 * mm, 10 * mm, width=w - 20 * mm, height=h - 20 * mm, preserveAspectRatio=True)
    c.save()


def _build_scanned_image(text_lines: list[str], out_path: Path, width: int = 1654, height: int = 2339) -> None:
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    y = 80
    for line in text_lines:
        draw.text((80, y), line, fill="black", font=font)
        y += 28
        if y > height - 120:
            break
    img.save(out_path)


def make_tier3_scanned_like(path: Path, tmp_dir: Path) -> None:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    png = tmp_dir / "tier3_scanned_like_page.png"
    lines = [
        "CUDA SCANNED-LIKE DOCUMENT",
        "",
        "This PDF page is image-based to simulate scanned material.",
        "Expected behavior: text-layer extraction will be weak or empty.",
        "OCR fallback should be enabled in advanced pipeline.",
        "",
    ] + [f"- {p}" for p in CUDA_PARAGRAPHS * 10]
    _build_scanned_image(lines, png)

    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setTitle("tier3_scanned_like_cuda")
    c.drawImage(str(png), 10 * mm, 10 * mm, width=w - 20 * mm, height=h - 20 * mm, preserveAspectRatio=True)
    c.save()


def make_tier3_image_heavy(path: Path, tmp_dir: Path) -> None:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setTitle("tier3_image_heavy_cuda")
    c.setFont("Helvetica-Bold", 14)
    c.drawString(15 * mm, h - 18 * mm, "CUDA Image-heavy PDF - Tier 3")
    c.setFont("Helvetica", 10)
    c.drawString(15 * mm, h - 24 * mm, "Contains rich, non-repeated charts with axes, units, and tick labels.")
    c.drawString(15 * mm, h - 29 * mm, "Goal: evaluate parser quality on chart-heavy technical PDF pages.")

    def draw_axes(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, x_label: str, y_label: str):
        f = ImageFont.load_default()
        draw.line((x0, y0, x1, y0), fill="black", width=2)
        draw.line((x0, y0, x0, y1), fill="black", width=2)
        draw.text((x1 - 70, y0 + 8), x_label, fill="black", font=f)
        draw.text((x0 + 6, y1 - 18), y_label, fill="black", font=f)

    def draw_ticks(
        draw: ImageDraw.ImageDraw,
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        x_ticks: list[str],
        y_ticks: list[str],
    ):
        f = ImageFont.load_default()
        # X ticks
        step_x = (x1 - x0) / (len(x_ticks) - 1)
        for i, label in enumerate(x_ticks):
            x = int(x0 + i * step_x)
            draw.line((x, y0 - 4, x, y0 + 4), fill="black", width=1)
            draw.text((x - 12, y0 + 10), label, fill="black", font=f)
        # Y ticks
        step_y = (y0 - y1) / (len(y_ticks) - 1)
        for i, label in enumerate(y_ticks):
            y = int(y0 - i * step_y)
            draw.line((x0 - 4, y, x0 + 4, y), fill="black", width=1)
            draw.text((x0 - 34, y - 6), label, fill="black", font=f)

    def chart_occupancy(fig: Path):
        img = Image.new("RGB", (780, 460), "white")
        d = ImageDraw.Draw(img)
        f = ImageFont.load_default()
        d.text((20, 15), "Figure 1: Kernel Occupancy vs Block Size", fill="black", font=f)
        x0, y0, x1, y1 = 80, 390, 730, 70
        draw_axes(d, x0, y0, x1, y1, "Block Size (threads)", "Occupancy (%)")
        draw_ticks(d, x0, y0, x1, y1, ["64", "128", "256", "512"], ["0", "20", "40", "60", "80"])
        bars = [42, 58, 71, 66]
        for i, v in enumerate(bars):
            bx = x0 + int(i * (x1 - x0) / 4) + 30
            bw = 80
            top = y0 - int((v / 80.0) * (y0 - y1))
            d.rectangle((bx, top, bx + bw, y0), outline="navy", fill="#8fb3ff")
            d.text((bx + 20, top - 16), str(v), fill="black", font=f)
        img.save(fig)

    def chart_memory_bw(fig: Path):
        img = Image.new("RGB", (780, 460), "white")
        d = ImageDraw.Draw(img)
        f = ImageFont.load_default()
        d.text((20, 15), "Figure 2: Global Memory Throughput over Time", fill="black", font=f)
        x0, y0, x1, y1 = 80, 390, 730, 70
        draw_axes(d, x0, y0, x1, y1, "Time (ms)", "Bandwidth (GB/s)")
        draw_ticks(d, x0, y0, x1, y1, ["0", "5", "10", "15", "20"], ["0", "100", "200", "300", "400"])
        pts = [120, 190, 260, 310, 280]
        coords = []
        for i, v in enumerate(pts):
            x = x0 + int(i * (x1 - x0) / 4)
            y = y0 - int((v / 400.0) * (y0 - y1))
            coords.append((x, y))
        d.line(coords, fill="crimson", width=3)
        for x, y in coords:
            d.ellipse((x - 4, y - 4, x + 4, y + 4), fill="crimson")
        img.save(fig)

    def chart_warp_divergence(fig: Path):
        img = Image.new("RGB", (780, 460), "white")
        d = ImageDraw.Draw(img)
        f = ImageFont.load_default()
        d.text((20, 15), "Figure 3: Warp Divergence Rate by Kernel", fill="black", font=f)
        x0, y0, x1, y1 = 80, 390, 730, 70
        draw_axes(d, x0, y0, x1, y1, "Kernel ID", "Divergence (%)")
        draw_ticks(d, x0, y0, x1, y1, ["K1", "K2", "K3", "K4", "K5"], ["0", "10", "20", "30", "40"])
        vals = [12, 28, 19, 34, 16]
        for i, v in enumerate(vals):
            x = x0 + int(i * (x1 - x0) / 4)
            y = y0 - int((v / 40.0) * (y0 - y1))
            d.line((x, y0, x, y), fill="#2e7d32", width=5)
            d.ellipse((x - 5, y - 5, x + 5, y + 5), fill="#2e7d32")
            d.text((x - 10, y - 18), str(v), fill="black", font=f)
        img.save(fig)

    def chart_speedup(fig: Path):
        img = Image.new("RGB", (780, 460), "white")
        d = ImageDraw.Draw(img)
        f = ImageFont.load_default()
        d.text((20, 15), "Figure 4: Optimization Speedup Breakdown", fill="black", font=f)
        x0, y0, x1, y1 = 80, 390, 730, 70
        draw_axes(d, x0, y0, x1, y1, "Technique", "Speedup (x)")
        draw_ticks(d, x0, y0, x1, y1, ["Base", "Coalesced", "Tiled", "Async"], ["1.0", "1.5", "2.0", "2.5"])
        vals = [1.0, 1.6, 2.2, 2.4]
        for i, v in enumerate(vals):
            bx = x0 + int(i * (x1 - x0) / 4) + 25
            bw = 90
            top = y0 - int(((v - 1.0) / 1.5) * (y0 - y1))
            d.rectangle((bx, top, bx + bw, y0), outline="#6a1b9a", fill="#d1a6ff")
            d.text((bx + 24, top - 16), f"{v:.1f}", fill="black", font=f)
        img.save(fig)

    chart_builders = [chart_occupancy, chart_memory_bw, chart_warp_divergence, chart_speedup]
    captions = [
        "Occupancy rises with block size until register pressure limits scaling.",
        "Bandwidth improves over time after kernel warm-up and memory access alignment.",
        "Branch-heavy kernels show higher divergence and reduced SIMD efficiency.",
        "Coalescing + tiling + async overlap together deliver strongest end-to-end speedup.",
    ]

    for i, builder in enumerate(chart_builders):
        fig = tmp_dir / f"fig_{i+1}.png"
        builder(fig)
        x = 15 * mm if i % 2 == 0 else 110 * mm
        y = h - 90 * mm if i < 2 else h - 180 * mm
        c.drawImage(str(fig), x, y, width=85 * mm, height=45 * mm, preserveAspectRatio=True)
        c.setFont("Helvetica", 8)
        c.drawString(x, y - 4 * mm, f"Caption {i+1}: {captions[i]}")

    c.setFont("Helvetica", 9)
    c.drawString(15 * mm, 18 * mm, "Text notes: this page intentionally mixes chart genres and quantitative labels for parser/OCR stress testing.")
    c.drawString(15 * mm, 13 * mm, "Use this file to validate chart caption extraction, axis text capture, and chunk relevance in retrieval.")

    c.save()


def make_tier3_mixed_layout_scanned(path: Path, tmp_dir: Path) -> None:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    png = tmp_dir / "tier3_mixed_layout_scanned_page.png"

    # Build a mixed-layout page as image (simulates scanned mixed layout)
    img = Image.new("RGB", (1654, 2339), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()

    draw.text((70, 70), "CUDA Mixed Layout (Scanned-like)", fill="black", font=font)
    draw.text((70, 105), "Two columns + table + code block rendered as image", fill="black", font=font)

    # Two text columns
    y1 = 170
    y2 = 170
    for i, p in enumerate(CUDA_PARAGRAPHS * 3):
        lines = wrap(p, width=45)
        if i % 2 == 0:
            for ln in lines:
                draw.text((80, y1), ln, fill="black", font=font)
                y1 += 22
            y1 += 12
        else:
            for ln in lines:
                draw.text((860, y2), ln, fill="black", font=font)
                y2 += 22
            y2 += 12

    # Table area
    draw.rectangle((80, 980, 1570, 1320), outline="black", width=2)
    draw.line((560, 980, 560, 1320), fill="black", width=2)
    draw.line((1040, 980, 1040, 1320), fill="black", width=2)
    for y in (1065, 1150, 1235):
        draw.line((80, y, 1570, y), fill="black", width=2)
    draw.text((100, 1015), "Kernel", fill="black", font=font)
    draw.text((590, 1015), "Metric", fill="black", font=font)
    draw.text((1070, 1015), "Value", fill="black", font=font)
    draw.text((100, 1095), "sgemm_tile_16", fill="black", font=font)
    draw.text((590, 1095), "Occupancy", fill="black", font=font)
    draw.text((1070, 1095), "68%", fill="black", font=font)
    draw.text((100, 1180), "sgemm_tile_32", fill="black", font=font)
    draw.text((590, 1180), "Occupancy", fill="black", font=font)
    draw.text((1070, 1180), "72%", fill="black", font=font)

    # Code block
    draw.rectangle((80, 1380, 1570, 1780), outline="black", width=2)
    code_lines = [
        "__global__ void saxpy(int n, float a, const float* x, float* y) {",
        "  int i = blockIdx.x * blockDim.x + threadIdx.x;",
        "  if (i < n) y[i] = a * x[i] + y[i];",
        "}",
    ]
    y = 1420
    for line in code_lines:
        draw.text((110, y), line, fill="black", font=font)
        y += 34

    img.save(png)

    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setTitle("tier3_mixed_layout_scanned_cuda")
    c.drawImage(str(png), 10 * mm, 10 * mm, width=w - 20 * mm, height=h - 20 * mm, preserveAspectRatio=True)
    c.save()


def make_tier3_image_heavy_scanned(path: Path, tmp_dir: Path) -> None:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    png = tmp_dir / "tier3_image_heavy_scanned_page.png"
    img = Image.new("RGB", (1654, 2339), "white")
    d = ImageDraw.Draw(img)
    f = ImageFont.load_default()

    d.text((70, 60), "CUDA Chart-heavy (Scanned-like)", fill="black", font=f)
    d.text((70, 90), "Image-only composite of non-repeated charts with axis labels, units, and tick values.", fill="black", font=f)

    # Embed the already-generated rich chart tiles from image-heavy generator style
    # by drawing simplified chart placeholders with explicit axes/ticks labels.
    def draw_chart_box(x: int, y: int, title: str, x_label: str, y_label: str, x_ticks: list[str], y_ticks: list[str]):
        d.rectangle((x, y, x + 700, y + 420), outline="black", width=2)
        d.text((x + 20, y + 15), title, fill="black", font=f)
        ax_x0, ax_y0, ax_x1, ax_y1 = x + 70, y + 350, x + 660, y + 70
        d.line((ax_x0, ax_y0, ax_x1, ax_y0), fill="black", width=2)
        d.line((ax_x0, ax_y0, ax_x0, ax_y1), fill="black", width=2)
        d.text((ax_x1 - 90, ax_y0 + 8), x_label, fill="black", font=f)
        d.text((ax_x0 + 6, ax_y1 - 18), y_label, fill="black", font=f)

        sx = (ax_x1 - ax_x0) / (len(x_ticks) - 1)
        for i, t in enumerate(x_ticks):
            tx = int(ax_x0 + i * sx)
            d.line((tx, ax_y0 - 4, tx, ax_y0 + 4), fill="black", width=1)
            d.text((tx - 12, ax_y0 + 10), t, fill="black", font=f)

        sy = (ax_y0 - ax_y1) / (len(y_ticks) - 1)
        for i, t in enumerate(y_ticks):
            ty = int(ax_y0 - i * sy)
            d.line((ax_x0 - 4, ty, ax_x0 + 4, ty), fill="black", width=1)
            d.text((ax_x0 - 34, ty - 6), t, fill="black", font=f)

    draw_chart_box(70, 150, "Figure 1: Occupancy vs Block Size", "Threads", "Occ (%)", ["64", "128", "256", "512"], ["0", "20", "40", "60", "80"])
    draw_chart_box(870, 150, "Figure 2: Memory Throughput over Time", "Time (ms)", "GB/s", ["0", "5", "10", "15", "20"], ["0", "100", "200", "300", "400"])
    draw_chart_box(70, 1160, "Figure 3: Warp Divergence by Kernel", "Kernel", "Div (%)", ["K1", "K2", "K3", "K4", "K5"], ["0", "10", "20", "30", "40"])
    draw_chart_box(870, 1160, "Figure 4: Optimization Speedup", "Technique", "Speedup (x)", ["B", "C", "T", "A"], ["1.0", "1.5", "2.0", "2.5"])

    d.text((70, 2200), "Note: scanned-like chart page for OCR/layout stress tests.", fill="black", font=f)
    img.save(png)

    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setTitle("tier3_image_heavy_scanned_cuda")
    c.drawImage(str(png), 10 * mm, 10 * mm, width=w - 20 * mm, height=h - 20 * mm, preserveAspectRatio=True)
    c.save()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp_dir = OUT_DIR / "_tmp"

    make_tier1_text_layer(OUT_DIR / "tier1_text_layer_cuda.pdf")
    make_tier2_mixed_layout(OUT_DIR / "tier2_mixed_layout_cuda.pdf")
    make_tier2_rotated(OUT_DIR / "tier2_rotated_blocks_cuda.pdf")
    make_tier3_rotated_scanned(OUT_DIR / "tier3_rotated_scanned_cuda.pdf", tmp_dir)
    make_tier3_scanned_like(OUT_DIR / "tier3_scanned_like_cuda.pdf", tmp_dir)
    make_tier3_image_heavy(OUT_DIR / "tier3_image_heavy_cuda.pdf", tmp_dir)
    make_tier3_image_heavy_scanned(OUT_DIR / "tier3_image_heavy_scanned_cuda.pdf", tmp_dir)
    make_tier3_mixed_layout_scanned(OUT_DIR / "tier3_mixed_layout_scanned_cuda.pdf", tmp_dir)
    print(f"Generated test PDFs under: {OUT_DIR.resolve()}")


if __name__ == "__main__":
    main()
