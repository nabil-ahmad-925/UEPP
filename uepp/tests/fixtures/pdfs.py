"""Synthetic PDFs. They imitate the layouts named in the brief; they are NOT text from any real manual."""
import pymupdf

SIZE = 10


class Writer:
    def __init__(self, date: str | None = "January 2024"):
        self.doc, self.date = pymupdf.open(), date
        self.new_page()

    def new_page(self, date: str | None = "same") -> None:
        self.page = self.doc.new_page()
        date = self.date if date == "same" else date
        if date:
            self.page.insert_text((72, 30), date, fontsize=8)
        self.page.insert_text((280, 825), f"100-{self.doc.page_count}", fontsize=8)
        self.y = 90

    def text(self, text: str, *, bold=False, underline=False, x=72, gap=14) -> None:
        self.y += gap
        font = "hebo" if bold else "helv"
        self.page.insert_text((x, self.y), text, fontsize=SIZE, fontname=font)
        if underline:
            width = pymupdf.get_text_length(text, font, SIZE)
            self.page.draw_line((x, self.y + 1.5), (x + width, self.y + 1.5), width=0.6)

    def table(self, label: str, header: list[str], rows: list[list[tuple]], widths=(80, 250)) -> None:
        """Ruled table; each cell is (text, {bold, underline})."""
        self.text(f"Table {label}", bold=True, gap=26)
        top, height = self.y + 8, 20
        xs = [72]
        for width in widths:
            xs.append(xs[-1] + width)
        all_rows = [[(h, {}) for h in header], *rows]
        for r, row in enumerate(all_rows):
            for c, (text, style) in enumerate(row):
                self.y = top + r * height
                if text:
                    self.text(text, x=xs[c] + 4, gap=13, **style)
        for r in range(len(all_rows) + 1):
            self.page.draw_line((xs[0], top + r * height), (xs[-1], top + r * height), width=0.5)
        for x in xs:
            self.page.draw_line((x, top), (x, top + len(all_rows) * height), width=0.5)
        self.y = top + len(all_rows) * height

    def bytes(self) -> bytes:
        return self.doc.tobytes(no_new_id=True)


def manual() -> bytes:
    """A small manual with boldface and underlined rules, two authority tables and footnotes."""
    w = Writer()
    w.text("Sample Design Manual, Seventh Edition", gap=0)
    w.text("January 2024")
    w.text("Boldface text marks Mandatory standards, listed in Table 9.1A.", gap=28)
    w.text("Underlined text marks Advisory standards, listed in Table 9.1B.", gap=22)
    w.text("203.1 Design Speed", bold=True, gap=30)
    w.text("(1) Local Facilities.", bold=True, gap=22)
    w.text("The design speed for local facilities shall be 30 mph.", bold=True, gap=22)
    w.text("(2) Freeways.", bold=True, gap=22)
    w.text("Freeway ramps should use a design speed of 50 mph.", underline=True, gap=22)
    w.text("203.4 Superelevation", bold=True, gap=30)
    w.text("Superelevation for curves shall be 8 percent maximum.", bold=True, gap=22)
    w.text("Superelevation transitions should be 100 feet long.", underline=True, gap=22)
    w.text("Designers should see Index 203.1 for stopping sight distance.", gap=22)
    w.text("Pas-", gap=22)
    w.text("sing sight distance is distinct from stopping sight distance.", gap=12)
    w.new_page()
    w.table("9.1A", ["Index", "Subject"], [
        [("203.1", {}), ("Local Facilities (1)", {"bold": True})],
        [("203.4", {}), ("Superelevation for curves", {})],
    ])
    w.text("(1) Applies to new construction only.", gap=16)
    w.table("9.1B", ["Index", "Subject"], [
        [("203.1", {}), ("Freeways ramps", {"underline": True})],
        [("203.4", {}), ("Superelevation transitions", {})],
    ])
    w.new_page(date=None)
    w.text("This page has text and carries no revision date.", gap=0)
    return w.bytes()
