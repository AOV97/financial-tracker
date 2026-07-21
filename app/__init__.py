import os
from flask import Flask
from .db import init_db

CATEGORIES = [
    "Groceries", "Gas", "Restaurants", "Entertainment",
    "Bills", "Shopping", "Health", "Loans", "Misc"
]


def create_app():
    app = Flask(__name__, template_folder='../templates', static_folder='../static')
    app.secret_key = 'financial-tracker-local'

    # Ensure data directory exists
    data_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data')
    os.makedirs(data_dir, exist_ok=True)
    app.config['DB_PATH'] = os.path.join(data_dir, 'tracker.db')

    # Make categories available to all templates
    app.jinja_env.globals['CATEGORIES'] = CATEGORIES

    with app.app_context():
        init_db(app.config['DB_PATH'])

    from .routes import bp
    app.register_blueprint(bp)

    return app
