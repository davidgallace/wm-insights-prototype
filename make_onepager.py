"""make_onepager.py — one-page PDF summary of the work sample (application attachment)."""

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

INK, NAVY, BRONZE = HexColor("#14202E"), HexColor("#0E2A47"), HexColor("#A07E3C")
POS, NEG, MUTED, LINE = HexColor("#2F6F54"), HexColor("#A8433A"), HexColor("#5D6672"), HexColor("#D9DCD7")
PAPER = HexColor("#F4F5F2")
W, H = A4
M = 46  # margin


def wrap(text, font, size, width):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if stringWidth(t, font, size) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w_
    lines.append(cur)
    return lines


def para(c, x, y, text, width, font="Helvetica", size=9.3, leading=13, color=INK):
    c.setFont(font, size)
    c.setFillColor(color)
    for ln in wrap(text, font, size, width):
        c.drawString(x, y, ln)
        y -= leading
    return y


def eyebrow(c, x, y, label):
    c.setFont("Helvetica-Bold", 8.3)
    c.setFillColor(BRONZE)
    c.drawString(x, y, label.upper())
    c.setStrokeColor(LINE)
    c.setLineWidth(0.7)
    lw = stringWidth(label.upper(), "Helvetica-Bold", 8.3)
    c.line(x + lw + 8, y + 2.6, W - M, y + 2.6)
    return y - 15


