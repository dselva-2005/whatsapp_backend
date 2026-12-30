from flask import Flask
from app.config import Config
from pathlib import Path
from app.handlers.webhook import webhook_bp
from app.handlers.admin import admin_bp
from app.db import init_db
from app.handlers.qr import qr_bp


PROJECT_ROOT = Path(__file__).resolve().parent.parent

def create_app():
    app = Flask(
        __name__,
        static_folder=str(PROJECT_ROOT / "static"),
        static_url_path="/static"
    )
    app.config.from_object(Config)
    
    print("DATABASE INITIALIZATION STARTING")
    init_db()
    print("DATABASE INITIALIZATION COMPLETED")

    app.register_blueprint(webhook_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(qr_bp)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)
