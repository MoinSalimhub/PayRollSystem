from flask import Blueprint, request, jsonify, send_file
from flask_login import login_required, current_user
from datetime import datetime, date
import json
import csv
import io

from app import db
from app.models import Employee, Department, AttendanceRecord, PayrollTransaction, PayrollPeriod, SalaryComponent
from app.decorators import role_required

bp = Blueprint('employees_api', __name__)

@bp.route('', methods=['GET'])
@login_required
@role_required(['admin', 'payroll_manager'])
def get_employees():
    """Get list of employees with filtering and pagination"""
    # Get query parameters
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    department_id = request.args.get('department_id', type=int)
    status = request.args.get('status', 'active')
    search = request.args.get('search', '')
    
    # Build query
    query = Employee.query
    
    # Apply filters
    if department_id:
        query = query.filter_by(department_id=department_id)
    
    if status == 'active':
        query = query.filter_by(is_active=True)
    elif status == 'inactive':
        query = query.filter_by(is_active=False)
    
    if search:
        search_term = f'%{search}%'
        query = query.filter(
            db.or_(
                Employee.emp_code.like(search_term),
                Employee.first_name.like(search_term),
                Employee.last_name.like(search_term),
                Employee.email.like(search_term)
            )
        )
    
    # Get paginated results
    employees = query.order_by(
        Employee.last_name, 
        Employee.first_name
    ).paginate(page=page, per_page=per_page, error_out=False)
    
    # Get departments for filter
    departments = Department.query.order_by(Department.name).all()
    
    return jsonify({
        'employees': [{
            'id': emp.id,
            'emp_code': emp.emp_code,
            'first_name': emp.first_name,
            'last_name': emp.last_name,
            'full_name': emp.full_name,
            'email': emp.email,
            'department': {
                'id': emp.department.id if emp.department else None,
                'name': emp.department.name if emp.department else None
            },
            'hire_date': emp.hire_date.isoformat() if emp.hire_date else None,
            'salary_structure': emp.salary_structure,
            'base_salary': emp.base_salary,
            'is_active': emp.is_active
        } for emp in employees.items],
        'pagination': {
            'page': employees.page,
            'per_page': employees.per_page,
            'total': employees.total,
            'pages': employees.pages,
            'has_next': employees.has_next,
            'has_prev': employees.has_prev
        },
        'filters': {
            'departments': [{'id': d.id, 'name': d.name} for d in departments],
            'status_options': ['active', 'inactive', 'all']
        }
    })

@bp.route('/<int:employee_id>', methods=['GET', 'PUT', 'DELETE'])
@login_required
def manage_employee(employee_id):
    """Manage a specific employee"""
    employee = Employee.query.get_or_404(employee_id)
    
    # Check permissions for non-GET requests
    if request.method != 'GET':
        if current_user.role == 'employee' and current_user.id != employee.user_id:
            return jsonify({'error': 'Unauthorized'}), 403
        if not current_user.is_payroll_manager() and current_user.role != 'admin':
            return jsonify({'error': 'Unauthorized'}), 403
    
    if request.method == 'GET':
        # Get employee details
        return jsonify({
            'employee': {
                'id': employee.id,
                'emp_code': employee.emp_code,
                'first_name': employee.first_name,
                'last_name': employee.last_name,
                'full_name': employee.full_name,
                'email': employee.email,
                'phone': employee.phone,
                'address': employee.address,
                'hire_date': employee.hire_date.isoformat() if employee.hire_date else None,
                'department': {
                    'id': employee.department.id if employee.department else None,
                    'name': employee.department.name if employee.department else None
                },
                'salary_structure': employee.salary_structure,
                'base_salary': employee.base_salary,
                'bank_account': employee.bank_account,
                'tax_id': employee.tax_id,
                'is_active': employee.is_active,
                'salary_components': employee.get_salary_components_list(),
                'created_at': employee.created_at.isoformat() if employee.created_at else None,
                'updated_at': employee.updated_at.isoformat() if employee.updated_at else None
            }
        })
    
    elif request.method == 'PUT':
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        # Update employee fields
        update_fields = [
            'first_name', 'last_name', 'email', 'phone', 'address',
            'bank_account', 'tax_id', 'is_active'
        ]
        
        for field in update_fields:
            if field in data:
                setattr(employee, field, data[field] if data[field] not in ['', None] else None)
        
        # Update salary components if provided
        if 'salary_components' in data and isinstance(data['salary_components'], list):
            employee.salary_components = json.dumps(data['salary_components'])
        
        employee.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Employee updated successfully',
            'employee': {
                'id': employee.id,
                'emp_code': employee.emp_code,
                'full_name': employee.full_name,
                'is_active': employee.is_active
            }
        })
    
    elif request.method == 'DELETE':
        # Check if employee has payroll history
        has_payroll = PayrollTransaction.query.filter_by(employee_id=employee_id).first()
        
        if has_payroll:
            # Soft delete - mark as inactive
            employee.is_active = False
            if employee.user:
                employee.user.is_active = False
            db.session.commit()
            
            return jsonify({
                'success': True,
                'message': 'Employee deactivated (has payroll history)',
                'deactivated': True
            })
        else:
            # Hard delete
            db.session.delete(employee)
            if employee.user:
                db.session.delete(employee.user)
            db.session.commit()
            
            return jsonify({
                'success': True,
                'message': 'Employee deleted permanently',
                'deleted': True
            })

