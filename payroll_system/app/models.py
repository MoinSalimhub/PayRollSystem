from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from app import db, login_manager
import json

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, index=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256))
    role = db.Column(db.String(20), nullable=False)  # admin, payroll_manager, employee
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    
    # Relationships
    employee = db.relationship('Employee', backref='user_account', uselist=False, lazy=True)
    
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

class Department(db.Model):
    __tablename__ = 'departments'
    
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    cost_center = db.Column(db.String(50))
    location = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Fixed relationship - specify foreign_keys explicitly
    employees = db.relationship('Employee', 
                              backref='department_ref', 
                              foreign_keys='Employee.department_id',
                              lazy='dynamic')
    
    def to_dict(self):
        return {
            'id': self.id,
            'code': self.code,
            'name': self.name,
            'cost_center': self.cost_center,
            'location': self.location
        }

class Employee(db.Model):
    __tablename__ = 'employees'
    __table_args__ = (
        db.Index('idx_emp_code', 'emp_code'),
        db.Index('idx_department', 'department_id'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    emp_code = db.Column(db.String(20), unique=True, nullable=False)
    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    hire_date = db.Column(db.Date, nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'))
    salary_structure = db.Column(db.String(20), nullable=False)  # hourly, monthly, contractor
    base_salary = db.Column(db.Float, nullable=False)  # Monthly salary or hourly rate
    bank_account = db.Column(db.String(50))
    tax_id = db.Column(db.String(20))
    is_active = db.Column(db.Boolean, default=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # JSON field for additional configurations
    salary_components = db.Column(db.Text, default='[]')  # JSON array of component IDs and amounts
    
    # Relationships - specify foreign_keys to avoid ambiguity
    attendance_records = db.relationship('AttendanceRecord', 
                                       backref='employee_ref', 
                                       foreign_keys='AttendanceRecord.employee_id',
                                       lazy='dynamic')
    payroll_transactions = db.relationship('PayrollTransaction', 
                                         backref='employee_ref', 
                                         foreign_keys='PayrollTransaction.employee_id',
                                         lazy='dynamic')
    
    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"
    
    @property
    def department(self):
        """Compatibility property for department access"""
        return self.department_ref
    
    @property
    def user(self):
        """Compatibility property for user access"""
        return self.user_account
    
    def get_salary_components_list(self):
        return json.loads(self.salary_components) if self.salary_components else []
    
    def to_dict(self):
        return {
            'id': self.id,
            'emp_code': self.emp_code,
            'full_name': self.full_name,
            'email': self.email,
            'department': self.department_ref.name if self.department_ref else None,
            'department_id': self.department_id,
            'salary_structure': self.salary_structure,
            'base_salary': self.base_salary,
            'hire_date': self.hire_date.isoformat() if self.hire_date else None,
            'is_active': self.is_active
        }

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
    processed_at = db.Column(db.DateTime)
    processed_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    total_amount = db.Column(db.Float, default=0.0)
    employee_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    payroll_transactions = db.relationship('PayrollTransaction', 
                                         backref='payroll_period_ref', 
                                         foreign_keys='PayrollTransaction.period_id',
                                         lazy='dynamic')
    
    @property
    def payroll_transactions_list(self):
        """Compatibility property"""
        return self.payroll_transactions
    
    def is_locked(self):
        return self.status in ['processed', 'paid']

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
    leave_type = db.Column(db.String(20))  # sick, vacation, personal, unpaid
    leave_hours = db.Column(db.Float, default=0.0)
    remarks = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    @property
    def employee(self):
        """Compatibility property"""
        return self.employee_ref
    
    def get_effective_hours(self):
        """Calculate effective working hours considering leaves"""
        if self.leave_type == 'unpaid':
            return max(0, self.hours_worked - self.leave_hours)
        return self.hours_worked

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
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    payroll_transactions = db.relationship('PayrollTransaction', 
                                         backref='salary_component_ref', 
                                         foreign_keys='PayrollTransaction.component_id',
                                         lazy='dynamic')
    
    @property
    def component(self):
        """Compatibility property"""
        return self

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
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships with foreign_keys specified
    employee = db.relationship('Employee', 
                              foreign_keys=[employee_id],
                              lazy='joined')
    
    payroll_period = db.relationship('PayrollPeriod', 
                                    foreign_keys=[period_id],
                                    lazy='joined')
    
    component = db.relationship('SalaryComponent', 
                               foreign_keys=[component_id],
                               lazy='joined')
    
    @property
    def component(self):
        """Compatibility property"""
        return self.salary_component_ref
    
    @property
    def employee(self):
        """Compatibility property"""
        return self.employee_ref
    
    @property
    def payroll_period(self):
        """Compatibility property"""
        return self.payroll_period_ref

class TaxConfig(db.Model):
    __tablename__ = 'tax_config'
    __table_args__ = (
        db.UniqueConstraint('jurisdiction', 'year', 'filing_status', name='uq_tax_config'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    jurisdiction = db.Column(db.String(50), nullable=False)  # e.g., 'US-Federal', 'CA-State'
    year = db.Column(db.Integer, nullable=False)
    filing_status = db.Column(db.String(20), default='single')  # single, married
    tax_brackets = db.Column(db.Text, nullable=False)  # JSON array of brackets
    standard_deduction = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def get_brackets(self):
        return json.loads(self.tax_brackets)
    
    def set_brackets(self, brackets):
        self.tax_brackets = json.dumps(brackets)

class AuditLog(db.Model):
    __tablename__ = 'audit_logs'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    action = db.Column(db.String(50), nullable=False)
    entity_type = db.Column(db.String(50))
    entity_id = db.Column(db.Integer)
    details = db.Column(db.Text)
    ip_address = db.Column(db.String(45))
    user_agent = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationship with foreign_keys
    user = db.relationship('User', 
                          foreign_keys=[user_id],
                          backref='audit_logs_list',
                          lazy='joined')

@login_manager.user_loader
def load_user(id):
    return User.query.get(int(id))