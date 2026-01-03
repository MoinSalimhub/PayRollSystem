from flask import Blueprint, request, jsonify, send_file
from flask_login import login_required, current_user
from datetime import datetime, date, timedelta
import json
import csv
import io

from app import db
from app.models import Employee, Department, PayrollPeriod, PayrollTransaction, SalaryComponent
from app.decorators import role_required
from app.payroll_calculator import PayrollCalculator

bp = Blueprint('reports_api', __name__)

@bp.route('/payroll-register', methods=['GET', 'POST'])
@login_required
@role_required(['admin', 'payroll_manager'])
def payroll_register():
    """Generate payroll register report"""
    if request.method == 'GET':
        # Return filter options
        departments = Department.query.order_by(Department.name).all()
        
        # Get available payroll periods
        periods = PayrollPeriod.query.filter(
            PayrollPeriod.status == 'processed'
        ).order_by(PayrollPeriod.start_date.desc()).limit(12).all()
        
        return jsonify({
            'filters': {
                'departments': [{'id': d.id, 'name': d.name} for d in departments],
                'periods': [{
                    'id': p.id,
                    'name': p.period_name,
                    'start_date': p.start_date.isoformat(),
                    'end_date': p.end_date.isoformat()
                } for p in periods]
            }
        })
    
    else:  # POST
        data = request.get_json() or request.form
        
        # Get filters
        period_id = data.get('period_id')
        department_id = data.get('department_id', type=int)
        start_date = data.get('start_date')
        end_date = data.get('end_date')
        format = data.get('format', 'json')
        
        # Build query
        query = PayrollTransaction.query.join(
            PayrollPeriod
        ).join(
            Employee
        ).join(
            SalaryComponent
        ).filter(
            PayrollPeriod.status == 'processed'
        )
        
        if period_id:
            query = query.filter(PayrollPeriod.id == period_id)
            period = PayrollPeriod.query.get(period_id)
            if period:
                start_date = period.start_date
                end_date = period.end_date
        elif start_date and end_date:
            try:
                start_date = datetime.fromisoformat(start_date.replace('Z', '+00:00')).date()
                end_date = datetime.fromisoformat(end_date.replace('Z', '+00:00')).date()
                query = query.filter(
                    PayrollPeriod.start_date >= start_date,
                    PayrollPeriod.end_date <= end_date
                )
            except ValueError:
                return jsonify({'error': 'Invalid date format'}), 400
        
        if department_id:
            query = query.filter(Employee.department_id == department_id)
        
        transactions = query.order_by(
            PayrollPeriod.start_date.desc(),
            Employee.last_name,
            Employee.first_name
        ).all()
        
        # Group by employee and period
        report_data = {}
        for trans in transactions:
            key = f"{trans.employee_id}-{trans.period_id}"
            if key not in report_data:
                report_data[key] = {
                    'employee': {
                        'id': trans.employee.id,
                        'emp_code': trans.employee.emp_code,
                        'name': trans.employee.full_name,
                        'department': trans.employee.department.name if trans.employee.department else None
                    },
                    'period': {
                        'id': trans.payroll_period.id,
                        'name': trans.payroll_period.period_name,
                        'start_date': trans.payroll_period.start_date.isoformat(),
                        'end_date': trans.payroll_period.end_date.isoformat()
                    },
                    'earnings': 0,
                    'deductions': 0,
                    'components': {}
                }
            
            if trans.component.component_type == 'earning':
                report_data[key]['earnings'] += trans.amount
            else:
                report_data[key]['deductions'] += trans.amount
            
            component_code = trans.component.code
            if component_code not in report_data[key]['components']:
                report_data[key]['components'][component_code] = {
                    'name': trans.component.name,
                    'type': trans.component.component_type,
                    'amount': 0
                }
            report_data[key]['components'][component_code]['amount'] += trans.amount
        
        # Calculate totals
        totals = {
            'total_earnings': sum(item['earnings'] for item in report_data.values()),
            'total_deductions': sum(item['deductions'] for item in report_data.values()),
            'total_net': sum(item['earnings'] - item['deductions'] for item in report_data.values()),
            'employee_count': len(report_data),
            'period_count': len(set(item['period']['id'] for item in report_data.values()))
        }
        
        # Get component summary
        component_summary = {}
        for item in report_data.values():
            for code, comp in item['components'].items():
                if code not in component_summary:
                    component_summary[code] = {
                        'name': comp['name'],
                        'type': comp['type'],
                        'total': 0
                    }
                component_summary[code]['total'] += comp['amount']
        
        totals['component_summary'] = component_summary
        
        if format == 'csv':
            return export_payroll_register_csv(report_data.values(), totals)
        else:
            return jsonify({
                'report': 'payroll_register',
                'data': list(report_data.values()),
                'totals': totals,
                'generated_at': datetime.utcnow().isoformat()
            })

