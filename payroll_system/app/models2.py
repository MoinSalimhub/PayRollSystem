from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from sqlalchemy.dialects.postgresql import JSON
import json
from app import db, login_manager

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, index=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256))
    role = db.Column(db.String(20), nullable=False, default='employee')  # admin, payroll_manager, employee
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    
    # Relationships
    employee = db.relationship('Employee', backref='user', uselist=False, lazy=True)
    audit_logs = db.relationship('AuditLog', backref='user', lazy='dynamic')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def is_admin(self):
        return self.role == 'admin'
    
    def is_payroll_manager(self):
        return self.role in ['admin', 'payroll_manager']
    
    def is_employee(self):
        return self.role == 'employee'
    
    def __repr__(self):
        return f'<User {self.username}>'

class Department(db.Model):
    __tablename__ = 'departments'
    
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    cost_center = db.Column(db.String(50))
    location = db.Column(db.String(100))
    manager_id = db.Column(db.Integer, db.ForeignKey('employees.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    employees = db.relationship('Employee', backref='department', lazy='dynamic')
    
    def to_dict(self):
        return {
            'id': self.id,
            'code': self.code,
            'name': self.name,
            'cost_center': self.cost_center,
            'location': self.location,
            'employee_count': self.employees.filter_by(is_active=True).count()
        }
    
    def __repr__(self):
        return f'<Department {self.code}>'

class Employee(db.Model):
    __tablename__ = 'employees'
    __table_args__ = (
        db.Index('idx_emp_code', 'emp_code'),
        db.Index('idx_department', 'department_id'),
        db.Index('idx_user', 'user_id'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    emp_code = db.Column(db.String(20), unique=True, nullable=False)
    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    hire_date = db.Column(db.Date, nullable=False)
    termination_date = db.Column(db.Date)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'))
    salary_structure = db.Column(db.String(20), nullable=False)  # hourly, monthly, contractor
    base_salary = db.Column(db.Float, nullable=False)  # Monthly salary or hourly rate
    bank_account = db.Column(db.String(50))
    bank_name = db.Column(db.String(100))
    tax_id = db.Column(db.String(20))
    is_active = db.Column(db.Boolean, default=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # JSON field for additional configurations
    salary_components = db.Column(db.Text, default='[]')  # JSON array of component IDs and amounts
    tax_allowances = db.Column(db.Integer, default=1)
    
    # Relationships
    attendance_records = db.relationship('AttendanceRecord', backref='employee', lazy='dynamic', cascade='all, delete-orphan')
    payroll_transactions = db.relationship('PayrollTransaction', backref='employee', lazy='dynamic', cascade='all, delete-orphan')
    managed_department = db.relationship('Department', backref='manager', uselist=False, foreign_keys='Department.manager_id')
    
    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"
    
    @property
    def formatted_salary(self):
        if self.salary_structure == 'hourly':
            return f"${self.base_salary:.2f}/hr"
        else:
            return f"${self.base_salary:,.2f}/month"
    
    def get_salary_components_list(self):
        return json.loads(self.salary_components) if self.salary_components else []
    
    def set_salary_components(self, components):
        self.salary_components = json.dumps(components)
    
    def to_dict(self):
        return {
            'id': self.id,
            'emp_code': self.emp_code,
            'first_name': self.first_name,
            'last_name': self.last_name,
            'full_name': self.full_name,
            'email': self.email,
            'phone': self.phone,
            'hire_date': self.hire_date.isoformat() if self.hire_date else None,
            'termination_date': self.termination_date.isoformat() if self.termination_date else None,
            'department_id': self.department_id,
            'department': self.department.name if self.department else None,
            'salary_structure': self.salary_structure,
            'base_salary': self.base_salary,
            'formatted_salary': self.formatted_salary,
            'bank_account': self.bank_account,
            'tax_id': self.tax_id,
            'is_active': self.is_active,
            'salary_components': self.get_salary_components_list(),
            'tax_allowances': self.tax_allowances
        }
    
    def __repr__(self):
        return f'<Employee {self.emp_code} - {self.full_name}>'

class PayrollPeriod(db.Model):
    __tablename__ = 'payroll_periods'
    __table_args__ = (
        db.Index('idx_period_dates', 'start_date', 'end_date'),
        db.UniqueConstraint('period_name', 'start_date', name='uq_period_name_start'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    period_name = db.Column(db.String(50), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), default='draft')  # draft, processing, processed, paid
    payment_date = db.Column(db.Date)
    processed_at = db.Column(db.DateTime)
    processed_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    total_amount = db.Column(db.Float, default=0.0)
    employee_count = db.Column(db.Integer, default=0)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    payroll_transactions = db.relationship('PayrollTransaction', backref='payroll_period', lazy='dynamic', cascade='all, delete-orphan')
    processor = db.relationship('User', foreign_keys=[processed_by])
    
    def is_locked(self):
        return self.status in ['processed', 'paid']
    
    @property
    def duration_days(self):
        return (self.end_date - self.start_date).days + 1
    
    def to_dict(self):
        return {
            'id': self.id,
            'period_name': self.period_name,
            'start_date': self.start_date.isoformat(),
            'end_date': self.end_date.isoformat(),
            'status': self.status,
            'payment_date': self.payment_date.isoformat() if self.payment_date else None,
            'processed_at': self.processed_at.isoformat() if self.processed_at else None,
            'total_amount': self.total_amount,
            'employee_count': self.employee_count,
            'duration_days': self.duration_days
        }
    
    def __repr__(self):
        return f'<PayrollPeriod {self.period_name}>'

class AttendanceRecord(db.Model):
    __tablename__ = 'attendance_records'
    __table_args__ = (
        db.Index('idx_attendance_employee_date', 'employee_id', 'date'),
        db.UniqueConstraint('employee_id', 'date', name='uq_employee_date'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    hours_worked = db.Column(db.Float, default=0.0)
    overtime_hours = db.Column(db.Float, default=0.0)
    leave_type = db.Column(db.String(20))  # sick, vacation, personal, unpaid, holiday
    leave_hours = db.Column(db.Float, default=0.0)
    check_in = db.Column(db.Time)
    check_out = db.Column(db.Time)
    remarks = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def get_effective_hours(self):
        """Calculate effective working hours considering leaves"""
        if self.leave_type == 'unpaid':
            return max(0, self.hours_worked - self.leave_hours)
        return self.hours_worked
    
    @property
    def day_of_week(self):
        return self.date.strftime('%A')
    
    @property
    def is_weekend(self):
        return self.date.weekday() >= 5  # 5 = Saturday, 6 = Sunday
    
    def to_dict(self):
        return {
            'id': self.id,
            'employee_id': self.employee_id,
            'date': self.date.isoformat(),
            'day_of_week': self.day_of_week,
            'hours_worked': self.hours_worked,
            'overtime_hours': self.overtime_hours,
            'leave_type': self.leave_type,
            'leave_hours': self.leave_hours,
            'effective_hours': self.get_effective_hours(),
            'check_in': self.check_in.isoformat() if self.check_in else None,
            'check_out': self.check_out.isoformat() if self.check_out else None,
            'remarks': self.remarks,
            'is_weekend': self.is_weekend
        }
    
    def __repr__(self):
        return f'<AttendanceRecord {self.employee_id} - {self.date}>'

class SalaryComponent(db.Model):
    __tablename__ = 'salary_components'
    
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    component_type = db.Column(db.String(20), nullable=False)  # earning, deduction
    calculation_type = db.Column(db.String(20))  # fixed, percentage, variable
    default_amount = db.Column(db.Float, default=0.0)
    is_taxable = db.Column(db.Boolean, default=False)
    is_statutory = db.Column(db.Boolean, default=False)  # e.g., social security, medicare
    applies_to = db.Column(db.String(20), default='all')  # all, hourly, monthly
    priority = db.Column(db.Integer, default=0)  # Order of calculation
    is_active = db.Column(db.Boolean, default=True)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    payroll_transactions = db.relationship('PayrollTransaction', backref='salary_component', lazy='dynamic', cascade='all, delete-orphan')
    
    def to_dict(self):
        return {
            'id': self.id,
            'code': self.code,
            'name': self.name,
            'component_type': self.component_type,
            'calculation_type': self.calculation_type,
            'default_amount': self.default_amount,
            'is_taxable': self.is_taxable,
            'is_statutory': self.is_statutory,
            'applies_to': self.applies_to,
            'priority': self.priority,
            'is_active': self.is_active,
            'description': self.description
        }
    
    def __repr__(self):
        return f'<SalaryComponent {self.code}>'

class PayrollTransaction(db.Model):
    __tablename__ = 'payroll_transactions'
    __table_args__ = (
        db.Index('idx_payroll_employee_period', 'employee_id', 'period_id'),
        db.Index('idx_payroll_period_component', 'period_id', 'component_id'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=False)
    period_id = db.Column(db.Integer, db.ForeignKey('payroll_periods.id'), nullable=False)
    component_id = db.Column(db.Integer, db.ForeignKey('salary_components.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    calculation_details = db.Column(db.Text)  # JSON with calculation breakdown
    is_adjustment = db.Column(db.Boolean, default=False)
    adjustment_reason = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        details = json.loads(self.calculation_details) if self.calculation_details else {}
        return {
            'id': self.id,
            'employee_id': self.employee_id,
            'period_id': self.period_id,
            'component_id': self.component_id,
            'component': {
                'code': self.salary_component.code,
                'name': self.salary_component.name,
                'type': self.salary_component.component_type
            },
            'amount': self.amount,
            'calculation_details': details,
            'is_adjustment': self.is_adjustment,
            'adjustment_reason': self.adjustment_reason,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
    
    def __repr__(self):
        return f'<PayrollTransaction {self.employee_id} - {self.component_id} - ${self.amount}>'

class TaxConfig(db.Model):
    __tablename__ = 'tax_config'
    __table_args__ = (
        db.UniqueConstraint('jurisdiction', 'year', 'filing_status', name='uq_tax_config'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    jurisdiction = db.Column(db.String(50), nullable=False)  # e.g., 'US-Federal', 'CA-State'
    year = db.Column(db.Integer, nullable=False)
    filing_status = db.Column(db.String(20), default='single')  # single, married, head_of_household
    tax_brackets = db.Column(db.Text, nullable=False)  # JSON array of brackets
    standard_deduction = db.Column(db.Float, default=0.0)
    personal_exemption = db.Column(db.Float, default=0.0)
    additional_config = db.Column(db.Text)  # JSON for additional tax rules
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def get_brackets(self):
        return json.loads(self.tax_brackets) if self.tax_brackets else []
    
    def set_brackets(self, brackets):
        self.tax_brackets = json.dumps(brackets)
    
    def get_additional_config(self):
        return json.loads(self.additional_config) if self.additional_config else {}
    
    def set_additional_config(self, config):
        self.additional_config = json.dumps(config)
    
    def to_dict(self):
        return {
            'id': self.id,
            'jurisdiction': self.jurisdiction,
            'year': self.year,
            'filing_status': self.filing_status,
            'tax_brackets': self.get_brackets(),
            'standard_deduction': self.standard_deduction,
            'personal_exemption': self.personal_exemption,
            'additional_config': self.get_additional_config()
        }
    
    def __repr__(self):
        return f'<TaxConfig {self.jurisdiction} {self.year}>'

class AuditLog(db.Model):
    __tablename__ = 'audit_logs'
    __table_args__ = (
        db.Index('idx_audit_user', 'user_id'),
        db.Index('idx_audit_entity', 'entity_type', 'entity_id'),
        db.Index('idx_audit_date', 'created_at'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    action = db.Column(db.String(50), nullable=False)  # login, logout, create, update, delete
    entity_type = db.Column(db.String(50))  # user, employee, payroll, etc.
    entity_id = db.Column(db.Integer)
    old_values = db.Column(db.Text)  # JSON of old values
    new_values = db.Column(db.Text)  # JSON of new values
    details = db.Column(db.Text)
    ip_address = db.Column(db.String(45))
    user_agent = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'username': self.user.username if self.user else None,
            'action': self.action,
            'entity_type': self.entity_type,
            'entity_id': self.entity_id,
            'old_values': json.loads(self.old_values) if self.old_values else {},
            'new_values': json.loads(self.new_values) if self.new_values else {},
            'details': self.details,
            'ip_address': self.ip_address,
            'user_agent': self.user_agent,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
    
    def __repr__(self):
        return f'<AuditLog {self.action} by {self.user_id}>'

class LeaveBalance(db.Model):
    __tablename__ = 'leave_balances'
    __table_args__ = (
        db.UniqueConstraint('employee_id', 'year', 'leave_type', name='uq_leave_balance'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=False)
    year = db.Column(db.Integer, nullable=False)
    leave_type = db.Column(db.String(20), nullable=False)  # vacation, sick, personal
    total_allotted = db.Column(db.Float, default=0.0)  # in hours or days
    used = db.Column(db.Float, default=0.0)
    carried_over = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    employee = db.relationship('Employee', backref='leave_balances')
    
    @property
    def balance(self):
        return self.total_allotted + self.carried_over - self.used
    
    @property
    def utilization_percentage(self):
        if self.total_allotted + self.carried_over > 0:
            return (self.used / (self.total_allotted + self.carried_over)) * 100
        return 0
    
    def to_dict(self):
        return {
            'id': self.id,
            'employee_id': self.employee_id,
            'year': self.year,
            'leave_type': self.leave_type,
            'total_allotted': self.total_allotted,
            'used': self.used,
            'carried_over': self.carried_over,
            'balance': self.balance,
            'utilization_percentage': self.utilization_percentage
        }
    
    def __repr__(self):
        return f'<LeaveBalance {self.employee_id} - {self.leave_type} {self.year}>'

class Document(db.Model):
    __tablename__ = 'documents'
    
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=False)
    document_type = db.Column(db.String(50), nullable=False)  # contract, id_proof, payslip, other
    filename = db.Column(db.String(255), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    file_path = db.Column(db.String(500), nullable=False)
    file_size = db.Column(db.Integer)  # in bytes
    mime_type = db.Column(db.String(100))
    description = db.Column(db.Text)
    uploaded_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    employee = db.relationship('Employee', backref='documents')
    uploader = db.relationship('User', foreign_keys=[uploaded_by])
    
    def to_dict(self):
        return {
            'id': self.id,
            'employee_id': self.employee_id,
            'employee_name': self.employee.full_name if self.employee else None,
            'document_type': self.document_type,
            'filename': self.filename,
            'original_filename': self.original_filename,
            'file_size': self.file_size,
            'file_size_mb': round(self.file_size / (1024 * 1024), 2) if self.file_size else 0,
            'mime_type': self.mime_type,
            'description': self.description,
            'uploaded_by': self.uploaded_by,
            'uploader_name': self.uploader.username if self.uploader else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
    
    def __repr__(self):
        return f'<Document {self.document_type} - {self.original_filename}>'

class SystemSetting(db.Model):
    __tablename__ = 'system_settings'
    
    id = db.Column(db.Integer, primary_key=True)
    setting_key = db.Column(db.String(100), unique=True, nullable=False)
    setting_value = db.Column(db.Text)
    setting_type = db.Column(db.String(20), default='string')  # string, integer, float, boolean, json
    category = db.Column(db.String(50), default='general')
    description = db.Column(db.Text)
    is_editable = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def get_value(self):
        """Get the setting value with proper type conversion"""
        if not self.setting_value:
            return None
        
        if self.setting_type == 'integer':
            return int(self.setting_value)
        elif self.setting_type == 'float':
            return float(self.setting_value)
        elif self.setting_type == 'boolean':
            return self.setting_value.lower() in ('true', '1', 'yes')
        elif self.setting_type == 'json':
            return json.loads(self.setting_value)
        else:
            return self.setting_value
    
    def set_value(self, value):
        """Set the setting value with proper type handling"""
        if self.setting_type == 'json' and isinstance(value, (dict, list)):
            self.setting_value = json.dumps(value)
        else:
            self.setting_value = str(value)
    
    def to_dict(self):
        return {
            'id': self.id,
            'setting_key': self.setting_key,
            'setting_value': self.get_value(),
            'setting_type': self.setting_type,
            'category': self.category,
            'description': self.description,
            'is_editable': self.is_editable
        }
    
    def __repr__(self):
        return f'<SystemSetting {self.setting_key}>'

class Notification(db.Model):
    __tablename__ = 'notifications'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    notification_type = db.Column(db.String(50), nullable=False)  # info, warning, success, error
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, default=False)
    action_url = db.Column(db.String(500))
    related_entity_type = db.Column(db.String(50))
    related_entity_id = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    read_at = db.Column(db.DateTime)
    
    # Relationships
    user = db.relationship('User', backref='notifications')
    
    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'notification_type': self.notification_type,
            'title': self.title,
            'message': self.message,
            'is_read': self.is_read,
            'action_url': self.action_url,
            'related_entity_type': self.related_entity_type,
            'related_entity_id': self.related_entity_id,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'read_at': self.read_at.isoformat() if self.read_at else None,
            'time_ago': self.get_time_ago()
        }
    
    def get_time_ago(self):
        """Get human-readable time difference"""
        from datetime import datetime
        now = datetime.utcnow()
        diff = now - self.created_at
        
        if diff.days > 365:
            years = diff.days // 365
            return f"{years} year{'s' if years > 1 else ''} ago"
        elif diff.days > 30:
            months = diff.days // 30
            return f"{months} month{'s' if months > 1 else ''} ago"
        elif diff.days > 0:
            return f"{diff.days} day{'s' if diff.days > 1 else ''} ago"
        elif diff.seconds > 3600:
            hours = diff.seconds // 3600
            return f"{hours} hour{'s' if hours > 1 else ''} ago"
        elif diff.seconds > 60:
            minutes = diff.seconds // 60
            return f"{minutes} minute{'s' if minutes > 1 else ''} ago"
        else:
            return "Just now"
    
    def __repr__(self):
        return f'<Notification {self.title} for {self.user_id}>'

@login_manager.user_loader
def load_user(id):
    return User.query.get(int(id))