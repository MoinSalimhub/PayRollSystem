from flask import Blueprint, render_template, jsonify, request, flash, redirect, url_for, send_file, abort
from flask_login import login_required, current_user
from datetime import datetime, date, timedelta
import json
import io
import csv
from flask import send_from_directory
import os

from app import db
from app.models import User, Employee, Department, PayrollPeriod, SalaryComponent, AttendanceRecord, PayrollTransaction, TaxConfig, AuditLog
from app.forms import EmployeeForm, DepartmentForm, PayrollPeriodForm, SalaryComponentForm, TaxConfigForm, ReportForm, EmployeeProfileForm
from app.decorators import role_required
from app.payroll_calculator import PayrollCalculator
from app.services.pdf_service import PDFService

# Create the blueprint with name 'main'
bp = Blueprint('main', __name__)

# Helper Functions
def get_dashboard_stats():
    """Get statistics for dashboard"""
    total_employees = Employee.query.filter_by(is_active=True).count()
    active_payrolls = PayrollPeriod.query.filter_by(status='draft').count()  # Changed from 'processing' to 'draft'
    total_departments = Department.query.count()
    
    # Get current month payroll
    today = date.today()
    start_of_month = date(today.year, today.month, 1)
    if today.month < 12:
        end_of_month = date(today.year, today.month + 1, 1) - timedelta(days=1)
    else:
        end_of_month = date(today.year, 12, 31)
    
    # Get basic salary component
    basic_component = SalaryComponent.query.filter_by(code='BASIC').first()
    current_month_payroll = 0
    
    if basic_component:
        current_month_payroll = db.session.query(db.func.sum(PayrollTransaction.amount)).join(
            PayrollPeriod
        ).filter(
            PayrollPeriod.start_date >= start_of_month,
            PayrollPeriod.end_date <= end_of_month,
            PayrollTransaction.component_id == basic_component.id
        ).scalar() or 0
    
    return {
        'total_employees': total_employees,
        'active_payrolls': active_payrolls,
        'total_departments': total_departments,
        'current_month_payroll': float(current_month_payroll),
        'pending_approvals': 0
    }

def get_recent_activities(limit=10):
    """Get recent activities for dashboard"""
    activities = AuditLog.query.order_by(
        AuditLog.created_at.desc()
    ).limit(limit).all()
    
    return activities

# Routes
@bp.route('/')
def index():
    """Home page"""
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))
    return render_template('index.html', title='Home')

@bp.route('/favicon.ico')
def favicon():
    """Serve favicon - simplified version"""
    return '', 204  # No Content response

@bp.route('/dashboard')
@login_required
def dashboard():
    """Main dashboard"""
    stats = get_dashboard_stats()
    activities = get_recent_activities()
    
    # Get upcoming payroll periods
    upcoming_payrolls = PayrollPeriod.query.filter(
        PayrollPeriod.end_date >= date.today(),
        PayrollPeriod.status.in_(['draft', 'processing'])
    ).order_by(PayrollPeriod.start_date).limit(5).all()
    
    # Get department data for chart
    departments = Department.query.all()
    department_data = []
    for dept in departments:
        employee_count = Employee.query.filter_by(
            department_id=dept.id,
            is_active=True
        ).count()
        department_data.append({
            'name': dept.name,
            'employee_count': employee_count
        })
    
    return render_template('dashboard/index.html', 
                         title='Dashboard',
                         stats=stats,
                         activities=activities,
                         upcoming_payrolls=upcoming_payrolls,
                         department_data=department_data)

# Custom decorator for payroll manager role
def payroll_manager_required(f):
    """Decorator to require payroll manager role"""
    from functools import wraps
    
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for('main.index'))
        
        # Check if user is admin or payroll manager
        if current_user.role not in ['admin', 'payroll_manager']:
            flash('You do not have permission to access this page.', 'danger')
            return redirect(url_for('main.dashboard'))
        
        return f(*args, **kwargs)
    return decorated_function

