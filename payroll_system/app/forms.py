from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SubmitField, SelectField, DateField, FloatField, TextAreaField, IntegerField, DecimalField, EmailField
from wtforms.validators import DataRequired, Email, EqualTo, ValidationError, Length, Optional, NumberRange
from app.models import User, Employee, Department
from datetime import date
import json

class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired()])
    password = PasswordField('Password', validators=[DataRequired()])
    remember_me = BooleanField('Remember Me')
    submit = SubmitField('Sign In')

class RegistrationForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=64)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    password2 = PasswordField('Repeat Password', validators=[DataRequired(), EqualTo('password')])
    role = SelectField('Role', choices=[
        ('employee', 'Employee'),
        ('payroll_manager', 'Payroll Manager'),
        ('admin', 'Administrator')
    ], validators=[DataRequired()])
    submit = SubmitField('Register')

    def validate_username(self, username):
        user = User.query.filter_by(username=username.data).first()
        if user is not None:
            raise ValidationError('Please use a different username.')

    def validate_email(self, email):
        user = User.query.filter_by(email=email.data).first()
        if user is not None:
            raise ValidationError('Please use a different email address.')

class EmployeeForm(FlaskForm):
    emp_code = StringField('Employee Code', validators=[DataRequired(), Length(max=20)])
    first_name = StringField('First Name', validators=[DataRequired(), Length(max=50)])
    last_name = StringField('Last Name', validators=[DataRequired(), Length(max=50)])
    email = EmailField('Email', validators=[DataRequired(), Email(), Length(max=120)])
    phone = StringField('Phone', validators=[Optional(), Length(max=20)])
    address = TextAreaField('Address', validators=[Optional()])
    hire_date = DateField('Hire Date', validators=[DataRequired()], default=date.today)
    department_id = SelectField('Department', coerce=int, validators=[DataRequired()])
    salary_structure = SelectField('Salary Structure', choices=[
        ('hourly', 'Hourly'),
        ('monthly', 'Monthly'),
        ('contractor', 'Contractor')
    ], validators=[DataRequired()])
    base_salary = FloatField('Base Salary/Rate', validators=[DataRequired(), NumberRange(min=0)])
    bank_account = StringField('Bank Account', validators=[Optional(), Length(max=50)])
    tax_id = StringField('Tax ID', validators=[Optional(), Length(max=20)])
    is_active = BooleanField('Active Employee', default=True)
    submit = SubmitField('Save Employee')

    def validate_emp_code(self, emp_code):
        """Validate unique employee code"""
        employee = Employee.query.filter_by(emp_code=emp_code.data).first()
        if employee and (not hasattr(self, 'employee_id') or employee.id != getattr(self, 'employee_id', None)):
            raise ValidationError('Employee code already exists.')

    def validate_email(self, email):
        """Validate unique email"""
        employee = Employee.query.filter_by(email=email.data.lower()).first()
        if employee and (not hasattr(self, 'employee_id') or employee.id != getattr(self, 'employee_id', None)):
            raise ValidationError('Email already exists.')

class EmployeeProfileForm(FlaskForm):
    """Employee profile form for self-service (limited fields)"""
    phone = StringField('Phone', validators=[Optional(), Length(max=20)])
    address = TextAreaField('Address', validators=[Optional()])
    bank_account = StringField('Bank Account', validators=[Optional(), Length(max=50)])
    submit = SubmitField('Update Profile')

class DepartmentForm(FlaskForm):
    code = StringField('Department Code', validators=[DataRequired(), Length(max=20)])
    name = StringField('Department Name', validators=[DataRequired(), Length(max=100)])
    cost_center = StringField('Cost Center', validators=[Optional(), Length(max=50)])
    location = StringField('Location', validators=[Optional(), Length(max=100)])
    submit = SubmitField('Save Department')

    def validate_code(self, code):
        """Validate unique department code"""
        department = Department.query.filter_by(code=code.data).first()
        if department and (not hasattr(self, 'department_id') or department.id != getattr(self, 'department_id', None)):
            raise ValidationError('Department code already exists.')

class PayrollPeriodForm(FlaskForm):
    period_name = StringField('Period Name', validators=[DataRequired(), Length(max=50)])
    start_date = DateField('Start Date', validators=[DataRequired()])
    end_date = DateField('End Date', validators=[DataRequired()])
    submit = SubmitField('Create Period')

    def validate_end_date(self, end_date):
        """Validate end date is after start date"""
        if self.start_date.data and end_date.data:
            if end_date.data <= self.start_date.data:
                raise ValidationError('End date must be after start date.')

