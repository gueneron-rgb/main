from functools import wraps
from pathlib import Path

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash
from werkzeug.utils import secure_filename

from app.database import get_connection, utc_now

bp = Blueprint("site", __name__)
ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
ALLOWED_DOCUMENT_EXTENSIONS = {"pdf", "doc", "docx", "xls", "xlsx"}


def database():
    return get_connection(current_app.config["DATABASE_PATH"])


def load_settings(connection):
    rows = connection.execute("SELECT key, value FROM settings").fetchall()
    return {row["key"]: row["value"] for row in rows}


def load_navigation(connection):
    return connection.execute(
        "SELECT slug, title FROM pages WHERE is_published = 1 ORDER BY position, title"
    ).fetchall()


def admin_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("admin_user_id"):
            return redirect(url_for("site.admin_login", next=request.path))
        return view(*args, **kwargs)

    return wrapped_view


def save_upload(field_name, allowed_extensions):
    upload = request.files.get(field_name)
    if not upload or not upload.filename:
        return None
    extension = upload.filename.rsplit(".", 1)[-1].lower() if "." in upload.filename else ""
    if extension not in allowed_extensions:
        flash("File type is not allowed.", "error")
        return None
    filename = f"{utc_now().replace(':', '-').replace('+', '-')}-{secure_filename(upload.filename)}"
    destination = Path(current_app.config["UPLOAD_FOLDER"]) / filename
    upload.save(destination)
    return filename


def image_url(filename):
    if not filename:
        return None
    if filename.startswith(("board-", "competition-", "gallery-")):
        return url_for("static", filename=f"img/{filename}")
    return url_for("static", filename=f"uploads/{filename}")


def local_gallery_files(prefix):
    image_dir = Path(current_app.root_path) / "static" / "img"
    files = []
    for extension in ALLOWED_IMAGE_EXTENSIONS:
        files.extend(path.name for path in image_dir.glob(f"gallery-{prefix}-*.{extension}"))
    return sorted(files)


def gallery_album_data(connection=None, active_only=True):
    should_close = connection is None
    connection = connection or database()
    query = "SELECT * FROM gallery_albums"
    if active_only:
        query += " WHERE is_active = 1"
    query += " ORDER BY display_order, id"
    rows = connection.execute(query).fetchall()
    albums = [{**dict(row), "images": local_gallery_files(row["prefix"])} for row in rows]
    if should_close:
        connection.close()
    return albums


def make_album_prefix(title):
    base = secure_filename(title).lower().replace("_", "-") or "album"
    return "-".join(part for part in base.split("-") if part)


def save_gallery_uploads(album_prefix):
    saved_files = []
    image_dir = Path(current_app.root_path) / "static" / "img"
    uploads = request.files.getlist("photos")
    for index, upload in enumerate(uploads, start=1):
        if not upload or not upload.filename:
            continue
        extension = upload.filename.rsplit(".", 1)[-1].lower() if "." in upload.filename else ""
        if extension not in ALLOWED_IMAGE_EXTENSIONS:
            flash("File type is not allowed.", "error")
            continue
        timestamp = utc_now().replace(":", "-").replace("+", "-")
        filename = f"gallery-{album_prefix}-{timestamp}-{index}-{secure_filename(upload.filename)}"
        upload.save(image_dir / filename)
        saved_files.append(filename)
    return saved_files


def category_image(category):
    if category["podium_image_filename"]:
        return category["podium_image_filename"]
    fallbacks = {
        "carabine 10m": "gallery-competitions-01.jpg",
        "pistolet 10m": "gallery-competitions-02.jpg",
        "carabine 50m": "gallery-competitions-03.jpg",
        "pistolet 25m 22lr": "gallery-competitions-04.jpg",
        "pistolet 25m percussion centrale": "gallery-competitions-05.jpg",
    }
    return fallbacks.get(category["title"].lower(), "gallery-competitions-01.jpg")


