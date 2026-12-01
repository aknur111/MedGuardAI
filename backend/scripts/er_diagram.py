"""Write diagrams/er-diagram.md (Mermaid) from the SQLAlchemy models.

Run from the backend folder:  python -m scripts.er_diagram
"""

from pathlib import Path

from app.models import Base

TARGET = Path(__file__).resolve().parents[2] / "diagrams" / "er-diagram.md"


def mermaid() -> str:
    lines = ["erDiagram"]
    tables = Base.metadata.sorted_tables
    for table in tables:
        for foreign_key in sorted(table.foreign_keys, key=lambda fk: fk.parent.name):
            parent = foreign_key.column.table.name
            left = "|o" if foreign_key.parent.nullable else "||"
            right = "o|" if foreign_key.parent.unique else "o{"
            lines.append(f'    {parent} {left}--{right} {table.name} : "{foreign_key.parent.name}"')
    for table in tables:
        lines.append(f"    {table.name} {{")
        for column in table.columns:
            kind = type(column.type).__name__.lower()
            marks = [
                m
                for m, on in (
                    ("PK", column.primary_key),
                    ("FK", column.foreign_keys),
                    ("UK", column.unique),
                )
                if on
            ]
            lines.append(f"        {kind} {column.name} {', '.join(marks)}".rstrip())
        lines.append("    }")
    return "\n".join(lines)


def main() -> None:
    TARGET.write_text(
        "# Database ER diagram\n\n"
        "Task: MED-23. Generated from `backend/app/models.py` with "
        "`python -m scripts.er_diagram`. Do not edit by hand.\n\n"
        f"```mermaid\n{mermaid()}\n```\n",
        encoding="utf-8",
    )
    print(f"written {TARGET}")


if __name__ == "__main__":
    main()