@bp.route('/<int:employee_id>/payslip')
@login_required
def get_payslip(employee_id):
    """Get payslip for an employee"""
    employee = Employee.query.get_or_404(employee_id)
    
    # Check permissions
    if current_user.role == 'employee' and current_user.id != employee.user_id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    period_id = request.args.get('period_id')
    
    if not period_id:
        return jsonify({'error': 'Period ID is required'}), 400
    
    # Get payroll transactions for this employee and period
    period = PayrollPeriod.query.get(period_id)
    if not period:
        return jsonify({'error': 'Period not found'}), 404
    
    transactions = PayrollTransaction.query.filter_by(
        employee_id=employee_id,
        period_id=period_id
    ).all()
    
    if not transactions:
        return jsonify({'error': 'No payslip found for this period'}), 404
    
    # Group transactions
    earnings = []
    deductions = []
    
    for trans in transactions:
        if trans.component.component_type == 'earning':
            earnings.append({
                'code': trans.component.code,
                'name': trans.component.name,
                'amount': trans.amount,
                'is_taxable': trans.component.is_taxable
            })
        else:
            deductions.append({
                'code': trans.component.code,
                'name': trans.component.name,
                'amount': trans.amount,
                'is_taxable': trans.component.is_taxable
            })
    
    # Calculate totals
    total_earnings = sum(e['amount'] for e in earnings)
    total_deductions = sum(d['amount'] for d in deductions)
    net_pay = total_earnings - total_deductions
    
    # Get taxable earnings
    taxable_earnings = sum(e['amount'] for e in earnings if e.get('is_taxable', True))
    
    # Get tax amount
    tax_transaction = next((t for t in transactions if t.component.code == 'TAX'), None)
    tax_amount = tax_transaction.amount if tax_transaction else 0
    
    payslip = {
        'employee': {
            'id': employee.id,
            'emp_code': employee.emp_code,
            'name': employee.full_name,
            'department': employee.department.name if employee.department else None,
            'position': employee.salary_structure.capitalize(),
            'bank_account': employee.bank_account,
            'tax_id': employee.tax_id
        },
        'period': {
            'id': period.id,
            'name': period.period_name,
            'start_date': period.start_date.isoformat(),
            'end_date': period.end_date.isoformat(),
            'pay_date': period.processed_at.isoformat() if period.processed_at else None
        },
        'earnings': earnings,
        'deductions': deductions,
        'totals': {
            'gross': total_earnings,
            'taxable': taxable_earnings,
            'tax': tax_amount,
            'total_deductions': total_deductions,
            'net_pay': net_pay
        },
        'currency': 'USD',
        'generated_at': datetime.utcnow().isoformat()
    }
    
    return jsonify(payslip)

