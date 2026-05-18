import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask

from app.database import init_database
from app.routes import bp


def create_app():
    load_dotenv()
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "local-dev-secret-change-me")
    app.config["DATABASE_PATH"] = Path(app.root_path).parent / "data" / "site.db"
    app.config["UPLOAD_FOLDER"] = Path(app.root_path) / "static" / "uploads"
    app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

    app.config["UPLOAD_FOLDER"].mkdir(parents=True, exist_ok=True)
    init_database(app.config["DATABASE_PATH"])
    app.register_blueprint(bp)
    return app