@bp.route('/employees')
@login_required
@payroll_manager_required
def employees():
    """Employee management page"""
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    # Get filter parameters
    department_id = request.args.get('department_id', type=int)
    status = request.args.get('status', 'active')
    
    # Build query
    query = Employee.query
    
    if department_id:
        query = query.filter_by(department_id=department_id)
    
    if status == 'active':
        query = query.filter_by(is_active=True)
    elif status == 'inactive':
        query = query.filter_by(is_active=False)
    
    # Get employees with pagination
    employees_list = query.order_by(Employee.last_name, Employee.first_name).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    # Get departments for filter dropdown
    departments = Department.query.order_by(Department.name).all()
    
    return render_template('employees/list.html', 
                         title='Employees',
                         employees=employees_list,
                         departments=departments,
                         current_filters={
                             'department_id': department_id,
                             'status': status
                         })

@bp.route('/employees/add', methods=['GET', 'POST'])
@login_required
@role_required(['admin', 'payroll_manager'])
def add_employee():
    """Add new employee"""
    form = EmployeeForm()
    
    # Populate department choices
    form.department_id.choices = [(0, '-- Select Department --')] + [
        (d.id, d.name) for d in Department.query.order_by(Department.name).all()
    ]
    
    if form.validate_on_submit():
        # Check if employee code already exists
        existing = Employee.query.filter_by(emp_code=form.emp_code.data).first()
        if existing:
            flash(f'Employee code {form.emp_code.data} already exists.', 'danger')
            return redirect(url_for('main.add_employee'))
        
        # Create employee
        employee = Employee(
            emp_code=form.emp_code.data,
            first_name=form.first_name.data,
            last_name=form.last_name.data,
            email=form.email.data,
            phone=form.phone.data or None,
            address=form.address.data or None,
            hire_date=form.hire_date.data,
            department_id=form.department_id.data if form.department_id.data != 0 else None,
            salary_structure=form.salary_structure.data,
            base_salary=float(form.base_salary.data),
            bank_account=form.bank_account.data or None,
            tax_id=form.tax_id.data or None,
            is_active=form.is_active.data
        )
        
        # Create user account for employee
        username = form.email.data.split('@')[0] if '@' in form.email.data else form.email.data
        user = User(
            username=username,
            email=form.email.data,
            role='employee'
        )
        user.set_password('welcome123')  # Default password
        
        db.session.add(user)
        db.session.flush()  # Get user ID
        
        employee.user_id = user.id
        db.session.add(employee)
        db.session.commit()
        
        flash(f'Employee {employee.full_name} added successfully!', 'success')
        return redirect(url_for('main.employees'))
    
    return render_template('employees/add.html', title='Add Employee', form=form)

@bp.route('/employees/<int:employee_id>')
@login_required
def view_employee(employee_id):
    """View employee details"""
    employee = Employee.query.get_or_404(employee_id)
    
    # Check permissions
    if current_user.role == 'employee' and current_user.id != employee.user_id:
        flash('You can only view your own profile.', 'warning')
        return redirect(url_for('main.self_service'))
    
    # Get attendance records for current month
    today = date.today()
    start_of_month = date(today.year, today.month, 1)
    if today.month < 12:
        end_of_month = date(today.year, today.month + 1, 1) - timedelta(days=1)
    else:
        end_of_month = date(today.year, 12, 31)
    
    attendance_records = AttendanceRecord.query.filter(
        AttendanceRecord.employee_id == employee_id,
        AttendanceRecord.date >= start_of_month,
        AttendanceRecord.date <= end_of_month
    ).order_by(AttendanceRecord.date.desc()).all()
    
    # Get payroll history
    payroll_history = PayrollTransaction.query.join(
        PayrollPeriod
    ).filter(
        PayrollTransaction.employee_id == employee_id
    ).order_by(PayrollPeriod.start_date.desc()).limit(10).all()
    
    return render_template('employees/view.html',
                         title=f'Employee - {employee.full_name}',
                         employee=employee,
                         attendance_records=attendance_records,
                         payroll_history=payroll_history)