@bp.route('/<int:employee_id>/attendance')
@login_required
def get_employee_attendance(employee_id):
    """Get attendance records for an employee"""
    employee = Employee.query.get_or_404(employee_id)
    
    # Check permissions
    if current_user.role == 'employee' and current_user.id != employee.user_id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    # Get date range
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    query = AttendanceRecord.query.filter_by(employee_id=employee_id)
    
    if start_date:
        try:
            start_date = datetime.fromisoformat(start_date.replace('Z', '+00:00')).date()
            query = query.filter(AttendanceRecord.date >= start_date)
        except ValueError:
            pass
    
    if end_date:
        try:
            end_date = datetime.fromisoformat(end_date.replace('Z', '+00:00')).date()
            query = query.filter(AttendanceRecord.date <= end_date)
        except ValueError:
            pass
    
    # Get records
    records = query.order_by(AttendanceRecord.date.desc()).all()
    
    # Calculate summary
    summary = {
        'total_days': len(records),
        'total_hours': sum(r.hours_worked for r in records),
        'overtime_hours': sum(r.overtime_hours for r in records),
        'leave_days': len([r for r in records if r.leave_type]),
        'average_hours': sum(r.hours_worked for r in records) / len(records) if records else 0
    }
    
    return jsonify({
        'employee': {
            'id': employee.id,
            'emp_code': employee.emp_code,
            'name': employee.full_name
        },
        'attendance': [{
            'id': r.id,
            'date': r.date.isoformat(),
            'hours_worked': r.hours_worked,
            'overtime_hours': r.overtime_hours,
            'leave_type': r.leave_type,
            'leave_hours': r.leave_hours,
            'remarks': r.remarks,
            'effective_hours': r.get_effective_hours()
        } for r in records],
        'summary': summary,
        'date_range': {
            'start_date': start_date.isoformat() if start_date else None,
            'end_date': end_date.isoformat() if end_date else None
        }
    })

@bp.route('/attendance/bulk-upload', methods=['POST'])
@login_required
@role_required(['admin', 'payroll_manager'])
def bulk_upload_attendance():
    """Bulk upload attendance records from CSV"""
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if not file.filename.lower().endswith('.csv'):
        return jsonify({'error': 'File must be CSV'}), 400
    
    try:
        # Read CSV file
        stream = io.StringIO(file.stream.read().decode("UTF8"), newline=None)
        csv_reader = csv.DictReader(stream)
        
        records_processed = 0
        records_updated = 0
        records_created = 0
        errors = []
        
        for row_num, row in enumerate(csv_reader, 2):  # Start from 2 (1 is header)
            try:
                # Validate required fields
                required_fields = ['emp_code', 'date', 'hours_worked']
                for field in required_fields:
                    if field not in row:
                        errors.append(f'Row {row_num}: Missing field "{field}"')
                        continue
                
                # Find employee
                employee = Employee.query.filter_by(emp_code=row['emp_code']).first()
                if not employee:
                    errors.append(f'Row {row_num}: Employee {row["emp_code"]} not found')
                    continue
                
                # Parse date
                try:
                    # Try multiple date formats
                    for fmt in ('%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y', '%Y/%m/%d'):
                        try:
                            record_date = datetime.strptime(row['date'], fmt).date()
                            break
                        except ValueError:
                            continue
                    else:
                        raise ValueError('Invalid date format')
                except ValueError:
                    errors.append(f'Row {row_num}: Invalid date format. Use YYYY-MM-DD')
                    continue
                
                # Parse hours
                try:
                    hours_worked = float(row['hours_worked'])
                    overtime_hours = float(row.get('overtime_hours', 0))
                    leave_hours = float(row.get('leave_hours', 0))
                except ValueError:
                    errors.append(f'Row {row_num}: Invalid numeric value for hours')
                    continue
                
                # Validate hours
                if hours_worked < 0 or overtime_hours < 0 or leave_hours < 0:
                    errors.append(f'Row {row_num}: Hours cannot be negative')
                    continue
                
                # Check for existing record
                existing = AttendanceRecord.query.filter_by(
                    employee_id=employee.id,
                    date=record_date
                ).first()
                
                if existing:
                    # Update existing record
                    existing.hours_worked = hours_worked
                    existing.overtime_hours = overtime_hours
                    existing.leave_hours = leave_hours
                    existing.leave_type = row.get('leave_type')
                    existing.remarks = row.get('remarks')
                    records_updated += 1
                else:
                    # Create new record
                    record = AttendanceRecord(
                        employee_id=employee.id,
                        date=record_date,
                        hours_worked=hours_worked,
                        overtime_hours=overtime_hours,
                        leave_hours=leave_hours,
                        leave_type=row.get('leave_type'),
                        remarks=row.get('remarks')
                    )
                    db.session.add(record)
                    records_created += 1
                
                records_processed += 1
                
            except Exception as e:
                errors.append(f'Row {row_num}: {str(e)}')
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'summary': {
                'total_processed': records_processed,
                'records_created': records_created,
                'records_updated': records_updated,
                'error_count': len(errors)
            },
            'errors': errors if errors else None,
            'message': f'Successfully processed {records_processed} records'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@bp.route('/<int:employee_id>/payroll-history')