@bp.context_processor
def inject_global_data():
    with database() as connection:
        return {
            "settings": load_settings(connection),
            "navigation": load_navigation(connection),
            "image_url": image_url,
            "documents_for": documents_for,
        }


def documents_for(section):
    with database() as connection:
        rows = connection.execute(
            "SELECT * FROM documents WHERE section = ? ORDER BY display_order, id",
            (section,),
        ).fetchall()
    return rows


@bp.get("/")
def home():
    with database() as connection:
        featured = connection.execute(
            "SELECT * FROM news WHERE is_published = 1 AND is_featured = 1 ORDER BY published_at DESC LIMIT 1"
        ).fetchone()
        news_items = connection.execute(
            "SELECT * FROM news WHERE is_published = 1 ORDER BY published_at DESC LIMIT 6"
        ).fetchall()
        pages = connection.execute(
            "SELECT * FROM pages WHERE is_published = 1 ORDER BY position, title LIMIT 5"
        ).fetchall()
    return render_template("public/home.html", featured=featured, news_items=news_items, pages=pages)


@bp.get("/pages/<slug>")
def page_detail(slug):
    with database() as connection:
        page = connection.execute(
            "SELECT * FROM pages WHERE slug = ? AND is_published = 1",
            (slug,),
        ).fetchone()
        if page and slug == "competitions":
            events = connection.execute(
                "SELECT * FROM competition_events WHERE is_published = 1 ORDER BY updated_at DESC, id DESC"
            ).fetchall()
            return render_template("public/competitions.html", page=page, events=events, image_url=image_url)
        if page and slug == "le-club":
            members = connection.execute(
                "SELECT * FROM board_members WHERE is_active = 1 ORDER BY display_order, name"
            ).fetchall()
            leadership = [member for member in members if member["group_name"] == "Bureau"]
            board_members = [member for member in members if member["group_name"] != "Bureau"]
            return render_template(
                "public/page_le-club.html",
                page=page,
                leadership=leadership,
                board_members=board_members,
                image_url=image_url,
            )
    if page is None:
        return render_template("public/not_found.html"), 404
    template = f"public/page_{slug}.html" if slug in {"disciplines", "ecole-de-tir", "infos-pratiques"} else "public/page.html"
    return render_template(template, page=page)


@bp.get("/competitions/<int:event_id>")
def competition_event(event_id):
    with database() as connection:
        event = connection.execute(
            "SELECT * FROM competition_events WHERE id = ? AND is_published = 1",
            (event_id,),
        ).fetchone()
        if event is None:
            return render_template("public/not_found.html"), 404
        categories = connection.execute(
            "SELECT * FROM competition_categories WHERE event_id = ? ORDER BY display_order, title",
            (event_id,),
        ).fetchall()
        results = {}
        category_cards = []
        for category in categories:
            results[category["id"]] = connection.execute(
                "SELECT * FROM competition_results WHERE category_id = ? ORDER BY ranking, last_name, first_name",
                (category["id"],),
            ).fetchall()
            category_cards.append({"id": category["id"], "title": category["title"], "image": category_image(category)})
    return render_template(
        "public/competition_event.html",
        event=event,
        categories=categories,
        category_cards=category_cards,
        results=results,
        image_url=image_url,
        category_image=category_image,
    )


@bp.get("/actualites")
def news_list():
    with database() as connection:
        featured = connection.execute(
            "SELECT * FROM news WHERE is_published = 1 AND is_featured = 1 ORDER BY updated_at DESC LIMIT 1"
        ).fetchone()
        news_items = connection.execute(
            "SELECT * FROM news WHERE is_published = 1 ORDER BY published_at DESC"
        ).fetchall()
    return render_template("public/news_list.html", featured=featured, news_items=news_items)


