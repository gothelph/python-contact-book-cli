import argparse
from contextlib import closing
from pathlib import Path
import re
import sqlite3


SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT NOT NULL
)
"""


def single_line(value: str, limit: int) -> str:
    text = value.strip()
    if len(text) > limit or any(ord(char) < 32 or ord(char) == 127 for char in text):
        raise ValueError(f"значение должно быть одной строкой не длиннее {limit} символов")
    return text


def contact(name: str, phone: str, email: str) -> tuple[str, str, str]:
    name, phone, email = single_line(name, 120), single_line(phone, 60), single_line(email, 254)
    if not name or (not phone and not email):
        raise ValueError("нужны имя и хотя бы телефон или почта")
    if phone and (re.fullmatch(r"\+?[0-9(). -]+", phone) is None or
                  not 3 <= sum(char.isdecimal() for char in phone) <= 25):
        raise ValueError("введите телефон с 3–25 цифрами")
    if email and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) is None:
        raise ValueError("введите почту в виде name@example.com")
    return name, phone, email


def run(db: sqlite3.Connection, args: argparse.Namespace) -> None:
    if args.command == "list":
        needle = args.search.casefold()
        rows = db.execute(
            """SELECT id, name, phone, email FROM contacts
               WHERE instr(fold(name), ?) > 0 OR instr(fold(phone), ?) > 0 OR instr(fold(email), ?) > 0
               ORDER BY fold(name), id""",
            (needle, needle, needle),
        ).fetchall()
        if not rows:
            print("Контакты не найдены.")
        for uid, name, phone, email in rows:
            print(f"{uid}\t{name}\t{phone or '—'}\t{email or '—'}")
        return

    with db:
        if args.command == "add":
            entry = contact(args.name, args.phone, args.email)
            cursor = db.execute("INSERT INTO contacts (name, phone, email) VALUES (?, ?, ?)", entry)
            message = f"Добавлен контакт #{cursor.lastrowid}."
        elif args.command == "edit":
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT name, phone, email FROM contacts WHERE id = ?", (args.id,)).fetchone()
            if row is None:
                raise ValueError("контакт не найден")
            values = tuple(old if new is None else new for old, new in zip(row, (args.name, args.phone, args.email)))
            db.execute("UPDATE contacts SET name = ?, phone = ?, email = ? WHERE id = ?",
                       (*contact(*values), args.id))
            message = f"Обновлён контакт #{args.id}."
        else:
            cursor = db.execute("DELETE FROM contacts WHERE id = ?", (args.id,))
            if cursor.rowcount == 0:
                raise ValueError("контакт не найден")
            message = f"Удалён контакт #{args.id}."
    print(message)


def main() -> int:
    parser = argparse.ArgumentParser(description="Адресная книга SQLite.")
    parser.add_argument("--db", type=Path, default=Path("contacts.db"), help="путь к базе")
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser("add", help="добавить контакт")
    add.add_argument("name")
    add.add_argument("--phone", default="")
    add.add_argument("--email", default="")

    listing = commands.add_parser("list", help="просмотреть контакты")
    listing.add_argument("--search", default="", help="фрагмент имени, телефона или почты")

    edit = commands.add_parser("edit", help="изменить контакт")
    edit.add_argument("id", type=int)
    edit.add_argument("--name")
    edit.add_argument("--phone")
    edit.add_argument("--email")

    remove = commands.add_parser("remove", help="удалить контакт")
    remove.add_argument("id", type=int)

    args = parser.parse_args()
    try:
        with closing(sqlite3.connect(args.db)) as db:
            db.create_function("fold", 1, str.casefold)
            db.execute(SCHEMA)
            run(db, args)
    except (sqlite3.Error, ValueError, OverflowError) as error:
        parser.exit(1, f"Ошибка адресной книги — {error}.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