@login_required
def get_payroll_history(employee_id):
    """Get payroll history for an employee"""
    employee = Employee.query.get_or_404(employee_id)
    
    # Check permissions
    if current_user.role == 'employee' and current_user.id != employee.user_id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    # Get payroll periods with transactions
    periods = PayrollPeriod.query.join(
        PayrollTransaction
    ).filter(
        PayrollTransaction.employee_id == employee_id,
        PayrollPeriod.status == 'processed'
    ).group_by(
        PayrollPeriod.id
    ).order_by(
        PayrollPeriod.start_date.desc()
    ).all()
    
    history = []
    
    for period in periods:
        # Get transactions for this period
        transactions = PayrollTransaction.query.filter_by(
            employee_id=employee_id,
            period_id=period.id
        ).all()
        
        # Calculate totals
        earnings = sum(t.amount for t in transactions if t.component.component_type == 'earning')
        deductions = sum(t.amount for t in transactions if t.component.component_type == 'deduction')
        net_pay = earnings - deductions
        
        history.append({
            'period': {
                'id': period.id,
                'name': period.period_name,
                'start_date': period.start_date.isoformat(),
                'end_date': period.end_date.isoformat(),
                'processed_at': period.processed_at.isoformat() if period.processed_at else None
            },
            'totals': {
                'gross': earnings,
                'deductions': deductions,
                'net_pay': net_pay
            },
            'transaction_count': len(transactions)
        })
    
    # Calculate summary
    if history:
        total_gross = sum(h['totals']['gross'] for h in history)
        total_net = sum(h['totals']['net_pay'] for h in history)
        average_gross = total_gross / len(history)
    else:
        total_gross = total_net = average_gross = 0
    
    return jsonify({
        'employee': {
            'id': employee.id,
            'emp_code': employee.emp_code,
            'name': employee.full_name
        },
        'history': history,
        'summary': {
            'total_periods': len(history),
            'total_gross': total_gross,
            'total_net': total_net,
            'average_gross': average_gross
        }
    })

@bp.route('/export')
@login_required
@role_required(['admin', 'payroll_manager'])
def export_employees():
    """Export employees to CSV"""
    # Get all active employees
    employees = Employee.query.filter_by(is_active=True).order_by(
        Employee.last_name, Employee.first_name
    ).all()
    
    # Create CSV in memory
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow([
        'Employee Code', 'First Name', 'Last Name', 'Email', 'Phone',
        'Department', 'Hire Date', 'Salary Structure', 'Base Salary',
        'Bank Account', 'Tax ID', 'Status'
    ])
    
    # Write data
    for emp in employees:
        writer.writerow([
            emp.emp_code,
            emp.first_name,
            emp.last_name,
            emp.email,
            emp.phone or '',
            emp.department.name if emp.department else '',
            emp.hire_date.isoformat() if emp.hire_date else '',
            emp.salary_structure,
            emp.base_salary,
            emp.bank_account or '',
            emp.tax_id or '',
            'Active' if emp.is_active else 'Inactive'
        ])
    
    # Create response
    output.seek(0)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"employees_export_{timestamp}.csv"
    
    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8')),
        mimetype='text/csv',
        as_attachment=True,
        download_name=filename
    )

@bp.route('/departments')
@login_required
def get_departments():
    """Get list of departments"""
    departments = Department.query.order_by(Department.name).all()
    
    return jsonify({
        'departments': [{
            'id': d.id,
            'code': d.code,
            'name': d.name,
            'cost_center': d.cost_center,
            'location': d.location,
            'employee_count': Employee.query.filter_by(department_id=d.id, is_active=True).count()
        } for d in departments]
    })