def export_payroll_register_csv(data, totals):
    """Export payroll register to CSV"""
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow([
        'Period', 'Employee Code', 'Employee Name', 'Department',
        'Earnings', 'Deductions', 'Net Pay'
    ])
    
    # Write data
    for item in data:
        writer.writerow([
            item['period']['name'],
            item['employee']['emp_code'],
            item['employee']['name'],
            item['employee']['department'] or '',
            f"{item['earnings']:.2f}",
            f"{item['deductions']:.2f}",
            f"{item['earnings'] - item['deductions']:.2f}"
        ])
    
    # Write totals
    writer.writerow([])
    writer.writerow(['TOTALS:', '', '', '',
                    f"{totals['total_earnings']:.2f}",
                    f"{totals['total_deductions']:.2f}",
                    f"{totals['total_net']:.2f}"])
    
    output.seek(0)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"payroll_register_{timestamp}.csv"
    
    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8')),
        mimetype='text/csv',
        as_attachment=True,
        download_name=filename
    )

@bp.route('/tax-summary', methods=['GET', 'POST'])
@login_required
@role_required(['admin', 'payroll_manager'])
def tax_summary():
    """Generate tax summary report"""
    if request.method == 'GET':
        # Return filter options
        departments = Department.query.order_by(Department.name).all()
        
        return jsonify({
            'filters': {
                'departments': [{'id': d.id, 'name': d.name} for d in departments],
                'years': list(range(date.today().year - 5, date.today().year + 1))
            }
        })
    
    else:  # POST
        data = request.get_json() or request.form
        
        # Get filters
        year = data.get('year', date.today().year, type=int)
        department_id = data.get('department_id', type=int)
        quarter = data.get('quarter', type=int)  # 1-4
        format = data.get('format', 'json')
        
        # Build date range
        if quarter:
            quarter_start_month = (quarter - 1) * 3 + 1
            start_date = date(year, quarter_start_month, 1)
            if quarter_start_month + 2 <= 12:
                end_date = date(year, quarter_start_month + 2, 1) - timedelta(days=1)
            else:
                end_date = date(year, 12, 31)
        else:
            start_date = date(year, 1, 1)
            end_date = date(year, 12, 31)
        
        # Get tax component
        tax_component = SalaryComponent.query.filter_by(code='TAX').first()
        if not tax_component:
            return jsonify({'error': 'Tax component not found'}), 404
        
        # Query tax transactions
        query = PayrollTransaction.query.join(
            PayrollPeriod
        ).join(
            Employee
        ).filter(
            PayrollPeriod.start_date >= start_date,
            PayrollPeriod.end_date <= end_date,
            PayrollTransaction.component_id == tax_component.id
        )
        
        if department_id:
            query = query.filter(Employee.department_id == department_id)
        
        tax_transactions = query.order_by(
            Employee.department_id,
            Employee.last_name,
            PayrollPeriod.start_date
        ).all()
        
        # Group by department and employee
        report_data = {}
        for trans in tax_transactions:
            dept_id = trans.employee.department_id
            emp_id = trans.employee_id
            
            if dept_id not in report_data:
                report_data[dept_id] = {
                    'department': {
                        'id': dept_id,
                        'name': trans.employee.department.name if trans.employee.department else 'No Department'
                    },
                    'employees': {},
                    'total_tax': 0
                }
            
            if emp_id not in report_data[dept_id]['employees']:
                report_data[dept_id]['employees'][emp_id] = {
                    'employee': {
                        'id': trans.employee.id,
                        'emp_code': trans.employee.emp_code,
                        'name': trans.employee.full_name
                    },
                    'tax_by_period': {},
                    'total_tax': 0
                }
            
            period_key = trans.payroll_period.id
            if period_key not in report_data[dept_id]['employees'][emp_id]['tax_by_period']:
                report_data[dept_id]['employees'][emp_id]['tax_by_period'][period_key] = {
                    'period': trans.payroll_period.period_name,
                    'amount': 0
                }
            
            report_data[dept_id]['employees'][emp_id]['tax_by_period'][period_key]['amount'] += trans.amount
            report_data[dept_id]['employees'][emp_id]['total_tax'] += trans.amount
            report_data[dept_id]['total_tax'] += trans.amount
        
        # Calculate totals
        grand_total = sum(dept['total_tax'] for dept in report_data.values())
        total_employees = sum(len(dept['employees']) for dept in report_data.values())
        
        totals = {
            'grand_total': grand_total,
            'total_employees': total_employees,
            'total_departments': len(report_data),
            'date_range': {
                'start_date': start_date.isoformat(),
                'end_date': end_date.isoformat()
            }
        }
        
        if format == 'csv':
            return export_tax_summary_csv(report_data, totals)
        else:
            return jsonify({
                'report': 'tax_summary',
                'data': report_data,
                'totals': totals,
                'generated_at': datetime.utcnow().isoformat()
            })

