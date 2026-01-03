from flask import Blueprint, request, jsonify, current_app
from flask_login import login_required, current_user
from datetime import datetime, date
import json

from app import db
from app.models import PayrollPeriod, Employee, PayrollTransaction, SalaryComponent, AttendanceRecord
from app.payroll_calculator import PayrollCalculator
from app.decorators import role_required

bp = Blueprint('payroll_api', __name__)

@bp.route('/calculate', methods=['POST'])
@login_required
@role_required(['admin', 'payroll_manager'])
def calculate_payroll():
    """Calculate payroll for a period"""
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    period_id = data.get('period_id')
    employee_ids = data.get('employee_ids')
    
    if not period_id:
        return jsonify({'error': 'Period ID is required'}), 400
    
    period = PayrollPeriod.query.get(period_id)
    if not period:
        return jsonify({'error': 'Payroll period not found'}), 404
    
    if period.is_locked():
        return jsonify({'error': 'Payroll period is already processed'}), 400
    
    # Get tax configuration
    from app.models import TaxConfig
    tax_config = TaxConfig.query.filter_by(
        jurisdiction='US-Federal',
        year=date.today().year
    ).first()
    
    if not tax_config:
        return jsonify({'error': 'Tax configuration not found'}), 404
    
    # Get employees to process
    if employee_ids:
        employees = Employee.query.filter(
            Employee.id.in_(employee_ids),
            Employee.is_active == True
        ).all()
    else:
        employees = Employee.query.filter_by(is_active=True).all()
    
    preview_data = []
    errors = []
    
    for employee in employees:
        try:
            # Get attendance data
            attendance_records = AttendanceRecord.query.filter(
                AttendanceRecord.employee_id == employee.id,
                AttendanceRecord.date >= period.start_date,
                AttendanceRecord.date <= period.end_date
            ).all()
            
            # Calculate gross salary
            gross_breakdown = PayrollCalculator.calculate_gross_salary(
                employee, period.start_date, period.end_date, attendance_records
            )
            
            # Calculate net salary
            net_breakdown = PayrollCalculator.calculate_net_salary(
                gross_breakdown, tax_config
            )
            
            preview_data.append({
                'employee_id': employee.id,
                'emp_code': employee.emp_code,
                'name': employee.full_name,
                'department': employee.department.name if employee.department else None,
                'salary_structure': employee.salary_structure,
                'base_salary': employee.base_salary,
                'gross_salary': net_breakdown['gross_salary'],
                'taxable_income': net_breakdown['taxable_income'],
                'tax_amount': net_breakdown['tax_amount'],
                'deductions': net_breakdown['total_deductions'],
                'net_pay': net_breakdown['net_pay'],
                'breakdown': net_breakdown,
                'attendance_summary': {
                    'total_hours': sum(r.hours_worked for r in attendance_records),
                    'overtime_hours': sum(r.overtime_hours for r in attendance_records),
                    'days_recorded': len(attendance_records)
                }
            })
            
        except Exception as e:
            errors.append({
                'employee_id': employee.id,
                'emp_code': employee.emp_code,
                'name': employee.full_name,
                'error': str(e)
            })
    
    # Calculate totals
    totals = {
        'total_gross': sum(item['gross_salary'] for item in preview_data),
        'total_tax': sum(item['tax_amount'] for item in preview_data),
        'total_deductions': sum(item['deductions'] for item in preview_data),
        'total_net': sum(item['net_pay'] for item in preview_data),
        'employee_count': len(preview_data)
    }
    
    return jsonify({
        'period': {
            'id': period.id,
            'name': period.period_name,
            'start_date': period.start_date.isoformat(),
            'end_date': period.end_date.isoformat(),
            'status': period.status
        },
        'preview': preview_data,
        'totals': totals,
        'errors': errors,
        'has_errors': len(errors) > 0
    })

