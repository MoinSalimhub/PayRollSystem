from flask import Blueprint, render_template, redirect, url_for, flash, request, session
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.urls import url_parse
from datetime import datetime
import json

from app import db
from app.models import User, AuditLog
from app.forms import LoginForm, RegistrationForm
from app.decorators import role_required

bp = Blueprint('auth', __name__)

def log_audit(action, entity_type=None, entity_id=None, details=None):
    """Helper function to log audit trail"""
    if current_user.is_authenticated:
        audit = AuditLog(
            user_id=current_user.id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=json.dumps(details) if details else None,
            ip_address=request.remote_addr,
            user_agent=request.user_agent.string
        )
        db.session.add(audit)
        db.session.commit()

@bp.route('/login', methods=['GET', 'POST'])
def login():
    """User login"""
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))
    
    form = LoginForm()
    
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        
        if user is None or not user.check_password(form.password.data):
            flash('Invalid username or password', 'danger')
            log_audit('login_failed', details={'username': form.username.data})
            return redirect(url_for('auth.login'))
        
        if not user.is_active:
            flash('Account is deactivated. Please contact administrator.', 'warning')
            return redirect(url_for('auth.login'))
        
        login_user(user, remember=form.remember_me.data)
        user.last_login = datetime.utcnow()
        db.session.commit()
        
        # Log successful login
        log_audit('login_success')
        
        flash(f'Welcome back, {user.username}!', 'success')
        
        next_page = request.args.get('next')
        if not next_page or url_parse(next_page).netloc != '':
            next_page = url_for('main.dashboard')
        
        return redirect(next_page)
    
    return render_template('auth/login.html', title='Sign In', form=form)

@bp.route('/logout')
@login_required
def logout():
    """User logout"""
    log_audit('logout')
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('auth.login'))

@bp.route('/register', methods=['GET', 'POST'])
@login_required
@role_required(['admin'])
def register():
    """Register new user (admin only)"""
    form = RegistrationForm()
    
    if form.validate_on_submit():
        user = User(
            username=form.username.data,
            email=form.email.data,
            role=form.role.data
        )
        user.set_password(form.password.data)
        
        db.session.add(user)
        db.session.commit()
        
        log_audit('user_registered', 'user', user.id, {'role': form.role.data})
        flash(f'User {form.username.data} has been registered successfully!', 'success')
        return redirect(url_for('auth.register'))
    
    return render_template('auth/register.html', title='Register New User', form=form)

@bp.route('/profile')
@login_required
def profile():
    """User profile page"""
    return render_template('auth/profile.html', title='My Profile')

@bp.route('/change-password', methods=['GET', 'POST'])
@login_required
def change_password():
    """Change password"""
    from app.forms import ChangePasswordForm
    
    form = ChangePasswordForm()
    
    if form.validate_on_submit():
        if not current_user.check_password(form.current_password.data):
            flash('Current password is incorrect.', 'danger')
            return redirect(url_for('auth.change_password'))
        
        current_user.set_password(form.new_password.data)
        db.session.commit()
        
        log_audit('password_changed')
        flash('Your password has been updated!', 'success')
        return redirect(url_for('main.dashboard'))
    
    return render_template('auth/change_password.html', title='Change Password', form=form)

@bp.route('/users')
@login_required
@role_required(['admin'])
def user_list():
    """List all users (admin only)"""
    users = User.query.order_by(User.username).all()
    return render_template('auth/user_list.html', title='User Management', users=users)

@bp.route('/users/<int:user_id>/toggle', methods=['POST'])
@login_required
@role_required(['admin'])
def toggle_user(user_id):
    """Toggle user active status (admin only)"""
    user = User.query.get_or_404(user_id)
    
    if user.id == current_user.id:
        flash('You cannot deactivate your own account.', 'warning')
        return redirect(url_for('auth.user_list'))
    
    user.is_active = not user.is_active
    db.session.commit()
    
    status = 'activated' if user.is_active else 'deactivated'
    log_audit('user_status_changed', 'user', user.id, {'new_status': status})
    flash(f'User {user.username} has been {status}.', 'success')
    
    return redirect(url_for('auth.user_list'))

@bp.route('/users/<int:user_id>/delete', methods=['POST'])
@login_required
@role_required(['admin'])
def delete_user(user_id):
    """Delete user (admin only)"""
    user = User.query.get_or_404(user_id)
    
    if user.id == current_user.id:
        flash('You cannot delete your own account.', 'warning')
        return redirect(url_for('auth.user_list'))
    
    username = user.username
    db.session.delete(user)
    db.session.commit()
    
    log_audit('user_deleted', 'user', user_id, {'username': username})
    flash(f'User {username} has been deleted.', 'success')
    
    return redirect(url_for('auth.user_list'))

@bp.before_request
def before_request():
    """Update last seen timestamp for active users"""
    if current_user.is_authenticated:
        # Store user role in session for easy access in templates
        session['user_role'] = current_user.role