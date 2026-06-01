"""Flask app factory."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from flask import Flask

logger = logging.getLogger(__name__)


def create_app(db, event_loop: asyncio.AbstractEventLoop, config: Any = None) -> Flask:
    """
    Factory function.
    db          — instancia de Database ya conectada
    event_loop  — event loop asyncio donde corre el gateway
    """
    app = Flask(
        __name__,
        template_folder="../web/templates",
        static_folder="../web/static",
    )

    if config:
        app.config.from_object(config)

    app.config["DB"] = db
    app.config["EVENT_LOOP"] = event_loop
    app.config.setdefault("SECRET_KEY", "lorawan-fime-2026-change-in-prod")

    from .routes import bp
    app.register_blueprint(bp)

    return app
