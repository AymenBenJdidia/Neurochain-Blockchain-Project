from flask import Flask, render_template, redirect, url_for, flash
from config import Config
from extensions import db, login_manager, migrate

# Initialize Flask app
app = Flask(__name__)
app.config.from_object(Config)

# Initialize extensions with app
db.init_app(app)
migrate.init_app(app, db)
login_manager.init_app(app)
login_manager.login_view = 'auth.login'

# Import models first to ensure db is initialized before routes import them
from models import user

# Import routes after models are loaded
from routes import auth, patient, doctor

# Register blueprints 
app.register_blueprint(auth.bp)
app.register_blueprint(patient.bp)
app.register_blueprint(doctor.bp)

from routes.test import bp as test_bp
app.register_blueprint(test_bp)

@app.route('/')
def index():
    return redirect(url_for('auth.login'))

@login_manager.user_loader
def load_user(user_id):
    from models.user import User
    return User.query.get(int(user_id))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True, host='0.0.0.0', port=5000)