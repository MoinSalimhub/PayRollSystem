from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime, date, timedelta
import json

from app import db
from app.models import AttendanceRecord, Employee
from app.decorators import role_required

bp = Blueprint('attendance_api', __name__)

@bp.route('', methods=['GET'])
@login_required
def get_attendance():
    """Get attendance records with filtering"""
    # Check permissions
    employee_id = request.args.get('employee_id', type=int)
    
    if employee_id and current_user.role == 'employee':
        # Employees can only view their own attendance
        employee = Employee.query.filter_by(user_id=current_user.id).first()
        if not employee or employee.id != employee_id:
            return jsonify({'error': 'Unauthorized'}), 403
    
    # Build query
    query = AttendanceRecord.query
    
    if employee_id:
        query = query.filter_by(employee_id=employee_id)
    
    # Date filters
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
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
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 50, type=int)
    
    records = query.order_by(
        AttendanceRecord.date.desc()
    ).paginate(page=page, per_page=per_page, error_out=False)
    
    # Calculate summary
    if records.items:
        total_hours = sum(r.hours_worked for r in records.items)
        overtime_hours = sum(r.overtime_hours for r in records.items)
        leave_days = len([r for r in records.items if r.leave_type])
    else:
        total_hours = overtime_hours = leave_days = 0
    
    return jsonify({
        'attendance': [{
            'id': r.id,
            'employee_id': r.employee_id,
            'employee': {
                'id': r.employee.id,
                'emp_code': r.employee.emp_code,
                'name': r.employee.full_name
            },
            'date': r.date.isoformat(),
            'hours_worked': r.hours_worked,
            'overtime_hours': r.overtime_hours,
            'leave_type': r.leave_type,
            'leave_hours': r.leave_hours,
            'remarks': r.remarks,
            'effective_hours': r.get_effective_hours(),
            'created_at': r.created_at.isoformat() if r.created_at else None
        } for r in records.items],
        'summary': {
            'total_records': records.total,
            'total_hours': total_hours,
            'overtime_hours': overtime_hours,
            'leave_days': leave_days,
            'average_hours': total_hours / len(records.items) if records.items else 0
        },
        'pagination': {
            'page': records.page,
            'per_page': records.per_page,
            'total': records.total,
            'pages': records.pages,
            'has_next': records.has_next,
            'has_prev': records.has_prev
        }
    })

@bp.route('/<int:record_id>', methods=['GET', 'PUT', 'DELETE'])
@login_required
def manage_attendance_record(record_id):
    """Manage a specific attendance record"""
    record = AttendanceRecord.query.get_or_404(record_id)
    
    # Check permissions
    if current_user.role == 'employee':
        employee = Employee.query.filter_by(user_id=current_user.id).first()
        if not employee or employee.id != record.employee_id:
            return jsonify({'error': 'Unauthorized'}), 403
    elif not current_user.is_payroll_manager():
        return jsonify({'error': 'Unauthorized'}), 403
    
    if request.method == 'GET':
        return jsonify({
            'record': {
                'id': record.id,
                'employee_id': record.employee_id,
                'employee': {
                    'id': record.employee.id,
                    'emp_code': record.employee.emp_code,
                    'name': record.employee.full_name
                },
                'date': record.date.isoformat(),
                'hours_worked': record.hours_worked,
                'overtime_hours': record.overtime_hours,
                'leave_type': record.leave_type,
                'leave_hours': record.leave_hours,
                'remarks': record.remarks,
                'effective_hours': record.get_effective_hours(),
                'created_at': record.created_at.isoformat() if record.created_at else None
            }
        })
    
    elif request.method == 'PUT':
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        # Validate data
        if 'hours_worked' in data:
            try:
                hours_worked = float(data['hours_worked'])
                if hours_worked < 0:
                    return jsonify({'error': 'Hours worked cannot be negative'}), 400
                record.hours_worked = hours_worked
            except ValueError:
                return jsonify({'error': 'Invalid hours worked value'}), 400
        
        if 'overtime_hours' in data:
            try:
                overtime_hours = float(data['overtime_hours'])
                if overtime_hours < 0:
                    return jsonify({'error': 'Overtime hours cannot be negative'}), 400
                record.overtime_hours = overtime_hours
            except ValueError:
                return jsonify({'error': 'Invalid overtime hours value'}), 400
        
        if 'leave_hours' in data:
            try:
                leave_hours = float(data['leave_hours'])
                if leave_hours < 0:
                    return jsonify({'error': 'Leave hours cannot be negative'}), 400
                record.leave_hours = leave_hours
            except ValueError:
                return jsonify({'error': 'Invalid leave hours value'}), 400
        
        if 'leave_type' in data:
            record.leave_type = data['leave_type'] if data['leave_type'] not in ['', None] else None
        
        if 'remarks' in data:
            record.remarks = data['remarks'] if data['remarks'] not in ['', None] else None
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Attendance record updated',
            'record': {
                'id': record.id,
                'date': record.date.isoformat(),
                'hours_worked': record.hours_worked,
                'effective_hours': record.get_effective_hours()
            }
        })
    
    elif request.method == 'DELETE':
        db.session.delete(record)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Attendance record deleted'
        })