@bp.route('/employees/<int:employee_id>/edit', methods=['GET', 'POST'])
@login_required
@payroll_manager_required
def edit_employee(employee_id):
    """Edit employee details"""
    employee = Employee.query.get_or_404(employee_id)
    form = EmployeeForm(obj=employee)
    
    # Populate department choices
    form.department_id.choices = [(0, '-- Select Department --')] + [
        (d.id, d.name) for d in Department.query.order_by(Department.name).all()
    ]
    
    if form.validate_on_submit():
        # Check if employee code is changed and conflicts
        if form.emp_code.data != employee.emp_code:
            existing = Employee.query.filter_by(emp_code=form.emp_code.data).first()
            if existing and existing.id != employee_id:
                flash(f'Employee code {form.emp_code.data} already exists.', 'danger')
                return redirect(url_for('main.edit_employee', employee_id=employee_id))
        
        # Update employee
        employee.emp_code = form.emp_code.data
        employee.first_name = form.first_name.data
        employee.last_name = form.last_name.data
        employee.email = form.email.data
        employee.phone = form.phone.data or None
        employee.address = form.address.data or None
        employee.hire_date = form.hire_date.data
        employee.department_id = form.department_id.data if form.department_id.data != 0 else None
        employee.salary_structure = form.salary_structure.data
        employee.base_salary = float(form.base_salary.data)
        employee.bank_account = form.bank_account.data or None
        employee.tax_id = form.tax_id.data or None
        employee.is_active = form.is_active.data
        employee.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        flash(f'Employee {employee.full_name} updated successfully!', 'success')
        return redirect(url_for('main.view_employee', employee_id=employee_id))
    
    return render_template('employees/edit.html',
                         title=f'Edit Employee - {employee.full_name}',
                         form=form,
                         employee=employee)

@bp.route('/employees/<int:employee_id>/toggle', methods=['POST'])
@login_required
@payroll_manager_required
def toggle_employee(employee_id):
    """Toggle employee active status"""
    employee = Employee.query.get_or_404(employee_id)
    employee.is_active = not employee.is_active
    
    # Also toggle user account
    if employee.user_id:
        user = User.query.get(employee.user_id)
        if user:
            user.is_active = employee.is_active
    
    db.session.commit()
    
    status = 'activated' if employee.is_active else 'deactivated'
    flash(f'Employee {employee.full_name} has been {status}.', 'success')
    
    return redirect(url_for('main.employees'))

@bp.route('/payroll/periods')
@login_required
@payroll_manager_required
def payroll_periods():
    """List payroll periods"""
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    periods = PayrollPeriod.query.order_by(
        PayrollPeriod.start_date.desc()
    ).paginate(page=page, per_page=per_page, error_out=False)
    
    return render_template('payroll/periods.html',
                         title='Payroll Periods',
                         periods=periods)

@bp.route('/payroll/periods/add', methods=['GET', 'POST'])
@login_required
@payroll_manager_required
def add_payroll_period():
    """Add new payroll period"""
    form = PayrollPeriodForm()
    
    if form.validate_on_submit():
        # Check for overlapping periods
        overlapping = PayrollPeriod.query.filter(
            PayrollPeriod.start_date <= form.end_date.data,
            PayrollPeriod.end_date >= form.start_date.data
        ).first()
        
        if overlapping:
            flash('This period overlaps with an existing period.', 'danger')
            return redirect(url_for('main.add_payroll_period'))
        
        period = PayrollPeriod(
            period_name=form.period_name.data,
            start_date=form.start_date.data,
            end_date=form.end_date.data,
            status='draft'
        )
        
        db.session.add(period)
        db.session.commit()
        
        flash(f'Payroll period "{period.period_name}" created successfully!', 'success')
        return redirect(url_for('main.payroll_periods'))
    
    return render_template('payroll/add_period.html',
                         title='Add Payroll Period',
                         form=form)

@bp.route('/payroll/process')
@login_required
@payroll_manager_required
def payroll_process():
    """Payroll processing wizard"""
    # Get available periods
    periods = PayrollPeriod.query.filter_by(status='draft').order_by(
        PayrollPeriod.start_date.desc()
    ).all()
    
    if not periods:
        flash('No draft payroll periods available.', 'info')
        return redirect(url_for('main.payroll_periods'))
    
    return render_template('payroll/process.html',
                         title='Process Payroll',
                         periods=periods)