@bp.get("/actualites/<int:news_id>")
def news_detail(news_id):
    with database() as connection:
        item = connection.execute(
            "SELECT * FROM news WHERE id = ? AND is_published = 1",
            (news_id,),
        ).fetchone()
    if item is None:
        return render_template("public/not_found.html"), 404
    return render_template("public/news_detail.html", item=item)


@bp.get("/contact")
def contact():
    return render_template("public/contact.html")


@bp.get("/bureau")
def board():
    return redirect(url_for("site.page_detail", slug="le-club"))


@bp.get("/phototheque")
def gallery():
    with database() as connection:
        all_albums = gallery_album_data(connection)
    per_page = 3
    page = max(request.args.get("page", 1, type=int), 1)
    total_pages = max((len(all_albums) + per_page - 1) // per_page, 1)
    page = min(page, total_pages)
    start = (page - 1) * per_page
    albums = all_albums[start:start + per_page]
    return render_template("public/gallery.html", albums=albums, current_page=page, total_pages=total_pages)


@bp.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        with database() as connection:
            user = connection.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["admin_user_id"] = user["id"]
            return redirect(request.args.get("next") or url_for("site.admin_dashboard"))
        flash("Invalid credentials.", "error")
    return render_template("admin/login.html")


@bp.post("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("site.home"))


@bp.get("/admin")
@admin_required
def admin_dashboard():
    from app.content import DOCUMENT_SECTIONS

    with database() as connection:
        news_items = connection.execute("SELECT * FROM news ORDER BY published_at DESC").fetchall()
        featured_news = connection.execute(
            "SELECT * FROM news WHERE is_featured = 1 ORDER BY published_at DESC LIMIT 1"
        ).fetchone()
        members = connection.execute(
            "SELECT * FROM board_members ORDER BY display_order, name"
        ).fetchall()
        events = connection.execute("SELECT * FROM competition_events ORDER BY updated_at DESC, id DESC").fetchall()
        document_rows = connection.execute(
            "SELECT section, COUNT(*) AS n FROM documents GROUP BY section"
        ).fetchall()
    document_counts = {row["section"]: row["n"] for row in document_rows}
    with database() as connection:
        albums = gallery_album_data(connection)
    return render_template(
        "admin/dashboard.html",
        news_items=news_items,
        featured_news=featured_news,
        members=members,
        events=events,
        albums=albums,
        document_sections=DOCUMENT_SECTIONS,
        document_counts=document_counts,
    )


@bp.route("/admin/phototheque", methods=["GET", "POST"])
@admin_required
def admin_gallery():
    with database() as connection:
        albums = gallery_album_data(connection)
    if request.method == "POST":
        album_prefix = request.form.get("album_prefix", "")
        if album_prefix not in {album["prefix"] for album in albums}:
            flash("Unknown album.", "error")
            return redirect(url_for("site.admin_gallery"))
        saved_files = save_gallery_uploads(album_prefix)
        flash(f"{len(saved_files)} photo(s) added.", "success")
        return redirect(url_for("site.admin_gallery", album=album_prefix))
    selected_prefix = request.args.get("album") or (albums[0]["prefix"] if albums else "")
    selected_album = next((album for album in albums if album["prefix"] == selected_prefix), albums[0] if albums else None)
    return render_template("admin/gallery_form.html", albums=albums, selected_album=selected_album, image_url=image_url)


@bp.post("/admin/phototheque/albums/new")
@admin_required
def admin_create_gallery_album():
    title = request.form.get("title", "").strip()
    date_label = request.form.get("date_label", "").strip()
    if not title:
        flash("Album title is required.", "error")
        return redirect(url_for("site.admin_gallery"))
    prefix = make_album_prefix(title)
    with database() as connection:
        existing_prefixes = {row["prefix"] for row in connection.execute("SELECT prefix FROM gallery_albums").fetchall()}
        candidate = prefix
        suffix = 2
        while candidate in existing_prefixes:
            candidate = f"{prefix}-{suffix}"
            suffix += 1
        max_order = connection.execute("SELECT COALESCE(MAX(display_order), 0) FROM gallery_albums").fetchone()[0]
        connection.execute(
            """
            INSERT INTO gallery_albums (title, date_label, prefix, display_order, is_active, updated_at)
            VALUES (?, ?, ?, ?, 1, ?)
            """,
            (title, date_label, candidate, max_order + 10, utc_now()),
        )
    flash("Album created.", "success")
    return redirect(url_for("site.admin_gallery", album=candidate))


@bp.post("/admin/phototheque/albums/delete")
@admin_required
def admin_delete_gallery_album():
    album_prefix = request.form.get("album_prefix", "")
    with database() as connection:
        album = connection.execute("SELECT * FROM gallery_albums WHERE prefix = ?", (album_prefix,)).fetchone()
        if album is None:
            flash("Unknown album.", "error")
            return redirect(url_for("site.admin_gallery"))
        for filename in local_gallery_files(album_prefix):
            image_path = Path(current_app.root_path) / "static" / "img" / filename
            if image_path.exists():
                image_path.unlink()
        connection.execute("DELETE FROM gallery_albums WHERE prefix = ?", (album_prefix,))
    flash("Album deleted.", "success")
    return redirect(url_for("site.admin_gallery"))


@bp.post("/admin/phototheque/delete")
@admin_required
def admin_delete_gallery_image():
    filename = request.form.get("filename", "")
    album_prefix = request.form.get("album_prefix", "")
    allowed_files = {image for album in gallery_album_data() for image in album["images"]}
    if filename not in allowed_files:
        flash("Unknown image.", "error")
        return redirect(url_for("site.admin_gallery", album=album_prefix))
    image_path = Path(current_app.root_path) / "static" / "img" / filename
    if image_path.exists():
        image_path.unlink()
        flash("Photo deleted.", "success")
    return redirect(url_for("site.admin_gallery", album=album_prefix))


@bp.route("/admin/ecole-de-tir", methods=["GET", "POST"])
@admin_required
def admin_school_settings():
    fields = ["school_schedule", "school_start_date", "school_end_date", "school_instructors"]
    with database() as connection:
        if request.method == "POST":
            for field in fields:
                connection.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (field, request.form.get(field, "").strip()),
                )
            flash("School settings updated.", "success")
            return redirect(url_for("site.admin_dashboard"))
        school_settings = load_settings(connection)
    return render_template("admin/school_form.html", school_settings=school_settings)


@bp.route("/admin/documents", methods=["GET", "POST"])
@admin_required
def admin_documents():
    from app.content import DOCUMENT_SECTIONS

    sections = DOCUMENT_SECTIONS
    selected = request.args.get("section") or sections[0][0]
    valid_keys = {key for key, _ in sections}
    if selected not in valid_keys:
        selected = sections[0][0]
    with database() as connection:
        if request.method == "POST":
            action = request.form.get("action", "")
            section = request.form.get("section", selected)
            if section not in valid_keys:
                section = selected
            now = utc_now()
            if action == "create":
                title = request.form.get("title", "").strip()
                url = request.form.get("url", "").strip()
                order = request.form.get("display_order", "100").strip() or "100"
                if title and url:
                    connection.execute(
                        "INSERT INTO documents (section, title, url, display_order, updated_at) VALUES (?, ?, ?, ?, ?)",
                        (section, title, url, int(order), now),
                    )
                    flash("Document added.", "success")
                else:
                    flash("Title and URL are required.", "error")
            elif action == "update":
                doc_id = int(request.form.get("document_id", "0"))
                title = request.form.get("title", "").strip()
                url = request.form.get("url", "").strip()
                order = request.form.get("display_order", "100").strip() or "100"
                if doc_id and title and url:
                    connection.execute(
                        "UPDATE documents SET title = ?, url = ?, display_order = ?, updated_at = ? WHERE id = ?",
                        (title, url, int(order), now, doc_id),
                    )
                    flash("Document updated.", "success")
            elif action == "delete":
                doc_id = int(request.form.get("document_id", "0"))
                if doc_id:
                    connection.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
                    flash("Document deleted.", "success")
            connection.commit()
            return redirect(url_for("site.admin_documents", section=section))
        documents = connection.execute(
            "SELECT * FROM documents WHERE section = ? ORDER BY display_order, id",
            (selected,),
        ).fetchall()
    return render_template(
        "admin/documents_form.html",
        sections=sections,
        selected=selected,
        documents=documents,
    )


@bp.route("/admin/accueil", methods=["GET", "POST"])
@admin_required
def admin_home_settings():
    fields = ["home_hero_position", "home_hero_fit"]
    with database() as connection:
        home_settings = load_settings(connection)
        news_items = connection.execute("SELECT * FROM news ORDER BY published_at DESC").fetchall()
        if request.method == "POST":
            image_filename = save_upload("home_hero_image", ALLOWED_IMAGE_EXTENSIONS)
            if image_filename:
                connection.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    ("home_hero_image_filename", image_filename),
                )
            emblem_filename = save_upload("page_hero_emblem_image", ALLOWED_IMAGE_EXTENSIONS)
            if emblem_filename:
                connection.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    ("page_hero_emblem_filename", emblem_filename),
                )
            featured_news_id = request.form.get("featured_news_id", "")
            connection.execute("UPDATE news SET is_featured = 0")
            if featured_news_id:
                connection.execute("UPDATE news SET is_featured = 1 WHERE id = ?", (featured_news_id,))
            for field in fields:
                connection.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (field, request.form.get(field, "").strip()),
                )
            flash("Home page settings updated.", "success")
            return redirect(url_for("site.admin_dashboard"))
    return render_template("admin/home_form.html", home_settings=home_settings, news_items=news_items, image_url=image_url)