@bp.route('/process', methods=['POST'])
@login_required
@role_required(['admin', 'payroll_manager'])
def process_payroll():
    """Process and lock payroll for a period"""
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    period_id = data.get('period_id')
    employee_ids = data.get('employee_ids')
    force = data.get('force', False)
    
    if not period_id:
        return jsonify({'error': 'Period ID is required'}), 400
    
    period = PayrollPeriod.query.get(period_id)
    if not period:
        return jsonify({'error': 'Payroll period not found'}), 404
    
    if period.is_locked() and not force:
        return jsonify({'error': 'Payroll period is already processed'}), 400
    
    try:
        # Process payroll
        results = PayrollCalculator.process_payroll_batch(period_id, employee_ids)
        
        if 'error' in results:
            return jsonify({'error': results['error']}), 400
        
        # Update period status
        period.status = 'processed'
        period.processed_at = datetime.utcnow()
        period.processed_by = current_user.id
        period.total_amount = results['total_amount']
        period.employee_count = results['total_processed']
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Payroll processed successfully for {results["total_processed"]} employees',
            'results': {
                'total_processed': results['total_processed'],
                'total_amount': results['total_amount'],
                'success_count': len(results['success']),
                'failed_count': len(results['failed'])
            },
            'period': {
                'id': period.id,
                'name': period.period_name,
                'status': period.status,
                'processed_at': period.processed_at.isoformat()
            }
        })
        
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f'Payroll processing error: {str(e)}')
        return jsonify({'error': str(e)}), 500

@bp.route('/report/<int:period_id>')
@login_required
@role_required(['admin', 'payroll_manager'])
def get_payroll_report(period_id):
    """Get payroll report for a period"""
    period = PayrollPeriod.query.get(period_id)
    if not period:
        return jsonify({'error': 'Period not found'}), 404
    
    # Get all transactions for this period
    transactions = PayrollTransaction.query.filter_by(period_id=period_id).all()
    
    # Group by employee
    employee_data = {}
    component_summary = {}
    
    for trans in transactions:
        emp_id = trans.employee_id
        
        if emp_id not in employee_data:
            employee = trans.employee
            employee_data[emp_id] = {
                'employee': {
                    'id': employee.id,
                    'emp_code': employee.emp_code,
                    'name': employee.full_name,
                    'department': employee.department.name if employee.department else None
                },
                'components': {},
                'total_earnings': 0,
                'total_deductions': 0,
                'net_pay': 0
            }
        
        component_data = employee_data[emp_id]['components']
        component_code = trans.component.code
        
        # Add to employee component breakdown
        if component_code not in component_data:
            component_data[component_code] = {
                'name': trans.component.name,
                'type': trans.component.component_type,
                'amount': 0
            }
        
        component_data[component_code]['amount'] += trans.amount
        
        # Add to component summary
        if component_code not in component_summary:
            component_summary[component_code] = {
                'name': trans.component.name,
                'type': trans.component.component_type,
                'total': 0
            }
        
        component_summary[component_code]['total'] += trans.amount
        
        # Update employee totals
        if trans.component.component_type == 'earning':
            employee_data[emp_id]['total_earnings'] += trans.amount
        else:
            employee_data[emp_id]['total_deductions'] += trans.amount
    
    # Calculate net pay for each employee
    for emp_id, data in employee_data.items():
        data['net_pay'] = data['total_earnings'] - data['total_deductions']
    
    # Calculate totals
    totals = {
        'total_gross': sum(data['total_earnings'] for data in employee_data.values()),
        'total_deductions': sum(data['total_deductions'] for data in employee_data.values()),
        'total_net': sum(data['net_pay'] for data in employee_data.values()),
        'employee_count': len(employee_data),
        'component_summary': component_summary
    }
    
    # Get department breakdown
    department_breakdown = {}
    for emp_id, data in employee_data.items():
        dept_name = data['employee']['department'] or 'No Department'
        if dept_name not in department_breakdown:
            department_breakdown[dept_name] = {
                'employee_count': 0,
                'total_gross': 0,
                'total_net': 0
            }
        
        department_breakdown[dept_name]['employee_count'] += 1
        department_breakdown[dept_name]['total_gross'] += data['total_earnings']
        department_breakdown[dept_name]['total_net'] += data['net_pay']
    
    return jsonify({
        'period': {
            'id': period.id,
            'name': period.period_name,
            'start_date': period.start_date.isoformat(),
            'end_date': period.end_date.isoformat(),
            'status': period.status,
            'processed_at': period.processed_at.isoformat() if period.processed_at else None,
            'processed_by': period.processed_by,
            'total_amount': period.total_amount,
            'employee_count': period.employee_count
        },
        'employees': list(employee_data.values()),
        'totals': totals,
        'department_breakdown': department_breakdown
    })