@bp.route('/payroll/process/<int:period_id>')
@login_required
@payroll_manager_required
def payroll_process_step2(period_id):
    """Payroll processing - step 2: review employees"""
    period = PayrollPeriod.query.get_or_404(period_id)
    
    if period.status != 'draft':
        flash('This payroll period is not in draft status.', 'warning')
        return redirect(url_for('main.payroll_process'))
    
    # Get active employees
    employees = Employee.query.filter_by(is_active=True).all()
    
    # Get attendance summary for the period
    attendance_summary = {}
    for emp in employees:
        attendance = AttendanceRecord.query.filter(
            AttendanceRecord.employee_id == emp.id,
            AttendanceRecord.date >= period.start_date,
            AttendanceRecord.date <= period.end_date
        ).all()
        
        total_hours = sum(a.hours_worked for a in attendance) if attendance else 0
        overtime_hours = sum(a.overtime_hours for a in attendance) if attendance else 0
        
        attendance_summary[emp.id] = {
            'total_hours': total_hours,
            'overtime_hours': overtime_hours,
            'has_attendance': len(attendance) > 0
        }
    
    return render_template('payroll/review.html',
                         title=f'Process Payroll - {period.period_name}',
                         period=period,
                         employees=employees,
                         attendance_summary=attendance_summary)

@bp.route('/payroll/preview/<int:period_id>')
@login_required
@payroll_manager_required
def payroll_preview(period_id):
    """Payroll processing - step 3: calculation preview"""
    period = PayrollPeriod.query.get_or_404(period_id)
    
    if period.status != 'draft':
        flash('This payroll period is not in draft status.', 'warning')
        return redirect(url_for('main.payroll_process'))
    
    # Get tax configuration
    tax_config = TaxConfig.query.filter_by(
        jurisdiction='US-Federal',
        year=date.today().year
    ).first()
    
    if not tax_config:
        flash('Tax configuration not found. Please configure tax settings.', 'danger')
        return redirect(url_for('main.tax_config'))
    
    # Get active employees
    employees = Employee.query.filter_by(is_active=True).all()
    
    # Calculate preview for each employee
    preview_data = []
    for employee in employees:
        try:
            # Create payroll calculator instance
            calculator = PayrollCalculator(employee, period)
            
            # Calculate payroll
            result = calculator.calculate()
            
            preview_data.append({
                'employee': employee,
                'gross_breakdown': {
                    'total_gross': result['totals']['gross_pay'],
                    'basic_salary': result['basic_salary']['amount'],
                    'allowances': sum(item['amount'] for item in result.get('allowances', [])),
                    'overtime': 0  # You might need to calculate this separately
                },
                'net_breakdown': {
                    'gross_salary': result['totals']['gross_pay'],
                    'tax_amount': result['totals']['total_statutory_deductions'],
                    'other_deductions': result['totals']['total_other_deductions'],
                    'net_pay': result['totals']['net_pay']
                }
            })
            
        except Exception as e:
            flash(f'Error calculating payroll for {employee.full_name}: {str(e)}', 'warning')
            continue
    
    total_gross = sum(item['net_breakdown']['gross_salary'] for item in preview_data)
    total_net = sum(item['net_breakdown']['net_pay'] for item in preview_data)
    total_tax = sum(item['net_breakdown']['tax_amount'] for item in preview_data)
    
    return render_template('payroll/preview.html',
                         title=f'Payroll Preview - {period.period_name}',
                         period=period,
                         preview_data=preview_data,
                         totals={
                             'gross': total_gross,
                             'net': total_net,
                             'tax': total_tax,
                             'employee_count': len(preview_data)
                         })

