import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from werkzeug.security import generate_password_hash

from app.content import INITIAL_BOARD_MEMBERS, INITIAL_COMPETITION_EVENTS, INITIAL_DOCUMENTS, INITIAL_GALLERY_ALBUMS, INITIAL_NEWS, INITIAL_PAGES, INITIAL_SETTINGS


def get_connection(database_path):
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    return connection


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_database(database_path):
    Path(database_path).parent.mkdir(parents=True, exist_ok=True)
    with get_connection(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS pages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                summary TEXT NOT NULL DEFAULT '',
                body TEXT NOT NULL DEFAULT '',
                position INTEGER NOT NULL DEFAULT 100,
                is_published INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS news (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'Club',
                image_filename TEXT,
                document_filename TEXT,
                is_featured INTEGER NOT NULL DEFAULT 0,
                is_published INTEGER NOT NULL DEFAULT 1,
                published_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS board_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                role TEXT NOT NULL,
                group_name TEXT NOT NULL DEFAULT 'Conseil d''administration',
                email TEXT NOT NULL DEFAULT '',
                phone TEXT NOT NULL DEFAULT '',
                photo_filename TEXT NOT NULL DEFAULT '',
                display_order INTEGER NOT NULL DEFAULT 100,
                is_active INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS competition_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                document_filename TEXT NOT NULL DEFAULT '',
                image_filename TEXT NOT NULL DEFAULT '',
                is_published INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS competition_categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                podium_image_filename TEXT NOT NULL DEFAULT '',
                display_order INTEGER NOT NULL DEFAULT 100,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (event_id) REFERENCES competition_events (id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS competition_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category_id INTEGER NOT NULL,
                first_name TEXT NOT NULL DEFAULT '',
                last_name TEXT NOT NULL DEFAULT '',
                points TEXT NOT NULL DEFAULT '',
                ranking INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (category_id) REFERENCES competition_categories (id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS gallery_albums (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                date_label TEXT NOT NULL DEFAULT '',
                prefix TEXT NOT NULL UNIQUE,
                display_order INTEGER NOT NULL DEFAULT 100,
                is_active INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                section TEXT NOT NULL,
                title TEXT NOT NULL,
                url TEXT NOT NULL,
                display_order INTEGER NOT NULL DEFAULT 100,
                updated_at TEXT NOT NULL
            );
            """
        )
        ensure_columns(connection)
        seed_database(connection)


def ensure_columns(connection):
    board_columns = [row["name"] for row in connection.execute("PRAGMA table_info(board_members)").fetchall()]
    if "photo_filename" not in board_columns:
        connection.execute("ALTER TABLE board_members ADD COLUMN photo_filename TEXT NOT NULL DEFAULT ''")


def seed_database(connection):
    now = utc_now()
    user_count = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if user_count == 0:
        username = os.getenv("ADMIN_USERNAME", "admin")
        password = os.getenv("ADMIN_PASSWORD", "admin")
        connection.execute(
            "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
            (username, generate_password_hash(password), now),
        )

    page_count = connection.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    if page_count == 0:
        connection.executemany(
            """
            INSERT INTO pages (slug, title, summary, body, position, is_published, updated_at)
            VALUES (:slug, :title, :summary, :body, :position, 1, :updated_at)
            """,
            [{**page, "updated_at": now} for page in INITIAL_PAGES],
        )

    news_count = connection.execute("SELECT COUNT(*) FROM news").fetchone()[0]
    if news_count == 0:
        connection.executemany(
            """
            INSERT INTO news (title, body, category, is_featured, is_published, published_at, updated_at)
            VALUES (:title, :body, :category, :is_featured, 1, :published_at, :updated_at)
            """,
            [{**item, "published_at": now, "updated_at": now} for item in INITIAL_NEWS],
        )

    for key, value in INITIAL_SETTINGS.items():
        connection.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
            (key, value),
        )

    for album in INITIAL_GALLERY_ALBUMS:
        connection.execute(
            """
            INSERT INTO gallery_albums (title, date_label, prefix, display_order, is_active, updated_at)
            VALUES (:title, :date_label, :prefix, :display_order, 1, :updated_at)
            ON CONFLICT(prefix) DO UPDATE SET
                title = excluded.title,
                date_label = excluded.date_label,
                display_order = excluded.display_order,
                updated_at = excluded.updated_at
            """,
            {**album, "updated_at": now},
        )

    document_count = connection.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    if document_count == 0:
        connection.executemany(
            """
            INSERT INTO documents (section, title, url, display_order, updated_at)
            VALUES (:section, :title, :url, :display_order, :updated_at)
            """,
            [{**doc, "updated_at": now} for doc in INITIAL_DOCUMENTS],
        )

    member_count = connection.execute("SELECT COUNT(*) FROM board_members").fetchone()[0]
    if member_count == 0:
        connection.executemany(
            """
            INSERT INTO board_members (name, role, group_name, photo_filename, display_order, is_active, updated_at)
            VALUES (:name, :role, :group_name, :photo_filename, :display_order, 1, :updated_at)
            """,
            [{**member, "updated_at": now} for member in INITIAL_BOARD_MEMBERS],
        )
    else:
        for member in INITIAL_BOARD_MEMBERS:
            connection.execute(
                """
                UPDATE board_members
                SET photo_filename = COALESCE(NULLIF(photo_filename, ''), :photo_filename), updated_at = :updated_at
                WHERE name = :name
                """,
                {**member, "updated_at": now},
            )

    event_count = connection.execute("SELECT COUNT(*) FROM competition_events").fetchone()[0]
    if event_count == 0:
        for event in INITIAL_COMPETITION_EVENTS:
            cursor = connection.execute(
                """
                INSERT INTO competition_events (title, description, document_filename, image_filename, is_published, updated_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                (event["title"], event["description"], event["document_filename"], event["image_filename"], now),
            )
            event_id = cursor.lastrowid
            for index, category in enumerate(event["categories"], start=1):
                category_cursor = connection.execute(
                    """
                    INSERT INTO competition_categories (event_id, title, description, podium_image_filename, display_order, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (event_id, category["title"], category["description"], category["podium_image_filename"], index * 10, now),
                )
                category_id = category_cursor.lastrowid
                for result in category["results"]:
                    connection.execute(
                        """
                        INSERT INTO competition_results (category_id, first_name, last_name, points, ranking, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (category_id, result["first_name"], result["last_name"], result["points"], result["ranking"], now),
                    )
    else:
        for event in INITIAL_COMPETITION_EVENTS:
            connection.execute(
                """
                UPDATE competition_events
                SET image_filename = COALESCE(NULLIF(image_filename, ''), ?), updated_at = ?
                WHERE title = ?
                """,
                (event["image_filename"], now, event["title"]),
            )
        category_images = {
            "Carabine 10m": "competition-podium-2022-a.jpg",
            "Pistolet 10m": "competition-podium-2022-b.jpg",
            "Carabine 50m": "gallery-competitions-03.jpg",
            "Pistolet 25m 22LR": "gallery-competitions-04.jpg",
            "Pistolet 25m percussion centrale": "gallery-competitions-05.jpg",
        }
        for title, filename in category_images.items():
            connection.execute(
                """
                UPDATE competition_categories
                SET podium_image_filename = COALESCE(NULLIF(podium_image_filename, ''), ?), updated_at = ?
                WHERE title = ?
                """,
                (filename, now, title),
            )
