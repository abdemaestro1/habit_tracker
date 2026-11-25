"""ActionLog - a local-first personal behaviour analytics application.

Run with:  python app.py
Then open: http://127.0.0.1:5000/
"""

import os

from flask import Flask, jsonify, render_template

from config import Config


def create_app(database_uri=None, testing=False):
    """Application factory (also used by the test suite)."""
    app = Flask(__name__)
    app.config.from_object(Config)
    if database_uri is not None:
        app.config["DATABASE_URI"] = database_uri
    if testing:
        app.config["TESTING"] = True

    from models import init_db

    init_db(app.config["DATABASE_URI"])

    from routes.analytics import analytics_bp
    from routes.dashboard import dashboard_bp
    from routes.habits import habits_bp
    from routes.reports import reports_bp
    from routes.settings import settings_bp
    from routes.tracker import tracker_bp

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(tracker_bp)
    app.register_blueprint(habits_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(settings_bp)

    @app.teardown_appcontext
    def shutdown_session(exception=None):
        from models import db_session

        db_session.remove()

    @app.context_processor
    def inject_globals():
        """Flags used by the base template (demo badge, navigation)."""
        from models import db_session
        from models.habit import Habit
        from models.habit_record import HabitRecord

        try:
            demo = (
                db_session.query(Habit).filter_by(is_demo=True).first() is not None
                or db_session.query(HabitRecord).filter_by(is_demo=True).first()
                is not None
            )
        except Exception:  # pragma: no cover - defensive
            demo = False
        return {"has_demo_data": demo}

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", code=404, message="Page not found."), 404

    @app.errorhandler(400)
    def bad_request(error):
        description = getattr(error, "description", "Bad request.")
        if app.config.get("TESTING"):
            raise error
        return jsonify({"errors": [description]}), 400

    @app.errorhandler(500)
    def server_error(_error):
        if app.config.get("TESTING"):
            raise _error
        return (
            render_template(
                "error.html", code=500, message="Something went wrong on the server."
            ),
            500,
        )

    return app


# The module-level app lets `flask run` and `python app.py` find the app.
# Test runs set ACTIONLOG_TESTING=1 (see tests/conftest.py) so importing this
# module never creates or opens the real database file.
app = None if os.environ.get("ACTIONLOG_TESTING") == "1" else create_app()


if __name__ == "__main__":
    if app is None:  # ACTIONLOG_TESTING was set in this shell
        app = create_app()
    app.run(host="127.0.0.1", port=5000, debug=True)