@bp.route('/bulk', methods=['POST'])
@login_required
@role_required(['admin', 'payroll_manager'])
def bulk_manage_attendance():
    """Bulk create/update attendance records"""
    data = request.get_json()
    
    if not data or 'records' not in data:
        return jsonify({'error': 'No records provided'}), 400
    
    records = data['records']
    operation = data.get('operation', 'create')  # 'create' or 'update'
    
    if not isinstance(records, list):
        return jsonify({'error': 'Records must be a list'}), 400
    
    results = {
        'success': [],
        'failed': [],
        'created': 0,
        'updated': 0
    }
    
    for i, record_data in enumerate(records):
        try:
            # Validate required fields
            required_fields = ['employee_id', 'date', 'hours_worked']
            for field in required_fields:
                if field not in record_data:
                    raise ValueError(f'Missing required field: {field}')
            
            employee_id = record_data['employee_id']
            date_str = record_data['date']
            
            # Parse date
            try:
                record_date = datetime.fromisoformat(date_str.replace('Z', '+00:00')).date()
            except ValueError:
                # Try different formats
                for fmt in ('%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y'):
                    try:
                        record_date = datetime.strptime(date_str, fmt).date()
                        break
                    except ValueError:
                        continue
                else:
                    raise ValueError('Invalid date format. Use YYYY-MM-DD')
            
            # Validate hours
            hours_worked = float(record_data['hours_worked'])
            if hours_worked < 0:
                raise ValueError('Hours worked cannot be negative')
            
            overtime_hours = float(record_data.get('overtime_hours', 0))
            if overtime_hours < 0:
                raise ValueError('Overtime hours cannot be negative')
            
            leave_hours = float(record_data.get('leave_hours', 0))
            if leave_hours < 0:
                raise ValueError('Leave hours cannot be negative')
            
            # Check if employee exists
            employee = Employee.query.get(employee_id)
            if not employee:
                raise ValueError(f'Employee with ID {employee_id} not found')
            
            # Check for existing record
            existing = AttendanceRecord.query.filter_by(
                employee_id=employee_id,
                date=record_date
            ).first()
            
            if existing and operation == 'update':
                # Update existing record
                existing.hours_worked = hours_worked
                existing.overtime_hours = overtime_hours
                existing.leave_hours = leave_hours
                existing.leave_type = record_data.get('leave_type')
                existing.remarks = record_data.get('remarks')
                results['updated'] += 1
                
                results['success'].append({
                    'index': i,
                    'employee_id': employee_id,
                    'date': record_date.isoformat(),
                    'operation': 'updated',
                    'record_id': existing.id
                })
                
            elif not existing or operation == 'create':
                # Create new record
                record = AttendanceRecord(
                    employee_id=employee_id,
                    date=record_date,
                    hours_worked=hours_worked,
                    overtime_hours=overtime_hours,
                    leave_hours=leave_hours,
                    leave_type=record_data.get('leave_type'),
                    remarks=record_data.get('remarks')
                )
                db.session.add(record)
                results['created'] += 1
                
                # Get the ID after flush
                db.session.flush()
                
                results['success'].append({
                    'index': i,
                    'employee_id': employee_id,
                    'date': record_date.isoformat(),
                    'operation': 'created',
                    'record_id': record.id
                })
            
        except Exception as e:
            results['failed'].append({
                'index': i,
                'employee_id': record_data.get('employee_id'),
                'date': record_data.get('date'),
                'error': str(e)
            })
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'results': results,
        'summary': {
            'total_processed': len(records),
            'successful': len(results['success']),
            'failed': len(results['failed']),
            'created': results['created'],
            'updated': results['updated']
        }
    })