@bp.route('/payroll/finalize/<int:period_id>', methods=['POST'])
@login_required
@payroll_manager_required
def finalize_payroll(period_id):
    """Finalize payroll processing"""
    period = PayrollPeriod.query.get_or_404(period_id)
    
    if period.status != 'draft':
        return jsonify({'error': 'Payroll period is not in draft status'}), 400
    
    try:
        # Get active employees
        employees = Employee.query.filter_by(is_active=True).all()
        
        total_amount = 0
        total_processed = 0
        
        for employee in employees:
            try:
                # Calculate payroll for employee
                calculator = PayrollCalculator(employee, period)
                result = calculator.calculate()
                
                # Save transactions to database
                for component in result['components']:
                    transaction = PayrollTransaction(
                        employee_id=employee.id,
                        period_id=period.id,
                        component_id=component['component_id'],
                        amount=component['amount'],
                        calculation_details=json.dumps(component.get('details', {}))
                    )
                    db.session.add(transaction)
                
                total_amount += result['totals']['net_pay']
                total_processed += 1
                
            except Exception as e:
                # Log error but continue with other employees
                print(f"Error processing employee {employee.id}: {e}")
                continue
        
        # Update period status
        period.status = 'processed'
        period.processed_at = datetime.utcnow()
        period.processed_by = current_user.id
        period.total_amount = total_amount
        period.employee_count = total_processed
        
        # Create audit log
        audit_log = AuditLog(
            user_id=current_user.id,
            action='PAYROLL_PROCESSED',
            entity_type='PayrollPeriod',
            entity_id=period.id,
            details=f'Processed payroll for {total_processed} employees, total: ${total_amount:.2f}'
        )
        db.session.add(audit_log)
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Payroll processed successfully for {total_processed} employees',
            'total_amount': total_amount,
            'total_processed': total_processed
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@bp.route('/payroll/history')
@login_required
@payroll_manager_required
def payroll_history():
    """Payroll history"""
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    periods = PayrollPeriod.query.filter(
        PayrollPeriod.status.in_(['processed', 'paid'])
    ).order_by(
        PayrollPeriod.start_date.desc()
    ).paginate(page=page, per_page=per_page, error_out=False)
    
    return render_template('payroll/history.html',
                         title='Payroll History',
                         periods=periods)

@bp.route('/reports')
@login_required
@payroll_manager_required
def reports():
    """Reports dashboard"""
    form = ReportForm()
    
    # Populate department choices
    form.department_id.choices = [(0, 'All Departments')] + [
        (d.id, d.name) for d in Department.query.order_by(Department.name).all()
    ]
    
    return render_template('reports/index.html',
                         title='Reports',
                         form=form)

@bp.route('/reports/generate', methods=['POST'])
@login_required
@payroll_manager_required
def generate_report():
    """Generate report"""
    from app.forms import ReportForm
    form = ReportForm(request.form)
    
    # Populate department choices
    form.department_id.choices = [(0, 'All Departments')] + [
        (d.id, d.name) for d in Department.query.order_by(Department.name).all()
    ]
    
    if form.validate():
        report_type = form.report_type.data
        start_date = form.start_date.data
        end_date = form.end_date.data
        department_id = form.department_id.data
        export_format = form.format.data
        
        # Generate report based on type
        if report_type == 'payroll_register':
            return generate_payroll_register(start_date, end_date, department_id, export_format)
        elif report_type == 'tax_summary':
            return generate_tax_summary(start_date, end_date, department_id, export_format)
        elif report_type == 'department_cost':
            return generate_department_cost(start_date, end_date, export_format)
        elif report_type == 'employee_earnings':
            return generate_employee_earnings(start_date, end_date, department_id, export_format)
    
    flash('Please correct the errors in the form.', 'danger')
    return redirect(url_for('main.reports'))

def generate_payroll_register(start_date, end_date, department_id, format='html'):
    """Generate payroll register report"""
    # Query payroll transactions within date range
    query = PayrollTransaction.query.join(
        PayrollPeriod
    ).join(
        Employee
    ).join(
        SalaryComponent
    ).filter(
        PayrollPeriod.start_date >= start_date,
        PayrollPeriod.end_date <= end_date
    )
    
    if department_id != 0:
        query = query.filter(Employee.department_id == department_id)
    
    transactions = query.order_by(
        PayrollPeriod.start_date,
        Employee.last_name,
        Employee.first_name
    ).all()
    
    # Group by employee and period
    report_data = {}
    for trans in transactions:
        key = f"{trans.employee_id}-{trans.period_id}"
        if key not in report_data:
            report_data[key] = {
                'employee': trans.employee,
                'period': trans.payroll_period,
                'earnings': 0,
                'deductions': 0,
                'components': {}
            }
        
        if trans.component.component_type == 'earning':
            report_data[key]['earnings'] += trans.amount
        else:
            report_data[key]['deductions'] += trans.amount
        
        report_data[key]['components'][trans.component.code] = report_data[key]['components'].get(trans.component.code, 0) + trans.amount
    
    # Calculate totals
    totals = {
        'total_earnings': sum(item['earnings'] for item in report_data.values()),
        'total_deductions': sum(item['deductions'] for item in report_data.values()),
        'employee_count': len(report_data)
    }
    
    if format == 'csv':
        return export_to_csv(report_data, 'payroll_register')
    elif format == 'pdf':
        # Simplified PDF generation for now
        flash('PDF export not yet implemented. Please use CSV format.', 'info')
        return redirect(url_for('main.reports'))
    else:
        return render_template('reports/payroll_register.html',
                             report_data=report_data.values(),
                             totals=totals,
                             start_date=start_date,
                             end_date=end_date)