@bp.route('/periods', methods=['GET', 'POST'])
@login_required
@role_required(['admin', 'payroll_manager'])
def manage_periods():
    """Manage payroll periods"""
    if request.method == 'GET':
        # Get all periods
        periods = PayrollPeriod.query.order_by(
            PayrollPeriod.start_date.desc()
        ).all()
        
        return jsonify({
            'periods': [{
                'id': p.id,
                'name': p.period_name,
                'start_date': p.start_date.isoformat(),
                'end_date': p.end_date.isoformat(),
                'status': p.status,
                'employee_count': p.employee_count,
                'total_amount': p.total_amount,
                'processed_at': p.processed_at.isoformat() if p.processed_at else None
            } for p in periods]
        })
    
    else:  # POST
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        period_name = data.get('period_name')
        start_date = data.get('start_date')
        end_date = data.get('end_date')
        
        if not all([period_name, start_date, end_date]):
            return jsonify({'error': 'Missing required fields'}), 400
        
        try:
            start_date = datetime.fromisoformat(start_date.replace('Z', '+00:00')).date()
            end_date = datetime.fromisoformat(end_date.replace('Z', '+00:00')).date()
        except ValueError:
            return jsonify({'error': 'Invalid date format. Use ISO format (YYYY-MM-DD)'}), 400
        
        # Check for overlapping periods
        overlapping = PayrollPeriod.query.filter(
            PayrollPeriod.start_date <= end_date,
            PayrollPeriod.end_date >= start_date
        ).first()
        
        if overlapping:
            return jsonify({
                'error': 'Period overlaps with existing period',
                'overlapping_period': {
                    'id': overlapping.id,
                    'name': overlapping.period_name,
                    'start_date': overlapping.start_date.isoformat(),
                    'end_date': overlapping.end_date.isoformat()
                }
            }), 400
        
        # Create new period
        period = PayrollPeriod(
            period_name=period_name,
            start_date=start_date,
            end_date=end_date,
            status='draft'
        )
        
        db.session.add(period)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'period': {
                'id': period.id,
                'name': period.period_name,
                'start_date': period.start_date.isoformat(),
                'end_date': period.end_date.isoformat(),
                'status': period.status
            }
        })