@bp.route('/summary', methods=['GET'])
@login_required
def get_attendance_summary():
    """Get attendance summary for a period"""
    # Get parameters
    employee_id = request.args.get('employee_id', type=int)
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    group_by = request.args.get('group_by', 'employee')  # 'employee', 'department', 'date'
    
    # Check permissions
    if employee_id and current_user.role == 'employee':
        employee = Employee.query.filter_by(user_id=current_user.id).first()
        if not employee or employee.id != employee_id:
            return jsonify({'error': 'Unauthorized'}), 403
    
    # Build query
    query = AttendanceRecord.query
    
    if employee_id:
        query = query.filter_by(employee_id=employee_id)
    
    # Parse dates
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
    
    # If no dates provided, use current month
    if not start_date or not end_date:
        today = date.today()
        start_date = date(today.year, today.month, 1)
        if today.month == 12:
            end_date = date(today.year, 12, 31)
        else:
            end_date = date(today.year, today.month + 1, 1) - timedelta(days=1)
        
        query = query.filter(
            AttendanceRecord.date >= start_date,
            AttendanceRecord.date <= end_date
        )
    
    records = query.all()
    
    if group_by == 'employee':
        # Group by employee
        summary = {}
        for record in records:
            emp_id = record.employee_id
            if emp_id not in summary:
                summary[emp_id] = {
                    'employee': {
                        'id': record.employee.id,
                        'emp_code': record.employee.emp_code,
                        'name': record.employee.full_name,
                        'department': record.employee.department.name if record.employee.department else None
                    },
                    'total_hours': 0,
                    'overtime_hours': 0,
                    'leave_hours': 0,
                    'record_count': 0,
                    'days_worked': set()
                }
            
            summary[emp_id]['total_hours'] += record.hours_worked
            summary[emp_id]['overtime_hours'] += record.overtime_hours
            summary[emp_id]['leave_hours'] += record.leave_hours
            summary[emp_id]['record_count'] += 1
            summary[emp_id]['days_worked'].add(record.date)
        
        # Convert sets to counts
        for emp_id, data in summary.items():
            data['days_worked'] = len(data['days_worked'])
            data['average_hours'] = data['total_hours'] / data['record_count'] if data['record_count'] > 0 else 0
        
        summary_data = list(summary.values())
        
    elif group_by == 'department':
        # Group by department
        summary = {}
        for record in records:
            dept_id = record.employee.department_id if record.employee.department else 0
            dept_name = record.employee.department.name if record.employee.department else 'No Department'
            
            if dept_id not in summary:
                summary[dept_id] = {
                    'department': {
                        'id': dept_id,
                        'name': dept_name
                    },
                    'employee_count': 0,
                    'total_hours': 0,
                    'overtime_hours': 0,
                    'record_count': 0,
                    'employees': set()
                }
            
            summary[dept_id]['total_hours'] += record.hours_worked
            summary[dept_id]['overtime_hours'] += record.overtime_hours
            summary[dept_id]['record_count'] += 1
            summary[dept_id]['employees'].add(record.employee_id)
        
        # Convert sets to counts
        for dept_id, data in summary.items():
            data['employee_count'] = len(data['employees'])
            data['average_hours_per_employee'] = data['total_hours'] / data['employee_count'] if data['employee_count'] > 0 else 0
            del data['employees']
        
        summary_data = list(summary.values())
        
    else:  # group_by == 'date'
        # Group by date
        summary = {}
        for record in records:
            date_str = record.date.isoformat()
            if date_str not in summary:
                summary[date_str] = {
                    'date': date_str,
                    'total_hours': 0,
                    'overtime_hours': 0,
                    'employee_count': 0,
                    'employees': set()
                }
            
            summary[date_str]['total_hours'] += record.hours_worked
            summary[date_str]['overtime_hours'] += record.overtime_hours
            summary[date_str]['employees'].add(record.employee_id)
        
        # Convert sets to counts
        for date_str, data in summary.items():
            data['employee_count'] = len(data['employees'])
            data['average_hours_per_employee'] = data['total_hours'] / data['employee_count'] if data['employee_count'] > 0 else 0
            del data['employees']
        
        # Sort by date
        summary_data = sorted(summary.values(), key=lambda x: x['date'])
    
    # Calculate overall totals
    overall_totals = {
        'total_records': len(records),
        'total_hours': sum(record.hours_worked for record in records),
        'total_overtime': sum(record.overtime_hours for record in records),
        'unique_employees': len(set(record.employee_id for record in records))
    }
    
    if start_date and end_date:
        overall_totals['date_range'] = {
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat(),
            'days': (end_date - start_date).days + 1
        }
    
    return jsonify({
        'summary': summary_data,
        'overall_totals': overall_totals,
        'group_by': group_by
    })