def generate_tax_summary(start_date, end_date, department_id, format='html'):
    """Generate tax summary report"""
    # Query tax transactions within date range
    tax_component = SalaryComponent.query.filter_by(code='TAX').first()
    
    if not tax_component:
        flash('Tax component not found.', 'warning')
        return redirect(url_for('main.reports'))
    
    query = PayrollTransaction.query.join(
        PayrollPeriod
    ).join(
        Employee
    ).filter(
        PayrollPeriod.start_date >= start_date,
        PayrollPeriod.end_date <= end_date,
        PayrollTransaction.component_id == tax_component.id
    )
    
    if department_id != 0:
        query = query.filter(Employee.department_id == department_id)
    
    tax_transactions = query.order_by(
        Employee.department_id,
        Employee.last_name
    ).all()
    
    # Group by department and employee
    report_data = {}
    
    for trans in tax_transactions:
        dept_id = trans.employee.department_id
        dept_name = trans.employee.department.name if trans.employee.department else 'No Department'
        
        if dept_id not in report_data:
            report_data[dept_id] = {
                'name': dept_name,
                'employees': [],
                'total_tax': 0
            }
        
        report_data[dept_id]['employees'].append({
            'employee': trans.employee,
            'tax_amount': trans.amount,
            'period': trans.payroll_period
        })
        report_data[dept_id]['total_tax'] += trans.amount
    
    # Calculate grand total
    grand_total = sum(item['total_tax'] for item in report_data.values())
    
    if format == 'csv':
        return export_to_csv(report_data, 'tax_summary')
    else:
        return render_template('reports/tax_summary.html',
                             report_data=report_data,
                             grand_total=grand_total,
                             start_date=start_date,
                             end_date=end_date)

def generate_department_cost(start_date, end_date, format='html'):
    """Generate department cost report"""
    departments = Department.query.all()
    report_data = []
    
    for dept in departments:
        # Get employees in department
        employees = Employee.query.filter_by(
            department_id=dept.id,
            is_active=True
        ).all()
        
        dept_total = 0
        for emp in employees:
            try:
                # Create a dummy period for calculation
                class DummyPeriod:
                    def __init__(self):
                        self.start_date = start_date
                        self.end_date = end_date
                        self.id = 0
                
                dummy_period = DummyPeriod()
                calculator = PayrollCalculator(emp, dummy_period)
                result = calculator.calculate()
                dept_total += result['totals']['gross_pay']
            except:
                # Use base salary as fallback
                dept_total += emp.base_salary
        
        report_data.append({
            'department': dept,
            'employee_count': len(employees),
            'total_cost': dept_total,
            'avg_cost': dept_total / len(employees) if employees else 0
        })
    
    # Sort by total cost
    report_data.sort(key=lambda x: x['total_cost'], reverse=True)
    
    totals = {
        'total_employees': sum(item['employee_count'] for item in report_data),
        'total_cost': sum(item['total_cost'] for item in report_data)
    }
    
    if format == 'csv':
        return export_to_csv(report_data, 'department_cost')
    else:
        return render_template('reports/department_cost.html',
                             report_data=report_data,
                             totals=totals,
                             start_date=start_date,
                             end_date=end_date)

