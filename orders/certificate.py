"""
Certificate of Authenticity — premium PDF generated per paid order.
Dark espresso frame, antique gold rules, classic serif typography.
"""
import io

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

INK = HexColor('#16100c')
ESPRESSO = HexColor('#2e1f1a')
GOLD = HexColor('#c9a14f')
TAUPE = HexColor('#7a6a62')
PARCHMENT = HexColor('#f6f2ec')


def build_certificate_pdf(order):
    """Return PDF bytes for the order's certificate of authenticity."""
    buf = io.BytesIO()
    page_w, page_h = A4
    c = canvas.Canvas(buf, pagesize=A4)

    # ── Background ──
    c.setFillColor(PARCHMENT)
    c.rect(0, 0, page_w, page_h, stroke=0, fill=1)

    # ── Double frame ──
    c.setStrokeColor(ESPRESSO)
    c.setLineWidth(3)
    c.rect(12 * mm, 12 * mm, page_w - 24 * mm, page_h - 24 * mm)
    c.setStrokeColor(GOLD)
    c.setLineWidth(0.8)
    c.rect(16 * mm, 16 * mm, page_w - 32 * mm, page_h - 32 * mm)

    y = page_h - 42 * mm

    # ── Brand ──
    c.setFillColor(INK)
    c.setFont('Times-Bold', 26)
    c.drawCentredString(page_w / 2, y, 'K A N G A R L I')
    y -= 8 * mm
    c.setFont('Helvetica', 8)
    c.setFillColor(TAUPE)
    c.drawCentredString(page_w / 2, y, 'L E A T H E R   G O O D S   ·   B A K U')

    # gold rule
    y -= 10 * mm
    c.setStrokeColor(GOLD)
    c.setLineWidth(1)
    c.line(page_w / 2 - 25 * mm, y, page_w / 2 + 25 * mm, y)

    # ── Title ──
    y -= 16 * mm
    c.setFillColor(ESPRESSO)
    c.setFont('Times-Italic', 20)
    c.drawCentredString(page_w / 2, y, 'Certificate of Authenticity')

    y -= 12 * mm
    c.setFont('Helvetica', 9)
    c.setFillColor(TAUPE)
    c.drawCentredString(
        page_w / 2, y,
        'This document certifies that the following pieces are genuine,'
    )
    y -= 5 * mm
    c.drawCentredString(
        page_w / 2, y,
        'handcrafted from authentic leather and inspected in our atelier.'
    )

    # ── Order meta ──
    y -= 16 * mm
    c.setFillColor(INK)
    c.setFont('Helvetica-Bold', 9)
    c.drawString(30 * mm, y, f'CERTIFICATE Nº  KL-{order.created:%Y}-{order.id:05d}')
    c.drawRightString(page_w - 30 * mm, y, f'DATE  {order.created:%d %B %Y}')
    y -= 6 * mm
    c.setFont('Helvetica', 9)
    c.setFillColor(TAUPE)
    c.drawString(30 * mm, y, f'Issued to: {order.first_name} {order.last_name}')

    # ── Items table ──
    y -= 14 * mm
    c.setStrokeColor(ESPRESSO)
    c.setLineWidth(1.2)
    c.line(30 * mm, y, page_w - 30 * mm, y)
    y -= 7 * mm
    c.setFillColor(ESPRESSO)
    c.setFont('Helvetica-Bold', 8)
    c.drawString(30 * mm, y, 'PIECE')
    c.drawString(105 * mm, y, 'ARTISAN')
    c.drawString(145 * mm, y, 'CATEGORY')
    c.drawRightString(page_w - 30 * mm, y, 'QTY')
    y -= 4 * mm
    c.setStrokeColor(GOLD)
    c.setLineWidth(0.6)
    c.line(30 * mm, y, page_w - 30 * mm, y)

    c.setFont('Helvetica', 9)
    for item in order.items.select_related('product__artisan', 'product__category').all():
        if item.product is None:
            continue
        y -= 8 * mm
        if y < 70 * mm:  # avoid colliding with the signature block
            break
        c.setFillColor(INK)
        name = item.product.name
        if len(name) > 42:
            name = name[:40] + '…'
        c.drawString(30 * mm, y, name)
        c.setFillColor(TAUPE)
        c.drawString(105 * mm, y, item.product.artisan.name[:20])
        c.drawString(145 * mm, y, item.product.category.name[:18])
        c.drawRightString(page_w - 30 * mm, y, str(item.quantity))

    # ── Signature block ──
    sig_y = 48 * mm
    c.setStrokeColor(ESPRESSO)
    c.setLineWidth(0.8)
    c.line(30 * mm, sig_y, 85 * mm, sig_y)
    c.line(page_w - 85 * mm, sig_y, page_w - 30 * mm, sig_y)
    c.setFont('Helvetica', 7)
    c.setFillColor(TAUPE)
    c.drawString(30 * mm, sig_y - 5 * mm, 'MASTER OF THE ATELIER')
    c.drawRightString(page_w - 30 * mm, sig_y - 5 * mm, 'KANGARLI LEATHER, BAKU')

    c.setFont('Times-Italic', 16)
    c.setFillColor(ESPRESSO)
    c.drawString(36 * mm, sig_y + 3 * mm, 'Kangarli')

    # ── Footer ──
    c.setFont('Helvetica', 6.5)
    c.setFillColor(TAUPE)
    c.drawCentredString(
        page_w / 2, 24 * mm,
        'Genuine leather ages with character. Every mark it earns is part of its story.'
    )

    c.showPage()
    c.save()
    buf.seek(0)
    return buf.read()