@bp.route('/missing', methods=['GET'])
@login_required
@role_required(['admin', 'payroll_manager'])
def get_missing_attendance():
    """Identify missing attendance records for a period"""
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    if not start_date or not end_date:
        return jsonify({'error': 'Start date and end date are required'}), 400
    
    try:
        start_date = datetime.fromisoformat(start_date.replace('Z', '+00:00')).date()
        end_date = datetime.fromisoformat(end_date.replace('Z', '+00:00')).date()
    except ValueError:
        return jsonify({'error': 'Invalid date format. Use YYYY-MM-DD'}), 400
    
    # Get all active employees
    employees = Employee.query.filter_by(is_active=True).all()
    
    missing_records = []
    
    for employee in employees:
        # Get attendance records for this employee in the date range
        existing_records = AttendanceRecord.query.filter(
            AttendanceRecord.employee_id == employee.id,
            AttendanceRecord.date >= start_date,
            AttendanceRecord.date <= end_date
        ).all()
        
        existing_dates = set(record.date for record in existing_records)
        
        # Check each date in the range
        current_date = start_date
        while current_date <= end_date:
            # Skip weekends (optional - could be configurable)
            if current_date.weekday() < 5:  # 0-4 = Monday-Friday
                if current_date not in existing_dates:
                    missing_records.append({
                        'employee_id': employee.id,
                        'emp_code': employee.emp_code,
                        'name': employee.full_name,
                        'department': employee.department.name if employee.department else None,
                        'date': current_date.isoformat(),
                        'day_of_week': current_date.strftime('%A')
                    })
            
            current_date += timedelta(days=1)
    
    # Sort by date then employee name
    missing_records.sort(key=lambda x: (x['date'], x['name']))
    
    return jsonify({
        'missing_records': missing_records,
        'summary': {
            'total_missing': len(missing_records),
            'date_range': {
                'start_date': start_date.isoformat(),
                'end_date': end_date.isoformat(),
                'days': (end_date - start_date).days + 1
            },
            'employee_count': len(employees)
        }
    })