def generate_employee_earnings(start_date, end_date, department_id, format='html'):
    """Generate employee earnings report"""
    # Query payroll transactions within date range
    query = PayrollTransaction.query.join(
        PayrollPeriod
    ).join(
        Employee
    ).join(
        SalaryComponent
    ).filter(
        PayrollPeriod.start_date >= start_date,
        PayrollPeriod.end_date <= end_date,
        SalaryComponent.component_type == 'earning'
    )
    
    if department_id != 0:
        query = query.filter(Employee.department_id == department_id)
    
    transactions = query.all()
    
    # Group by employee
    report_data = {}
    for trans in transactions:
        emp_id = trans.employee_id
        if emp_id not in report_data:
            report_data[emp_id] = {
                'employee': trans.employee,
                'total_earnings': 0,
                'periods': set(),
                'components': {}
            }
        
        report_data[emp_id]['total_earnings'] += trans.amount
        report_data[emp_id]['periods'].add(trans.period_id)
        report_data[emp_id]['components'][trans.component.code] = report_data[emp_id]['components'].get(trans.component.code, 0) + trans.amount
    
    # Convert sets to counts
    for emp_id in report_data:
        report_data[emp_id]['period_count'] = len(report_data[emp_id]['periods'])
        del report_data[emp_id]['periods']
    
    # Sort by total earnings
    sorted_data = sorted(report_data.values(), key=lambda x: x['total_earnings'], reverse=True)
    
    totals = {
        'total_employees': len(report_data),
        'total_earnings': sum(item['total_earnings'] for item in report_data.values()),
        'avg_earnings': sum(item['total_earnings'] for item in report_data.values()) / len(report_data) if report_data else 0
    }
    
    if format == 'csv':
        return export_to_csv(sorted_data, 'employee_earnings')
    else:
        return render_template('reports/employee_earnings.html',
                             report_data=sorted_data,
                             totals=totals,
                             start_date=start_date,
                             end_date=end_date)

def export_to_csv(data, report_name):
    """Export report data to CSV"""
    # Convert data to list of dictionaries
    if isinstance(data, dict):
        data = list(data.values())
    
    if not data:
        flash('No data to export.', 'warning')
        return redirect(url_for('main.reports'))
    
    # Create CSV in memory
    output = io.StringIO()
    
    # Get fieldnames from first item
    fieldnames = data[0].keys()
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    
    # Write header
    writer.writeheader()
    
    # Write data
    for row in data:
        # Convert objects to strings
        processed_row = {}
        for key, value in row.items():
            if hasattr(value, '__dict__'):
                processed_row[key] = str(value)
            else:
                processed_row[key] = value
        writer.writerow(processed_row)
    
    # Create response
    output.seek(0)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"{report_name}_{timestamp}.csv"
    
    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8')),
        mimetype='text/csv',
        as_attachment=True,
        download_name=filename
    )

@bp.route('/self-service')
@login_required
@role_required(['employee'])
def self_service():
    """Employee self-service portal"""
    # Get employee linked to current user
    employee = Employee.query.filter_by(user_id=current_user.id).first()
    
    if not employee:
        flash('Employee profile not found.', 'warning')
        return redirect(url_for('main.dashboard'))
    
    # Get payroll periods
    periods = PayrollPeriod.query.filter_by(status='processed').order_by(
        PayrollPeriod.start_date.desc()
    ).limit(10).all()
    
    # Get current month attendance
    today = date.today()
    start_of_month = date(today.year, today.month, 1)
    if today.month < 12:
        end_of_month = date(today.year, today.month + 1, 1) - timedelta(days=1)
    else:
        end_of_month = date(today.year, 12, 31)
    
    attendance = AttendanceRecord.query.filter(
        AttendanceRecord.employee_id == employee.id,
        AttendanceRecord.date >= start_of_month,
        AttendanceRecord.date <= end_of_month
    ).order_by(AttendanceRecord.date.desc()).all()
    
    return render_template('self_service/dashboard.html',
                         title='My Portal',
                         employee=employee,
                         periods=periods,
                         attendance=attendance)

@bp.route('/self-service/payslips')
@login_required
@role_required(['employee'])
def my_payslips():
    """Employee payslip history"""
    employee = Employee.query.filter_by(user_id=current_user.id).first()
    
    if not employee:
        flash('Employee profile not found.', 'warning')
        return redirect(url_for('main.self_service'))
    
    # Get payroll periods with transactions
    periods = PayrollPeriod.query.join(
        PayrollTransaction
    ).filter(
        PayrollTransaction.employee_id == employee.id,
        PayrollPeriod.status == 'processed'
    ).group_by(
        PayrollPeriod.id
    ).order_by(
        PayrollPeriod.start_date.desc()
    ).all()
    
    return render_template('self_service/payslips.html',
                         title='My Payslips',
                         employee=employee,
                         periods=periods)