class SalaryComponentForm(FlaskForm):
    code = StringField('Component Code', validators=[DataRequired(), Length(max=20)])
    name = StringField('Component Name', validators=[DataRequired(), Length(max=100)])
    component_type = SelectField('Type', choices=[
        ('earning', 'Earning'),
        ('deduction', 'Deduction')
    ], validators=[DataRequired()])
    calculation_type = SelectField('Calculation Type', choices=[
        ('fixed', 'Fixed Amount'),
        ('percentage', 'Percentage'),
        ('variable', 'Variable')
    ], validators=[DataRequired()])
    default_amount = FloatField('Default Amount/Percentage', validators=[Optional(), NumberRange(min=0)])
    is_taxable = BooleanField('Is Taxable')
    is_statutory = BooleanField('Is Statutory')
    applies_to = SelectField('Applies To', choices=[
        ('all', 'All Employees'),
        ('hourly', 'Hourly Employees'),
        ('monthly', 'Monthly Employees')
    ], default='all')
    is_active = BooleanField('Active', default=True)
    submit = SubmitField('Save Component')

class TaxConfigForm(FlaskForm):
    jurisdiction = StringField('Jurisdiction', validators=[DataRequired(), Length(max=50)])
    year = IntegerField('Year', validators=[DataRequired(), NumberRange(min=2000, max=2100)])
    filing_status = SelectField('Filing Status', choices=[
        ('single', 'Single'),
        ('married', 'Married'),
        ('head_of_household', 'Head of Household')
    ], default='single')
    standard_deduction = FloatField('Standard Deduction', validators=[Optional(), NumberRange(min=0)])
    tax_brackets_json = TextAreaField('Tax Brackets (JSON)', validators=[DataRequired()])
    submit = SubmitField('Save Tax Configuration')

    def validate_year(self, year):
        """Validate year is reasonable"""
        if year.data < 2000 or year.data > 2100:
            raise ValidationError('Year must be between 2000 and 2100.')

    def validate_tax_brackets_json(self, tax_brackets_json):
        """Validate tax brackets JSON"""
        try:
            brackets = json.loads(tax_brackets_json.data)
            if not isinstance(brackets, list):
                raise ValidationError('Tax brackets must be a JSON array.')
            
            for i, bracket in enumerate(brackets):
                if 'min' not in bracket or 'rate' not in bracket:
                    raise ValidationError(f'Bracket {i} must have min and rate fields.')
                
                try:
                    float(bracket['min'])
                    float(bracket['rate'])
                    if 'max' in bracket and bracket['max'] is not None:
                        float(bracket['max'])
                except ValueError:
                    raise ValidationError(f'Bracket {i} has invalid numeric values.')
                
                if bracket['rate'] < 0 or bracket['rate'] > 100:
                    raise ValidationError(f'Bracket {i} rate must be between 0 and 100.')
        except json.JSONDecodeError as e:
            raise ValidationError(f'Invalid JSON: {str(e)}')

class AttendanceUploadForm(FlaskForm):
    file = StringField('CSV File', validators=[DataRequired()])
    submit = SubmitField('Upload Attendance')

class ReportForm(FlaskForm):
    report_type = SelectField('Report Type', choices=[
        ('payroll_register', 'Payroll Register'),
        ('tax_summary', 'Tax Summary'),
        ('department_cost', 'Department Cost'),
        ('employee_earnings', 'Employee Earnings')
    ], validators=[DataRequired()])
    start_date = DateField('Start Date', validators=[DataRequired()])
    end_date = DateField('End Date', validators=[DataRequired()])
    department_id = SelectField('Department', coerce=int, validators=[Optional()])
    format = SelectField('Export Format', choices=[
        ('html', 'HTML'),
        ('csv', 'CSV'),
        ('pdf', 'PDF')
    ], default='html')
    submit = SubmitField('Generate Report')

    def validate_end_date(self, end_date):
        """Validate end date is after start date"""
        if self.start_date.data and end_date.data:
            if end_date.data <= self.start_date.data:
                raise ValidationError('End date must be after start date.')
            
            # Check date range is reasonable (not more than 1 year)
            if (end_date.data - self.start_date.data).days > 365:
                raise ValidationError('Date range cannot exceed 1 year.')