@bp.route("/admin/bureau/new", methods=["GET", "POST"])
@admin_required
def admin_create_member():
    if request.method == "POST":
        photo_filename = save_upload("photo", ALLOWED_IMAGE_EXTENSIONS) or ""
        with database() as connection:
            connection.execute(
                """
                INSERT INTO board_members (name, role, group_name, email, phone, photo_filename, display_order, is_active, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    request.form.get("name", "").strip(),
                    request.form.get("role", "").strip(),
                    request.form.get("group_name", "Conseil d'administration").strip(),
                    request.form.get("email", "").strip(),
                    request.form.get("phone", "").strip(),
                    photo_filename,
                    int(request.form.get("display_order", 100) or 100),
                    1 if request.form.get("is_active") else 0,
                    utc_now(),
                ),
            )
        flash("Member created.", "success")
        return redirect(url_for("site.admin_dashboard"))
    return render_template("admin/member_form.html", member=None, image_url=image_url)


@bp.route("/admin/bureau/<int:member_id>", methods=["GET", "POST"])
@admin_required
def admin_edit_member(member_id):
    with database() as connection:
        member = connection.execute("SELECT * FROM board_members WHERE id = ?", (member_id,)).fetchone()
        if member is None:
            return render_template("public/not_found.html"), 404
        if request.method == "POST":
            photo_filename = save_upload("photo", ALLOWED_IMAGE_EXTENSIONS) or member["photo_filename"]
            connection.execute(
                """
                UPDATE board_members
                SET name = ?, role = ?, group_name = ?, email = ?, phone = ?, photo_filename = ?, display_order = ?, is_active = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    request.form.get("name", "").strip(),
                    request.form.get("role", "").strip(),
                    request.form.get("group_name", "Conseil d'administration").strip(),
                    request.form.get("email", "").strip(),
                    request.form.get("phone", "").strip(),
                    photo_filename,
                    int(request.form.get("display_order", member["display_order"]) or member["display_order"]),
                    1 if request.form.get("is_active") else 0,
                    utc_now(),
                    member_id,
                ),
            )
            flash("Member updated.", "success")
            return redirect(url_for("site.admin_dashboard"))
    return render_template("admin/member_form.html", member=member, image_url=image_url)