def build(path="onepager_work_sample.pdf"):
    c = canvas.Canvas(path, pagesize=A4)

    # ---------------------------------------------------------------- masthead
    c.setFillColor(INK)
    c.rect(0, H - 86, W, 86, stroke=0, fill=1)
    c.setFillColor(BRONZE)
    c.rect(0, H - 88.5, W, 2.5, stroke=0, fill=1)
    c.setFillColor(HexColor("#F2EEE4"))
    c.setFont("Times-Bold", 17.5)
    c.drawString(M, H - 40, "Work sample — WM Reporting & Dashboard Prototype")
    c.setFont("Helvetica", 9.2)
    c.setFillColor(HexColor("#AEB7C0"))
    c.drawString(M, H - 57, "Prepared for the application: WM Data Analyst Intern, Zurich  ·  Built end-to-end on synthetic data")
    c.setFont("Helvetica", 8.6)
    c.drawString(M, H - 72, "[Your Name]  ·  [email]  ·  [phone]  ·  [LinkedIn]")

    y = H - 112

    # ----------------------------------------------------------------- problem
    y = eyebrow(c, M, y, "Problem")
    y = para(c, M, y,
             "A WM reporting team receives raw core-banking extracts — client master, monthly positions, "
             "flows, mandates, fees — that are duplicated, inconsistently coded and incomplete. Senior "
             "management needs trustworthy KPIs and, more importantly, an answer to: where is growth "
             "actually coming from, and where is it at risk?", W - 2 * M)
    y -= 8

    # ------------------------------------------------------------------ action
    y = eyebrow(c, M, y, "Action — a reproducible pipeline, not a one-off analysis")
    boxes = ["Raw extracts\n6 CSV feeds", "SQL cleaning\nDQ report first", "Star schema\n3 dims - 4 facts",
             "Analytical marts\ncubes - RM league", "Dashboard + DAX\nmgmt commentary"]
    bw, bh, gap = 92, 34, (W - 2 * M - 5 * 92) / 4
    bx, by = M, y - bh
    c.setFont("Helvetica-Bold", 7.6)
    for i, b in enumerate(boxes):
        x0 = bx + i * (bw + gap)
        c.setFillColor(PAPER)
        c.setStrokeColor(NAVY)
        c.setLineWidth(0.9)
        c.rect(x0, by, bw, bh, stroke=1, fill=1)
        t1, t2 = b.split("\n")
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", 7.7)
        c.drawCentredString(x0 + bw / 2, by + bh - 13, t1)
        c.setFont("Helvetica", 7.1)
        c.setFillColor(MUTED)
        c.drawCentredString(x0 + bw / 2, by + bh - 24, t2)
        if i < 4:
            c.setFillColor(BRONZE)
            ax = x0 + bw + gap / 2
            c.drawCentredString(ax, by + bh / 2 - 2.5, ">")
    y = by - 14
    y = para(c, M, y,
             "Data quality is a first-class output: seven checks run in SQL before cleaning (duplicates, "
             "domicile variants, negative market values, orphan flows, missing fees), each with a documented "
             "remediation rule; a post-load referential-integrity gate fails the pipeline on violations. "
             "The Power BI kit ships the cleaned marts, a DAX library with semi-additive AUM handled via "
             "LASTNONBLANK, and a build guide including row-level security and incremental refresh.", W - 2 * M)
    y -= 8

    # ----------------------------------------------------------------- results
    y = eyebrow(c, M, y, "Result — the numbers, as management would read them")
    kpis = [("AUM", "CHF 14.8bn", "+4.9% YTD", POS),
            ("NNM YTD", "+CHF 149m", "+2.1% annualised", POS),
            ("RoA (TTM)", "74.9 bps", "all revenue", INK),
            ("Discretionary", "41.6%", "+5.8pp vs Jun-24", POS),
            ("Active clients", "1,173", "top-10 conc. 12.7%", INK)]
    kw = (W - 2 * M - 4 * 10) / 5
    ky = y - 46
    for i, (lbl, val, sub, col) in enumerate(kpis):
        x0 = M + i * (kw + 10)
        c.setFillColor(HexColor("#FFFFFF"))
        c.setStrokeColor(LINE)
        c.setLineWidth(0.8)
        c.rect(x0, ky, kw, 46, stroke=1, fill=1)
        c.setFillColor(MUTED)
        c.setFont("Helvetica-Bold", 6.7)
        c.drawString(x0 + 7, ky + 34, lbl.upper())
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 12.5)
        c.drawString(x0 + 7, ky + 19, val)
        c.setFillColor(col)
        c.setFont("Helvetica", 7.2)
        c.drawString(x0 + 7, ky + 8, sub)
    y = ky - 16

    insights = [
        ("Growth quality.", "+4.9% YTD AUM decomposes into +0.5pt net new money and +4.4pt market "
         "effect - growth is currently market-dependent; NNM is the H2 lever."),
        ("Booking-centre divergence.", "Zurich +7.2% trailing-12M NNM vs Geneva -1.1%; growth is "
         "concentrated in the Zurich UHNW book."),
        ("Retention watch item.", "The Latin America desk shows four consecutive negative quarters "
         "(cumulative CHF -140m, Q2-26 alone -61m) - a client-level retention review is recommended."),
        ("Data quality, quantified.", "14 duplicate clients removed, 131 domicile variants normalised, "
         "5 orphan flows excluded, 2.3% of fee records imputed and flagged - all visible on a dashboard tab."),
    ]
    for head, body in insights:
        c.setFont("Helvetica-Bold", 9.3)
        c.setFillColor(NAVY)
        c.drawString(M, y, head)
        hw = stringWidth(head + " ", "Helvetica-Bold", 9.3)
        first = wrap(body, "Helvetica", 9.3, W - 2 * M - hw)
        c.setFont("Helvetica", 9.3)
        c.setFillColor(INK)
        c.drawString(M + hw, y, first[0])
        rest = " ".join(first[1:])
        y -= 13
        if rest:
            y = para(c, M, y, rest, W - 2 * M)
    y -= 6

    # ------------------------------------------------------------- the package
    y = eyebrow(c, M, y, "See it yourself")
    c.setFillColor(PAPER)
    c.setStrokeColor(BRONZE)
    c.setLineWidth(1)
    c.rect(M, y - 40, W - 2 * M, 42, stroke=1, fill=1)
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 9.4)
    c.drawString(M + 12, y - 12, "Live dashboard:")
    c.drawString(M + 12, y - 28, "Code + SQL + DAX + build guide:")
    c.setFont("Helvetica", 9.4)
    c.setFillColor(NAVY)
    c.drawString(M + 100, y - 12, "[GitHub Pages link]   - booking-centre and segment slicers recompute every KPI live")
    c.drawString(M + 178, y - 28, "[GitHub repository link]")
    y -= 56

    # ------------------------------------------------------------------ footer
    c.setStrokeColor(LINE)
    c.setLineWidth(0.7)
    c.line(M, 58, W - M, 58)
    c.setFont("Helvetica", 7.6)
    c.setFillColor(MUTED)
    c.drawString(M, 46, "Stack: Python · DuckDB SQL · dimensional modelling (star schema) · DAX · Power BI / Chart.js")
    c.drawString(M, 35, "All data is synthetic (seeded simulation). This prototype is an independent work sample - no affiliation with, and no data of, any institution.")

    c.save()
    print(f"written: {path}")


if __name__ == "__main__":
    build()