@bp.route('/self-service/payslip/<int:period_id>')
@login_required
@role_required(['employee'])
def view_payslip(period_id):
    """View employee payslip"""
    employee = Employee.query.filter_by(user_id=current_user.id).first()
    
    if not employee:
        flash('Employee profile not found.', 'warning')
        return redirect(url_for('main.self_service'))
    
    # Get payroll transactions for this period
    transactions = PayrollTransaction.query.filter_by(
        employee_id=employee.id,
        period_id=period_id
    ).all()
    
    if not transactions:
        flash('Payslip not found for this period.', 'warning')
        return redirect(url_for('main.my_payslips'))
    
    period = transactions[0].payroll_period
    
    # Calculate totals
    earnings = [t for t in transactions if t.component.component_type == 'earning']
    deductions = [t for t in transactions if t.component.component_type == 'deduction']
    
    total_earnings = sum(e.amount for e in earnings)
    total_deductions = sum(d.amount for d in deductions)
    net_pay = total_earnings - total_deductions
    
    return render_template('self_service/payslip_detail.html',
                         title=f'Payslip - {period.period_name}',
                         employee=employee,
                         period=period,
                         earnings=earnings,
                         deductions=deductions,
                         totals={
                             'earnings': total_earnings,
                             'deductions': total_deductions,
                             'net_pay': net_pay
                         })

@bp.route('/self-service/payslip/<int:period_id>/download')
@login_required
@role_required(['employee'])
def download_payslip(period_id):
    """Download payslip as PDF"""
    employee = Employee.query.filter_by(user_id=current_user.id).first()
    
    if not employee:
        flash('Employee profile not found.', 'warning')
        return redirect(url_for('main.self_service'))
    
    # Get payroll transactions for this period
    transactions = PayrollTransaction.query.filter_by(
        employee_id=employee.id,
        period_id=period_id
    ).all()
    
    if not transactions:
        flash('Payslip not found for this period.', 'warning')
        return redirect(url_for('main.my_payslips'))
    
    period = transactions[0].payroll_period
    
    # For now, return a simple message since PDF service might not be implemented
    flash('PDF generation not yet implemented. Please view payslip online.', 'info')
    return redirect(url_for('main.view_payslip', period_id=period_id))

@bp.route('/self-service/profile', methods=['GET', 'POST'])
@login_required
@role_required(['employee'])
def my_profile():
    """Employee profile management"""
    employee = Employee.query.filter_by(user_id=current_user.id).first()
    
    if not employee:
        flash('Employee profile not found.', 'warning')
        return redirect(url_for('main.self_service'))
    
    form = EmployeeProfileForm(obj=employee)
    
    if form.validate_on_submit():
        # Update employee info (only allowed fields)
        employee.phone = form.phone.data or None
        employee.address = form.address.data or None
        employee.bank_account = form.bank_account.data or None
        employee.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        flash('Your profile has been updated!', 'success')
        return redirect(url_for('main.my_profile'))
    
    return render_template('self_service/profile.html',
                         title='My Profile',
                         employee=employee,
                         form=form)

@bp.route('/settings/departments')
@login_required
@role_required(['admin'])
def department_settings():
    """Department management settings"""
    departments = Department.query.order_by(Department.name).all()
    return render_template('settings/departments.html',
                         title='Department Settings',
                         departments=departments)

@bp.route('/settings/components')
@login_required
@role_required(['admin', 'payroll_manager'])
def component_settings():
    """Salary component settings"""
    components = SalaryComponent.query.order_by(
        SalaryComponent.component_type,
        SalaryComponent.name
    ).all()
    return render_template('settings/components.html',
                         title='Salary Component Settings',
                         components=components)

@bp.route('/settings/tax')
@login_required
@role_required(['admin', 'payroll_manager'])
def tax_config():
    """Tax configuration settings"""
    tax_configs = TaxConfig.query.order_by(
        TaxConfig.jurisdiction,
        TaxConfig.year.desc()
    ).all()
    return render_template('settings/tax.html',
                         title='Tax Configuration',
                         tax_configs=tax_configs)

# Error handlers
@bp.app_errorhandler(404)
def not_found_error(error):
    from flask import render_template
    return render_template('errors/404.html'), 404

@bp.app_errorhandler(500)
def internal_error(error):
    from flask import render_template
    db.session.rollback()
    return render_template('errors/500.html'), 500

@bp.app_errorhandler(403)
def forbidden_error(error):
    from flask import render_template
    return render_template('errors/403.html'), 403