def export_tax_summary_csv(data, totals):
    """Export tax summary to CSV"""
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow(['Department', 'Employee Code', 'Employee Name', 'Tax Amount'])
    
    # Write data
    for dept_id, dept_data in data.items():
        for emp_id, emp_data in dept_data['employees'].items():
            writer.writerow([
                dept_data['department']['name'],
                emp_data['employee']['emp_code'],
                emp_data['employee']['name'],
                f"{emp_data['total_tax']:.2f}"
            ])
    
    # Write totals
    writer.writerow([])
    writer.writerow(['TOTAL:', '', '', f"{totals['grand_total']:.2f}"])
    writer.writerow(['Total Employees:', '', '', totals['total_employees']])
    writer.writerow(['Total Departments:', '', '', totals['total_departments']])
    writer.writerow(['Date Range:', '', '', f"{totals['date_range']['start_date']} to {totals['date_range']['end_date']}"])
    
    output.seek(0)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"tax_summary_{timestamp}.csv"
    
    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8')),
        mimetype='text/csv',
        as_attachment=True,
        download_name=filename
    )

@bp.route('/department-cost', methods=['GET', 'POST'])
@login_required
@role_required(['admin', 'payroll_manager'])
def department_cost():
    """Generate department cost analysis report"""
    if request.method == 'GET':
        # Return filter options
        return jsonify({
            'filters': {
                'years': list(range(date.today().year - 5, date.today().year + 1)),
                'quarters': [1, 2, 3, 4]
            }
        })
    
    else:  # POST
        data = request.get_json() or request.form
        
        # Get filters
        year = data.get('year', date.today().year, type=int)
        quarter = data.get('quarter', type=int)
        format = data.get('format', 'json')
        
        # Build date range
        if quarter:
            quarter_start_month = (quarter - 1) * 3 + 1
            start_date = date(year, quarter_start_month, 1)
            if quarter_start_month + 2 <= 12:
                end_date = date(year, quarter_start_month + 2, 1) - timedelta(days=1)
            else:
                end_date = date(year, 12, 31)
        else:
            start_date = date(year, 1, 1)
            end_date = date(year, 12, 31)
        
        # Get all departments
        departments = Department.query.order_by(Department.name).all()
        report_data = []
        
        for dept in departments:
            # Get employees in department
            employees = Employee.query.filter_by(
                department_id=dept.id,
                is_active=True
            ).all()
            
            if not employees:
                continue
            
            dept_total = 0
            employee_costs = []
            
            for emp in employees:
                # Calculate gross salary for the period
                try:
                    gross = PayrollCalculator.calculate_gross_salary(
                        emp, start_date, end_date
                    )
                    cost = gross['total_gross']
                    dept_total += cost
                    
                    employee_costs.append({
                        'employee': {
                            'id': emp.id,
                            'emp_code': emp.emp_code,
                            'name': emp.full_name
                        },
                        'cost': cost,
                        'percentage': 0  # Will calculate later
                    })
                except Exception as e:
                    # Skip employees with calculation errors
                    continue
            
            # Calculate percentages
            if dept_total > 0:
                for ec in employee_costs:
                    ec['percentage'] = (ec['cost'] / dept_total) * 100
            
            report_data.append({
                'department': {
                    'id': dept.id,
                    'name': dept.name,
                    'code': dept.code,
                    'cost_center': dept.cost_center
                },
                'employee_count': len(employees),
                'total_cost': dept_total,
                'average_cost': dept_total / len(employees) if employees else 0,
                'employee_breakdown': employee_costs
            })
        
        # Sort by total cost
        report_data.sort(key=lambda x: x['total_cost'], reverse=True)
        
        # Calculate overall totals
        overall_total = sum(item['total_cost'] for item in report_data)
        total_employees = sum(item['employee_count'] for item in report_data)
        
        totals = {
            'overall_total': overall_total,
            'total_employees': total_employees,
            'average_cost_per_employee': overall_total / total_employees if total_employees else 0,
            'department_count': len(report_data),
            'date_range': {
                'start_date': start_date.isoformat(),
                'end_date': end_date.isoformat()
            }
        }
        
        # Calculate department percentages
        for item in report_data:
            if overall_total > 0:
                item['percentage_of_total'] = (item['total_cost'] / overall_total) * 100
            else:
                item['percentage_of_total'] = 0
        
        if format == 'csv':
            return export_department_cost_csv(report_data, totals)
        else:
            return jsonify({
                'report': 'department_cost',
                'data': report_data,
                'totals': totals,
                'generated_at': datetime.utcnow().isoformat()
            })