@bp.route("/admin/competitions/new", methods=["GET", "POST"])
@admin_required
def admin_create_event():
    if request.method == "POST":
        document_filename = save_upload("document", ALLOWED_DOCUMENT_EXTENSIONS) or ""
        image_filename = save_upload("image", ALLOWED_IMAGE_EXTENSIONS) or ""
        with database() as connection:
            connection.execute(
                """
                INSERT INTO competition_events (title, description, document_filename, image_filename, is_published, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    request.form.get("title", "").strip(),
                    request.form.get("description", "").strip(),
                    document_filename,
                    image_filename,
                    1 if request.form.get("is_published") else 0,
                    utc_now(),
                ),
            )
        flash("Event created.", "success")
        return redirect(url_for("site.admin_dashboard"))
    return render_template("admin/event_form.html", event=None, categories=[], results={}, image_url=image_url)


@bp.route("/admin/competitions/<int:event_id>", methods=["GET", "POST"])
@admin_required
def admin_edit_event(event_id):
    with database() as connection:
        event = connection.execute("SELECT * FROM competition_events WHERE id = ?", (event_id,)).fetchone()
        if event is None:
            return render_template("public/not_found.html"), 404
        if request.method == "POST":
            document_filename = save_upload("document", ALLOWED_DOCUMENT_EXTENSIONS) or event["document_filename"]
            image_filename = save_upload("image", ALLOWED_IMAGE_EXTENSIONS) or event["image_filename"]
            connection.execute(
                """
                UPDATE competition_events
                SET title = ?, description = ?, document_filename = ?, image_filename = ?, is_published = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    request.form.get("title", "").strip(),
                    request.form.get("description", "").strip(),
                    document_filename,
                    image_filename,
                    1 if request.form.get("is_published") else 0,
                    utc_now(),
                    event_id,
                ),
            )
            flash("Event updated.", "success")
            return redirect(url_for("site.admin_edit_event", event_id=event_id))
        categories = connection.execute(
            "SELECT * FROM competition_categories WHERE event_id = ? ORDER BY display_order, title",
            (event_id,),
        ).fetchall()
        results = {
            category["id"]: connection.execute(
                "SELECT * FROM competition_results WHERE category_id = ? ORDER BY ranking, last_name, first_name",
                (category["id"],),
            ).fetchall()
            for category in categories
        }
    return render_template("admin/event_form.html", event=event, categories=categories, results=results, image_url=image_url)


