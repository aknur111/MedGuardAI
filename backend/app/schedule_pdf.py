"""The printed sheet of an approved schedule (FR-34, UC-21). No database, no web framework.

One A4 page for a usual regimen: the prescribed medicines, then the day of the patient
by time. The sheet is for the patient, so it never mentions alerts or decisions.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import Align, MethodReturnValue, XPos, YPos

from app.scheduling import MEAL_TIMES, Meal, format_time

FONTS = Path(__file__).parent / "fonts"
FONT = "Golos Text"

# The colours of the web application (frontend/src/app/globals.css). No meaning depends
# on them, so the sheet stays clear on a black and white printer.
PRIMARY = (141, 47, 73)
PRIMARY_SOFT = (245, 232, 236)
INK = (27, 34, 53)
MUTED = (90, 98, 116)
PANEL = (243, 246, 250)
BORDER = (199, 207, 220)
WHITE = (255, 255, 255)

MARGIN = 16
WIDTH = 210 - 2 * MARGIN
PAD = 2.4
ROW_PAD = 1.8
CLOSING = 32

MEAL_LABEL = {
    Meal.ANY: "независимо от еды",
    Meal.BEFORE: "до еды",
    Meal.WITH: "во время еды",
    Meal.AFTER: "после еды",
    Meal.EMPTY_STOMACH: "натощак",
    Meal.BEDTIME: "перед сном",
}


@dataclass(frozen=True)
class Line:
    """One medicine of the schedule."""

    drug: str
    dose_mg: float
    meal: Meal
    times: tuple[str, ...]
    start: date
    end: date
    # The active substance, if `drug` is its Russian name.
    substance: str | None = None
    # The doctor's own words, where they say more than the meal relation.
    note: str | None = None

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


@dataclass(frozen=True)
class Sheet:
    schedule_id: int
    clinic: str
    city: str
    patient_id: int
    patient: str
    birth_date: date
    doctor: str
    specialty: str
    approved_on: date
    lines: tuple[Line, ...]


def day(value: date) -> str:
    return value.strftime("%d.%m.%Y")


def dose(milligrams: float) -> str:
    """12.5 -> '12,5 мг', 500.0 -> '500 мг', without rounding."""
    text = f"{milligrams:.6f}".rstrip("0").rstrip(".")
    return text.replace(".", ",") + " мг"


def by_time(lines: tuple[Line, ...]) -> list[tuple[str, list[Line]]]:
    """The day of the patient: every time with the medicines taken then."""
    found: dict[str, list[Line]] = defaultdict(list)
    for line in lines:
        for time in line.times:
            found[time].append(line)
    return sorted(found.items())


@dataclass(frozen=True)
class Text:
    """A piece of text of a table cell; the pieces of a cell stand under each other."""

    value: str
    size: float = 10
    bold: bool = False
    colour: tuple[int, int, int] = INK

    @property
    def leading(self) -> float:
        return self.size * 0.46


@dataclass(frozen=True)
class Column:
    title: str
    width: float


Cell = tuple[Text, ...]


class _Page(FPDF):
    def __init__(self, sheet: Sheet):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.sheet = sheet
        self.add_font(FONT, "", FONTS / "GolosText-Regular.ttf")
        self.add_font(FONT, "B", FONTS / "GolosText-Bold.ttf")
        self.set_margins(MARGIN, 34, MARGIN)
        self.set_auto_page_break(True, margin=24)
        self.c_margin = 0  # the paddings below are the only ones
        self.set_line_width(0.2)

    def use(self, text: Text) -> None:
        self.set_font(FONT, "B" if text.bold else "", text.size)
        self.set_text_color(*text.colour)

    def put(self, text: Text, x: float, y: float, width: float, align: Align = Align.L) -> float:
        """Write a wrapped text at a place and return the y below it."""
        self.use(text)
        self.set_xy(x, y)
        self.multi_cell(
            width, text.leading, text.value, align=align, new_x=XPos.LEFT, new_y=YPos.NEXT
        )
        return self.get_y()

    def height_of(self, text: Text, width: float) -> float:
        self.use(text)
        return self.multi_cell(
            width, text.leading, text.value, dry_run=True, output=MethodReturnValue.HEIGHT
        )

    def room_for(self, height: float) -> bool:
        return self.get_y() + height <= self.page_break_trigger

    def logo(self, x: float, y: float, size: float) -> None:
        """The shield of the application (frontend/src/app/icon.svg)."""
        unit = size / 32
        self.set_fill_color(*PRIMARY)
        self.rect(x, y, size, size, style="F", round_corners=True, corner_radius=8 * unit)
        with self.local_context():
            self.set_draw_color(*WHITE)
            self.set_line_width(2 * unit)
            shield = ((16, 7), (23, 10), (23, 15.5), (20.8, 21.4), (16, 25))
            points = [*shield, *((32 - px, py) for px, py in reversed(shield[1:-1]))]
            self.polygon([(x + px * unit, y + py * unit) for px, py in points], style="D")
            self.line(x + 16 * unit, y + 12.5 * unit, x + 16 * unit, y + 18.5 * unit)
            self.line(x + 13 * unit, y + 15.5 * unit, x + 19 * unit, y + 15.5 * unit)

    def header(self) -> None:
        half = WIDTH / 2
        self.logo(MARGIN, 12, 11)
        self.put(Text("MedGuard", 14, bold=True), MARGIN + 14, 12.4, half - 14)
        self.put(Text("Безопасность назначений", 8, colour=MUTED), MARGIN + 14, 19, half - 14)
        right = MARGIN + half
        self.put(Text(self.sheet.clinic, 10, bold=True), right, 13, half, Align.R)
        self.put(Text(self.sheet.city, 8, colour=MUTED), right, 19, half, Align.R)
        self.set_fill_color(*PRIMARY)
        self.rect(MARGIN, 27, WIDTH, 0.8, style="F")
        self.set_y(34)

    def footer(self) -> None:
        self.set_draw_color(*BORDER)
        self.line(MARGIN, 279, MARGIN + WIDTH, 279)
        note = (
            "Решение о лечении принял врач. Лист составлен программой MedGuard "
            "и не является рецептурным бланком."
        )
        self.put(Text(note, 7, colour=MUTED), MARGIN, 281, WIDTH - 40)
        number = Text(
            f"Лист № {self.sheet.schedule_id}. Страница {self.page_no()} из {{nb}}", 7, colour=MUTED
        )
        self.use(number)
        # {nb} becomes the number of pages later and is wider than it.
        spare = self.get_string_width("{nb}") - self.get_string_width("0")
        self.put(number, MARGIN + WIDTH - 40, 281, 40 + spare, Align.R)

    def heading(self, value: str, keep_with: float = 30) -> None:
        if not self.room_for(keep_with):
            self.add_page()
        self.set_y(self.put(Text(value, 12, bold=True), MARGIN, self.get_y(), WIDTH) + 2)

    def people(self) -> None:
        """Who the sheet is for and who approved it."""
        sheet, half, top = self.sheet, WIDTH / 2, self.get_y()
        blocks = (
            ("ПАЦИЕНТ", sheet.patient, "Дата рождения: " + day(sheet.birth_date),
             f"Номер пациента: {sheet.patient_id}"),
            ("ВРАЧ", sheet.doctor, sheet.specialty[:1].upper() + sheet.specialty[1:],
             "Утверждено: " + day(sheet.approved_on)),
        )  # fmt: skip
        columns = [
            (
                Text(label, 7.5, bold=True, colour=PRIMARY),
                Text(name, 11.5, bold=True),
                Text(first, 9.5),
                Text(second, 9.5),
            )
            for label, name, first, second in blocks
        ]
        width = half - 10
        height = max(sum(self.height_of(t, width) + 1 for t in column) for column in columns)
        self.set_fill_color(*PANEL)
        self.rect(MARGIN, top, WIDTH, height + 9, style="F", round_corners=True, corner_radius=3)
        self.set_draw_color(*BORDER)
        self.line(MARGIN + half, top + 5, MARGIN + half, top + height + 4)
        for index, column in enumerate(columns):
            y = top + 5
            for text in column:
                y = self.put(text, MARGIN + index * half + 5, y, width) + 1
        self.set_y(top + height + 9)

    def table_head(self, columns: tuple[Column, ...]) -> None:
        height, x, y = 8, MARGIN, self.get_y()
        self.set_fill_color(*PRIMARY)
        self.rect(MARGIN, y, WIDTH, height, style="F")
        for column in columns:
            title = Text(column.title, 8.5, bold=True, colour=WHITE)
            self.put(title, x + PAD, y + (height - title.leading) / 2, column.width - 2 * PAD)
            x += column.width
        self.set_y(y + height)

    def grid(self, columns: tuple[Column, ...], groups: list[list[tuple[Cell, ...]]]) -> None:
        """A table of groups of rows. The first cell of a group stands once, in its first
        row, and again when the group goes on to the next page."""
        self.table_head(columns)
        for group in groups:
            for index, cells in enumerate(group):
                height = 2 * ROW_PAD + max(
                    sum(self.height_of(text, column.width - 2 * PAD) for text in cell)
                    for column, cell in zip(columns, cells, strict=True)
                )
                new_page = not self.room_for(height)
                if new_page:
                    self.add_page()
                    self.table_head(columns)
                self.row(columns, cells, height, first=index == 0 or new_page)
        self.set_draw_color(*PRIMARY)
        self.line(MARGIN, self.get_y(), MARGIN + WIDTH, self.get_y())

    def row(
        self, columns: tuple[Column, ...], cells: tuple[Cell, ...], height: float, first: bool
    ) -> None:
        x, y = MARGIN, self.get_y()
        self.set_fill_color(*PRIMARY_SOFT)
        self.rect(x, y, columns[0].width, height, style="F")
        self.set_draw_color(*BORDER)
        line_from = MARGIN if first else MARGIN + columns[0].width
        self.line(line_from, y, MARGIN + WIDTH, y)
        for index, (column, cell) in enumerate(zip(columns, cells, strict=True)):
            if index or first:
                below = y + ROW_PAD
                for text in cell:
                    below = self.put(text, x + PAD, below, column.width - 2 * PAD)
            x += column.width
        self.set_y(y + height)


def _name(line: Line) -> Cell:
    substance = (Text(line.substance, 8, colour=MUTED),) if line.substance else ()
    return (Text(line.drug, 10, bold=True), *substance)


def _medicines(page: _Page, lines: tuple[Line, ...]) -> None:
    columns = (
        Column("№", 9),
        Column("Препарат", 46),
        Column("Доза", 21),
        Column("Раз в день", 23),
        Column("Как принимать", 36),
        Column("Курс", WIDTH - 135),
    )
    page.grid(
        columns,
        [
            [
                (
                    (Text(str(number), 10, bold=True, colour=PRIMARY),),
                    _name(line),
                    (Text(dose(line.dose_mg), 10, bold=True),),
                    (Text(str(len(line.times)), 10),),
                    (
                        Text(MEAL_LABEL[line.meal]),
                        *((Text(line.note, 8, colour=MUTED),) if line.note else ()),
                    ),
                    (
                        Text(f"с {day(line.start)}"),
                        Text(f"по {day(line.end)}, {line.days} дн."),
                    ),
                )
            ]
            for number, line in enumerate(lines, 1)
        ],
    )


def _day(page: _Page, lines: tuple[Line, ...]) -> None:
    columns = (
        Column("Время", 24),
        Column("Препарат", 60),
        Column("Доза", 24),
        Column("Как принимать", 39),
        Column("По какой день", WIDTH - 147),
    )
    page.grid(
        columns,
        [
            [
                (
                    (Text(time, 12, bold=True, colour=PRIMARY),),
                    (Text(line.drug, 10, bold=True),),
                    (Text(dose(line.dose_mg), 10),),
                    (Text(MEAL_LABEL[line.meal]),),
                    (Text(day(line.end)),),
                )
                for line in taken
            ]
            for time, taken in by_time(lines)
        ],
    )


def _closing(page: _Page) -> None:
    """How to read the times, and the place for the signature; kept on one page."""
    if not page.room_for(CLOSING):
        page.add_page()
    breakfast, lunch, dinner = (format_time(minute) for minute in MEAL_TIMES)
    top = page.get_y()
    page.set_fill_color(*PANEL)
    page.rect(MARGIN, top, WIDTH, 16, style="F")
    page.set_fill_color(*PRIMARY)
    page.rect(MARGIN, top, 1.2, 16, style="F")
    y = page.put(
        Text("Не меняйте дозу и длительность курса без врача.", 9.5, bold=True),
        MARGIN + 5, top + 3, WIDTH - 10,
    )  # fmt: skip
    page.put(
        Text(f"Время рассчитано на завтрак в {breakfast}, обед в {lunch} и ужин в {dinner}.", 9),
        MARGIN + 5, y + 1, WIDTH - 10,
    )  # fmt: skip
    y = top + 27
    page.set_draw_color(*MUTED)
    for x, width, label in ((MARGIN, 85, "Подпись врача"), (MARGIN + 95, 45, "Дата")):
        page.line(x, y, x + width, y)
        page.put(Text(label, 8, colour=MUTED), x, y + 1, width)


def render(sheet: Sheet) -> bytes:
    page = _Page(sheet)
    page.set_title(f"MedGuard, расписание № {sheet.schedule_id}")
    page.set_lang("ru")
    page.add_page()
    title = Text("Назначения и расписание приёма", 18, bold=True)
    page.set_y(page.put(title, MARGIN, page.get_y(), WIDTH) + 4)
    page.people()
    page.ln(5.5)
    page.heading("Препараты")
    _medicines(page, sheet.lines)
    page.ln(5.5)
    page.heading("Приём по часам, каждый день курса")
    _day(page, sheet.lines)
    page.ln(5)
    _closing(page)
    return bytes(page.output())