def export_department_cost_csv(data, totals):
    """Export department cost analysis to CSV"""
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow([
        'Department', 'Code', 'Cost Center', 'Employee Count',
        'Total Cost', 'Average Cost', '% of Total'
    ])
    
    # Write data
    for item in data:
        writer.writerow([
            item['department']['name'],
            item['department']['code'],
            item['department']['cost_center'] or '',
            item['employee_count'],
            f"{item['total_cost']:.2f}",
            f"{item['average_cost']:.2f}",
            f"{item.get('percentage_of_total', 0):.2f}%"
        ])
    
    # Write totals
    writer.writerow([])
    writer.writerow(['OVERALL TOTALS:', '', '',
                    totals['total_employees'],
                    f"{totals['overall_total']:.2f}",
                    f"{totals['average_cost_per_employee']:.2f}",
                    '100.00%'])
    writer.writerow(['Date Range:', '', '', '', f"{totals['date_range']['start_date']} to {totals['date_range']['end_date']}", '', ''])
    
    output.seek(0)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"department_cost_{timestamp}.csv"
    
    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8')),
        mimetype='text/csv',
        as_attachment=True,
        download_name=filename
    )

@bp.route('/employee-earnings', methods=['GET', 'POST'])
@login_required
@role_required(['admin', 'payroll_manager'])
def employee_earnings():
    """Generate employee earnings report"""
    if request.method == 'GET':
        # Return filter options
        departments = Department.query.order_by(Department.name).all()
        
        return jsonify({
            'filters': {
                'departments': [{'id': d.id, 'name': d.name} for d in departments],
                'years': list(range(date.today().year - 5, date.today().year + 1))
            }
        })
    
    else:  # POST
        data = request.get_json() or request.form
        
        # Get filters
        year = data.get('year', date.today().year, type=int)
        department_id = data.get('department_id', type=int)
        employee_id = data.get('employee_id', type=int)
        format = data.get('format', 'json')
        
        # Build date range
        start_date = date(year, 1, 1)
        end_date = date(year, 12, 31)
        
        # Query payroll transactions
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
        
        if department_id:
            query = query.filter(Employee.department_id == department_id)
        
        if employee_id:
            query = query.filter(Employee.id == employee_id)
        
        earning_transactions = query.order_by(
            Employee.last_name,
            Employee.first_name,
            PayrollPeriod.start_date
        ).all()
        
        # Group by employee and component
        report_data = {}
        for trans in earning_transactions:
            emp_id = trans.employee_id
            component_code = trans.component.code
            
            if emp_id not in report_data:
                report_data[emp_id] = {
                    'employee': {
                        'id': trans.employee.id,
                        'emp_code': trans.employee.emp_code,
                        'name': trans.employee.full_name,
                        'department': trans.employee.department.name if trans.employee.department else None
                    },
                    'components': {},
                    'total_earnings': 0,
                    'earnings_by_period': {}
                }
            
            if component_code not in report_data[emp_id]['components']:
                report_data[emp_id]['components'][component_code] = {
                    'name': trans.component.name,
                    'total': 0
                }
            
            report_data[emp_id]['components'][component_code]['total'] += trans.amount
            report_data[emp_id]['total_earnings'] += trans.amount
            
            # Track by period
            period_key = trans.payroll_period.id
            if period_key not in report_data[emp_id]['earnings_by_period']:
                report_data[emp_id]['earnings_by_period'][period_key] = {
                    'period': trans.payroll_period.period_name,
                    'amount': 0
                }
            report_data[emp_id]['earnings_by_period'][period_key]['amount'] += trans.amount
        
        # Calculate totals
        overall_total = sum(item['total_earnings'] for item in report_data.values())
        
        totals = {
            'overall_total': overall_total,
            'employee_count': len(report_data),
            'year': year,
            'date_range': {
                'start_date': start_date.isoformat(),
                'end_date': end_date.isoformat()
            }
        }
        
        if format == 'csv':
            return export_employee_earnings_csv(report_data.values(), totals)
        else:
            return jsonify({
                'report': 'employee_earnings',
                'data': list(report_data.values()),
                'totals': totals,
                'generated_at': datetime.utcnow().isoformat()
            })

def export_employee_earnings_csv(data, totals):
    """Export employee earnings to CSV"""
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow([
        'Employee Code', 'Employee Name', 'Department',
        'Total Earnings', 'Earning Periods'
    ])
    
    # Write data
    for item in data:
        period_count = len(item['earnings_by_period'])
        writer.writerow([
            item['employee']['emp_code'],
            item['employee']['name'],
            item['employee']['department'] or '',
            f"{item['total_earnings']:.2f}",
            period_count
        ])
    
    # Write totals
    writer.writerow([])
    writer.writerow(['TOTALS:', '', '',
                    f"{totals['overall_total']:.2f}",
                    totals['employee_count']])
    writer.writerow(['Year:', totals['year'], '', f"Date Range: {totals['date_range']['start_date']} to {totals['date_range']['end_date']}", ''])
    
    output.seek(0)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"employee_earnings_{timestamp}.csv"
    
    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8')),
        mimetype='text/csv',
        as_attachment=True,
        download_name=filename
    )