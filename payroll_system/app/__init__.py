from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_migrate import Migrate
from config import Config

db = SQLAlchemy()
login_manager = LoginManager()
migrate = Migrate()

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    
    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)
    
    # Configure login manager
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please log in to access this page.'
    login_manager.login_message_category = 'info'
    
    # Register blueprints
    from app.auth import bp as auth_bp
    app.register_blueprint(auth_bp, url_prefix='/auth')
    
    from app.routes import bp as main_bp
    app.register_blueprint(main_bp)
    
    from app.api.payroll import bp as api_payroll_bp
    app.register_blueprint(api_payroll_bp, url_prefix='/api/payroll')
    
    from app.api.employees import bp as api_employees_bp
    app.register_blueprint(api_employees_bp, url_prefix='/api/employees')
    
    from app.api.reports import bp as api_reports_bp
    app.register_blueprint(api_reports_bp, url_prefix='/api/reports')
    
    from app.api.attendance import bp as api_attendance_bp
    app.register_blueprint(api_attendance_bp, url_prefix='/api/attendance')
    
    from app.api.tax import bp as api_tax_bp
    app.register_blueprint(api_tax_bp, url_prefix='/api/tax')
    
    return app