@bp.route("/admin/competitions/<int:event_id>/categories/new", methods=["GET", "POST"])
@admin_required
def admin_create_category(event_id):
    if request.method == "POST":
        podium_image_filename = save_upload("podium_image", ALLOWED_IMAGE_EXTENSIONS) or ""
        with database() as connection:
            connection.execute(
                """
                INSERT INTO competition_categories (event_id, title, description, podium_image_filename, display_order, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (event_id, request.form.get("title", "").strip(), request.form.get("description", "").strip(), podium_image_filename, int(request.form.get("display_order", 100) or 100), utc_now()),
            )
        flash("Category created.", "success")
        return redirect(url_for("site.admin_edit_event", event_id=event_id))
    return render_template("admin/category_form.html", category=None, event_id=event_id, image_url=image_url)


@bp.route("/admin/categories/<int:category_id>", methods=["GET", "POST"])
@admin_required
def admin_edit_category(category_id):
    with database() as connection:
        category = connection.execute("SELECT * FROM competition_categories WHERE id = ?", (category_id,)).fetchone()
        if category is None:
            return render_template("public/not_found.html"), 404
        if request.method == "POST":
            podium_image_filename = save_upload("podium_image", ALLOWED_IMAGE_EXTENSIONS) or category["podium_image_filename"]
            connection.execute(
                """
                UPDATE competition_categories
                SET title = ?, description = ?, podium_image_filename = ?, display_order = ?, updated_at = ?
                WHERE id = ?
                """,
                (request.form.get("title", "").strip(), request.form.get("description", "").strip(), podium_image_filename, int(request.form.get("display_order", category["display_order"]) or category["display_order"]), utc_now(), category_id),
            )
            flash("Category updated.", "success")
            return redirect(url_for("site.admin_edit_event", event_id=category["event_id"]))
    return render_template("admin/category_form.html", category=category, event_id=category["event_id"], image_url=image_url)


@bp.route("/admin/categories/<int:category_id>/results/new", methods=["GET", "POST"])
@admin_required
def admin_create_result(category_id):
    with database() as connection:
        category = connection.execute("SELECT * FROM competition_categories WHERE id = ?", (category_id,)).fetchone()
        if category is None:
            return render_template("public/not_found.html"), 404
        if request.method == "POST":
            connection.execute(
                """
                INSERT INTO competition_results (category_id, first_name, last_name, points, ranking, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (category_id, request.form.get("first_name", "").strip(), request.form.get("last_name", "").strip(), request.form.get("points", "").strip(), int(request.form.get("ranking", 0) or 0), utc_now()),
            )
            flash("Result created.", "success")
            return redirect(url_for("site.admin_edit_event", event_id=category["event_id"]))
    return render_template("admin/result_form.html", result=None, category=category)


@bp.route("/admin/news/new", methods=["GET", "POST"])
@admin_required
def admin_create_news():
    if request.method == "POST":
        image_filename = save_upload("image", ALLOWED_IMAGE_EXTENSIONS)
        document_filename = save_upload("document", ALLOWED_DOCUMENT_EXTENSIONS)
        now = utc_now()
        is_featured = 1 if request.form.get("is_featured") else 0
        with database() as connection:
            if is_featured:
                connection.execute("UPDATE news SET is_featured = 0")
            connection.execute(
                """
                INSERT INTO news (title, body, category, image_filename, document_filename, is_featured, is_published, published_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    request.form.get("title", "").strip(),
                    request.form.get("body", "").strip(),
                    request.form.get("category", "Club").strip(),
                    image_filename,
                    document_filename,
                    is_featured,
                    1 if request.form.get("is_published") else 0,
                    now,
                    now,
                ),
            )
        flash("News item created.", "success")
        return redirect(url_for("site.admin_dashboard"))
    return render_template("admin/news_form.html", item=None)


@bp.route("/admin/news/<int:news_id>", methods=["GET", "POST"])
@admin_required
def admin_edit_news(news_id):
    with database() as connection:
        item = connection.execute("SELECT * FROM news WHERE id = ?", (news_id,)).fetchone()
        if item is None:
            return render_template("public/not_found.html"), 404
        if request.method == "POST":
            image_filename = save_upload("image", ALLOWED_IMAGE_EXTENSIONS) or item["image_filename"]
            document_filename = save_upload("document", ALLOWED_DOCUMENT_EXTENSIONS) or item["document_filename"]
            is_featured = 1 if request.form.get("is_featured") else 0
            if is_featured:
                connection.execute("UPDATE news SET is_featured = 0 WHERE id != ?", (news_id,))
            connection.execute(
                """
                UPDATE news
                SET title = ?, body = ?, category = ?, image_filename = ?, document_filename = ?,
                    is_featured = ?, is_published = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    request.form.get("title", "").strip(),
                    request.form.get("body", "").strip(),
                    request.form.get("category", "Club").strip(),
                    image_filename,
                    document_filename,
                    is_featured,
                    1 if request.form.get("is_published") else 0,
                    utc_now(),
                    news_id,
                ),
            )
            flash("News item updated.", "success")
            return redirect(url_for("site.admin_dashboard"))
    return render_template("admin/news_form.html", item=item)