@bp.route('/periods/<int:period_id>', methods=['GET', 'PUT', 'DELETE'])
@login_required
@role_required(['admin', 'payroll_manager'])
def manage_period(period_id):
    """Manage a specific payroll period"""
    period = PayrollPeriod.query.get_or_404(period_id)
    
    if request.method == 'GET':
        return jsonify({
            'period': {
                'id': period.id,
                'name': period.period_name,
                'start_date': period.start_date.isoformat(),
                'end_date': period.end_date.isoformat(),
                'status': period.status,
                'employee_count': period.employee_count,
                'total_amount': period.total_amount,
                'processed_at': period.processed_at.isoformat() if period.processed_at else None,
                'processed_by': period.processed_by
            }
        })
    
    elif request.method == 'PUT':
        if period.is_locked():
            return jsonify({'error': 'Cannot modify a processed payroll period'}), 400
        
        data = request.get_json()
        
        if 'status' in data:
            new_status = data['status']
            if new_status not in ['draft', 'processing', 'processed', 'paid']:
                return jsonify({'error': 'Invalid status'}), 400
            
            period.status = new_status
            
            if new_status == 'processed':
                period.processed_at = datetime.utcnow()
                period.processed_by = current_user.id
        
        if 'period_name' in data:
            period.period_name = data['period_name']
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'period': {
                'id': period.id,
                'name': period.period_name,
                'status': period.status
            }
        })
    
    elif request.method == 'DELETE':
        if period.is_locked():
            return jsonify({'error': 'Cannot delete a processed payroll period'}), 400
        
        # Delete associated transactions
        PayrollTransaction.query.filter_by(period_id=period_id).delete()
        
        db.session.delete(period)
        db.session.commit()
        
        return jsonify({'success': True, 'message': 'Payroll period deleted'})

@bp.route('/validate-attendance/<int:period_id>')
@login_required
@role_required(['admin', 'payroll_manager'])
def validate_attendance(period_id):
    """Validate attendance data for a payroll period"""
    period = PayrollPeriod.query.get_or_404(period_id)
    
    # Get active employees
    employees = Employee.query.filter_by(is_active=True).all()
    
    validation_results = []
    errors = []
    warnings = []
    
    for employee in employees:
        # Get attendance records for the period
        attendance_records = AttendanceRecord.query.filter(
            AttendanceRecord.employee_id == employee.id,
            AttendanceRecord.date >= period.start_date,
            AttendanceRecord.date <= period.end_date
        ).all()
        
        # Check for missing attendance
        if not attendance_records:
            warnings.append({
                'employee_id': employee.id,
                'emp_code': employee.emp_code,
                'name': employee.full_name,
                'message': 'No attendance records found for this period'
            })
            continue
        
        # Calculate total days in period
        days_in_period = (period.end_date - period.start_date).days + 1
        
        # Check for incomplete attendance
        recorded_days = len(set(r.date for r in attendance_records))
        missing_days = days_in_period - recorded_days
        
        if missing_days > 0:
            warnings.append({
                'employee_id': employee.id,
                'emp_code': employee.emp_code,
                'name': employee.full_name,
                'message': f'Missing attendance for {missing_days} day(s)'
            })
        
        # Check for negative hours
        negative_hours = any(r.hours_worked < 0 for r in attendance_records)
        if negative_hours:
            errors.append({
                'employee_id': employee.id,
                'emp_code': employee.emp_code,
                'name': employee.full_name,
                'message': 'Negative hours found in attendance records'
            })
        
        # Check for excessive hours
        total_hours = sum(r.hours_worked for r in attendance_records)
        if total_hours > (days_in_period * 24):
            errors.append({
                'employee_id': employee.id,
                'emp_code': employee.emp_code,
                'name': employee.full_name,
                'message': f'Total hours ({total_hours}) exceed possible hours in period'
            })
        
        validation_results.append({
            'employee_id': employee.id,
            'emp_code': employee.emp_code,
            'name': employee.full_name,
            'recorded_days': recorded_days,
            'total_days': days_in_period,
            'total_hours': total_hours,
            'overtime_hours': sum(r.overtime_hours for r in attendance_records),
            'has_errors': negative_hours or total_hours > (days_in_period * 24)
        })
    
    return jsonify({
        'period': {
            'id': period.id,
            'name': period.period_name,
            'start_date': period.start_date.isoformat(),
            'end_date': period.end_date.isoformat(),
            'days_in_period': days_in_period
        },
        'validation_results': validation_results,
        'errors': errors,
        'warnings': warnings,
        'summary': {
            'total_employees': len(employees),
            'employees_with_attendance': len([r for r in validation_results if r['recorded_days'] > 0]),
            'total_errors': len(errors),
            'total_warnings': len(warnings)
        }
    })