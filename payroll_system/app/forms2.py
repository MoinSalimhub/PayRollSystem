from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SubmitField, SelectField, DateField, FloatField, TextAreaField, IntegerField, DecimalField
from wtforms.validators import DataRequired, Email, EqualTo, ValidationError, Length, Optional, NumberRange
from app.models import User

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
    email = StringField('Email', validators=[DataRequired(), Email(), Length(max=120)])
    phone = StringField('Phone', validators=[Optional(), Length(max=20)])
    address = TextAreaField('Address', validators=[Optional()])
    hire_date = DateField('Hire Date', validators=[DataRequired()])
    department_id = SelectField('Department', coerce=int, validators=[DataRequired()])
    salary_structure = SelectField('Salary Structure', choices=[
        ('hourly', 'Hourly'),
        ('monthly', 'Monthly'),
        ('contractor', 'Contractor')
    ], validators=[DataRequired()])
    base_salary = DecimalField('Base Salary/Rate', validators=[DataRequired(), NumberRange(min=0)])
    bank_account = StringField('Bank Account', validators=[Optional(), Length(max=50)])
    tax_id = StringField('Tax ID', validators=[Optional(), Length(max=20)])
    is_active = BooleanField('Active Employee', default=True)
    submit = SubmitField('Save Employee')

class DepartmentForm(FlaskForm):
    code = StringField('Department Code', validators=[DataRequired(), Length(max=20)])
    name = StringField('Department Name', validators=[DataRequired(), Length(max=100)])
    cost_center = StringField('Cost Center', validators=[Optional(), Length(max=50)])
    location = StringField('Location', validators=[Optional(), Length(max=100)])
    submit = SubmitField('Save Department')

class PayrollPeriodForm(FlaskForm):
    period_name = StringField('Period Name', validators=[DataRequired(), Length(max=50)])
    start_date = DateField('Start Date', validators=[DataRequired()])
    end_date = DateField('End Date', validators=[DataRequired()])
    submit = SubmitField('Create Period')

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
    default_amount = DecimalField('Default Amount/Percentage', validators=[Optional(), NumberRange(min=0)])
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
    standard_deduction = DecimalField('Standard Deduction', validators=[Optional(), NumberRange(min=0)])
    submit = SubmitField('Save Tax Configuration')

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