from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime
import json

from app import db
from app.models import TaxConfig, PayrollTransaction, SalaryComponent, Employee
from app.decorators import role_required
from app.tax_calculator import calculate_progressive_tax, calculate_tax_with_allowances

bp = Blueprint('tax_api', __name__)

@bp.route('/config', methods=['GET', 'POST'])
@login_required
@role_required(['admin', 'payroll_manager'])
def manage_tax_config():
    """Manage tax configurations"""
    if request.method == 'GET':
        # Get all tax configurations
        configs = TaxConfig.query.order_by(
            TaxConfig.jurisdiction,
            TaxConfig.year.desc()
        ).all()
        
        return jsonify({
            'configs': [{
                'id': c.id,
                'jurisdiction': c.jurisdiction,
                'year': c.year,
                'filing_status': c.filing_status,
                'standard_deduction': c.standard_deduction,
                'tax_brackets': c.get_brackets(),
                'created_at': c.created_at.isoformat() if c.created_at else None,
                'updated_at': c.updated_at.isoformat() if c.updated_at else None
            } for c in configs]
        })
    
    else:  # POST
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        jurisdiction = data.get('jurisdiction')
        year = data.get('year')
        filing_status = data.get('filing_status', 'single')
        standard_deduction = data.get('standard_deduction', 0)
        tax_brackets = data.get('tax_brackets')
        
        if not all([jurisdiction, year, tax_brackets]):
            return jsonify({'error': 'Missing required fields'}), 400
        
        # Validate tax brackets
        if not isinstance(tax_brackets, list):
            return jsonify({'error': 'Tax brackets must be a list'}), 400
        
        for bracket in tax_brackets:
            if 'min' not in bracket or 'rate' not in bracket:
                return jsonify({'error': 'Each bracket must have min and rate'}), 400
            
            try:
                bracket['min'] = float(bracket['min'])
                bracket['rate'] = float(bracket['rate'])
                if 'max' in bracket and bracket['max'] is not None:
                    bracket['max'] = float(bracket['max'])
            except ValueError:
                return jsonify({'error': 'Invalid numeric values in brackets'}), 400
            
            if bracket['rate'] < 0 or bracket['rate'] > 100:
                return jsonify({'error': 'Tax rate must be between 0 and 100'}), 400
        
        # Check if configuration already exists
        existing = TaxConfig.query.filter_by(
            jurisdiction=jurisdiction,
            year=year,
            filing_status=filing_status
        ).first()
        
        if existing:
            # Update existing
            existing.standard_deduction = standard_deduction
            existing.set_brackets(tax_brackets)
            existing.updated_at = datetime.utcnow()
            operation = 'updated'
        else:
            # Create new
            config = TaxConfig(
                jurisdiction=jurisdiction,
                year=year,
                filing_status=filing_status,
                standard_deduction=standard_deduction
            )
            config.set_brackets(tax_brackets)
            db.session.add(config)
            operation = 'created'
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'operation': operation,
            'config': {
                'jurisdiction': jurisdiction,
                'year': year,
                'filing_status': filing_status
            }
        })

@bp.route('/config/<int:config_id>', methods=['GET', 'PUT', 'DELETE'])
@login_required
@role_required(['admin', 'payroll_manager'])
def manage_tax_config_item(config_id):
    """Manage a specific tax configuration"""
    config = TaxConfig.query.get_or_404(config_id)
    
    if request.method == 'GET':
        return jsonify({
            'config': {
                'id': config.id,
                'jurisdiction': config.jurisdiction,
                'year': config.year,
                'filing_status': config.filing_status,
                'standard_deduction': config.standard_deduction,
                'tax_brackets': config.get_brackets(),
                'created_at': config.created_at.isoformat() if config.created_at else None,
                'updated_at': config.updated_at.isoformat() if config.updated_at else None
            }
        })
    
    elif request.method == 'PUT':
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        # Update fields
        if 'tax_brackets' in data:
            tax_brackets = data['tax_brackets']
            
            # Validate tax brackets
            if not isinstance(tax_brackets, list):
                return jsonify({'error': 'Tax brackets must be a list'}), 400
            
            for bracket in tax_brackets:
                if 'min' not in bracket or 'rate' not in bracket:
                    return jsonify({'error': 'Each bracket must have min and rate'}), 400
                
                try:
                    bracket['min'] = float(bracket['min'])
                    bracket['rate'] = float(bracket['rate'])
                    if 'max' in bracket and bracket['max'] is not None:
                        bracket['max'] = float(bracket['max'])
                except ValueError:
                    return jsonify({'error': 'Invalid numeric values in brackets'}), 400
                
                if bracket['rate'] < 0 or bracket['rate'] > 100:
                    return jsonify({'error': 'Tax rate must be between 0 and 100'}), 400
            
            config.set_brackets(tax_brackets)
        
        if 'standard_deduction' in data:
            try:
                config.standard_deduction = float(data['standard_deduction'])
            except ValueError:
                return jsonify({'error': 'Invalid standard deduction value'}), 400
        
        if 'filing_status' in data:
            config.filing_status = data['filing_status']
        
        config.updated_at = datetime.utcnow()
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Tax configuration updated',
            'config': {
                'id': config.id,
                'jurisdiction': config.jurisdiction,
                'year': config.year
            }
        })
    
    elif request.method == 'DELETE':
        db.session.delete(config)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Tax configuration deleted'
        })

@bp.route('/calculate', methods=['POST'])
@login_required
def calculate_tax():
    """Calculate tax for given income"""
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    taxable_income = data.get('taxable_income')
    jurisdiction = data.get('jurisdiction', 'US-Federal')
    year = data.get('year', datetime.now().year)
    filing_status = data.get('filing_status', 'single')
    
    if taxable_income is None:
        return jsonify({'error': 'Taxable income is required'}), 400
    
    try:
        taxable_income = float(taxable_income)
        if taxable_income < 0:
            return jsonify({'error': 'Taxable income cannot be negative'}), 400
    except ValueError:
        return jsonify({'error': 'Invalid taxable income value'}), 400
    
    # Get tax configuration
    config = TaxConfig.query.filter_by(
        jurisdiction=jurisdiction,
        year=year,
        filing_status=filing_status
    ).first()
    
    if not config:
        return jsonify({'error': 'Tax configuration not found'}), 404
    
    # Calculate tax
    tax_amount = calculate_progressive_tax(taxable_income, config.get_brackets())
    
    # Apply standard deduction
    effective_income = max(0, taxable_income - config.standard_deduction)
    tax_with_deduction = calculate_progressive_tax(effective_income, config.get_brackets())
    
    # Calculate effective tax rate
    effective_rate = (tax_amount / taxable_income * 100) if taxable_income > 0 else 0
    
    # Calculate marginal tax rate (rate for the last dollar)
    marginal_rate = 0
    brackets = config.get_brackets()
    sorted_brackets = sorted(brackets, key=lambda x: x['min'])
    
    for bracket in sorted_brackets:
        bracket_min = bracket['min']
        bracket_max = bracket.get('max', float('inf'))
        rate = bracket['rate']
        
        if taxable_income > bracket_min:
            if bracket_max is None or taxable_income <= bracket_max:
                marginal_rate = rate
                break
    
    return jsonify({
        'calculation': {
            'taxable_income': taxable_income,
            'standard_deduction': config.standard_deduction,
            'effective_income': effective_income,
            'jurisdiction': jurisdiction,
            'year': year,
            'filing_status': filing_status
        },
        'results': {
            'tax_amount': tax_amount,
            'tax_with_deduction': tax_with_deduction,
            'effective_tax_rate': effective_rate,
            'marginal_tax_rate': marginal_rate,
            'tax_savings_from_deduction': tax_amount - tax_with_deduction
        },
        'brackets': config.get_brackets()
    })

@bp.route('/summary', methods=['GET'])
@login_required
@role_required(['admin', 'payroll_manager'])
def get_tax_summary():
    """Get tax summary for a period"""
    year = request.args.get('year', datetime.now().year, type=int)
    jurisdiction = request.args.get('jurisdiction', 'US-Federal')
    group_by = request.args.get('group_by', 'employee')  # 'employee', 'department', 'month'
    
    # Get tax component
    tax_component = SalaryComponent.query.filter_by(code='TAX').first()
    if not tax_component:
        return jsonify({'error': 'Tax component not found'}), 404
    
    # Query tax transactions for the year
    query = PayrollTransaction.query.join(
        PayrollPeriod
    ).join(
        Employee
    ).filter(
        PayrollPeriod.start_date >= f'{year}-01-01',
        PayrollPeriod.end_date <= f'{year}-12-31',
        PayrollTransaction.component_id == tax_component.id
    )
    
    tax_transactions = query.all()
    
    if not tax_transactions:
        return jsonify({
            'summary': [],
            'totals': {
                'total_tax': 0,
                'transaction_count': 0,
                'year': year,
                'jurisdiction': jurisdiction
            }
        })
    
    if group_by == 'employee':
        # Group by employee
        summary = {}
        for trans in tax_transactions:
            emp_id = trans.employee_id
            if emp_id not in summary:
                summary[emp_id] = {
                    'employee': {
                        'id': trans.employee.id,
                        'emp_code': trans.employee.emp_code,
                        'name': trans.employee.full_name,
                        'department': trans.employee.department.name if trans.employee.department else None
                    },
                    'total_tax': 0,
                    'transactions': [],
                    'periods': set()
                }
            
            summary[emp_id]['total_tax'] += trans.amount
            summary[emp_id]['transactions'].append({
                'period': trans.payroll_period.period_name,
                'amount': trans.amount,
                'date': trans.payroll_period.end_date.isoformat()
            })
            summary[emp_id]['periods'].add(trans.payroll_period.id)
        
        # Convert to list and add period count
        summary_data = []
        for emp_id, data in summary.items():
            data['period_count'] = len(data['periods'])
            del data['periods']
            summary_data.append(data)
        
        # Sort by total tax (descending)
        summary_data.sort(key=lambda x: x['total_tax'], reverse=True)
        
    elif group_by == 'department':
        # Group by department
        summary = {}
        for trans in tax_transactions:
            dept_id = trans.employee.department_id if trans.employee.department else 0
            dept_name = trans.employee.department.name if trans.employee.department else 'No Department'
            
            if dept_id not in summary:
                summary[dept_id] = {
                    'department': {
                        'id': dept_id,
                        'name': dept_name
                    },
                    'total_tax': 0,
                    'employee_count': 0,
                    'employees': set()
                }
            
            summary[dept_id]['total_tax'] += trans.amount
            summary[dept_id]['employees'].add(trans.employee_id)
        
        # Convert sets to counts
        for dept_id, data in summary.items():
            data['employee_count'] = len(data['employees'])
            data['average_tax_per_employee'] = data['total_tax'] / data['employee_count'] if data['employee_count'] > 0 else 0
            del data['employees']
        
        # Sort by total tax (descending)
        summary_data = sorted(summary.values(), key=lambda x: x['total_tax'], reverse=True)
        
    else:  # group_by == 'month'
        # Group by month
        summary = {}
        for trans in tax_transactions:
            month_key = trans.payroll_period.end_date.strftime('%Y-%m')
            month_name = trans.payroll_period.end_date.strftime('%B %Y')
            
            if month_key not in summary:
                summary[month_key] = {
                    'month': month_key,
                    'month_name': month_name,
                    'total_tax': 0,
                    'employee_count': 0,
                    'employees': set()
                }
            
            summary[month_key]['total_tax'] += trans.amount
            summary[month_key]['employees'].add(trans.employee_id)
        
        # Convert sets to counts
        for month_key, data in summary.items():
            data['employee_count'] = len(data['employees'])
            data['average_tax_per_employee'] = data['total_tax'] / data['employee_count'] if data['employee_count'] > 0 else 0
            del data['employees']
        
        # Sort by month
        summary_data = sorted(summary.values(), key=lambda x: x['month'])
    
    # Calculate totals
    total_tax = sum(trans.amount for trans in tax_transactions)
    total_employees = len(set(trans.employee_id for trans in tax_transactions))
    total_periods = len(set(trans.payroll_period_id for trans in tax_transactions))
    
    totals = {
        'total_tax': total_tax,
        'total_employees': total_employees,
        'total_periods': total_periods,
        'average_tax_per_employee': total_tax / total_employees if total_employees > 0 else 0,
        'year': year,
        'jurisdiction': jurisdiction,
        'group_by': group_by
    }
    
    return jsonify({
        'summary': summary_data,
        'totals': totals
    })

@bp.route('/employee/<int:employee_id>')
@login_required
def get_employee_tax_summary(employee_id):
    """Get tax summary for a specific employee"""
    employee = Employee.query.get_or_404(employee_id)
    
    # Check permissions
    if current_user.role == 'employee' and current_user.id != employee.user_id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    year = request.args.get('year', datetime.now().year, type=int)
    
    # Get tax component
    tax_component = SalaryComponent.query.filter_by(code='TAX').first()
    if not tax_component:
        return jsonify({'error': 'Tax component not found'}), 404
    
    # Query tax transactions for the employee
    tax_transactions = PayrollTransaction.query.join(
        PayrollPeriod
    ).filter(
        PayrollPeriod.start_date >= f'{year}-01-01',
        PayrollPeriod.end_date <= f'{year}-12-31',
        PayrollTransaction.employee_id == employee_id,
        PayrollTransaction.component_id == tax_component.id
    ).order_by(PayrollPeriod.start_date).all()
    
    # Get all payroll transactions for YTD earnings calculation
    all_transactions = PayrollTransaction.query.join(
        PayrollPeriod
    ).join(
        SalaryComponent
    ).filter(
        PayrollPeriod.start_date >= f'{year}-01-01',
        PayrollPeriod.end_date <= f'{year}-12-31',
        PayrollTransaction.employee_id == employee_id,
        SalaryComponent.component_type == 'earning'
    ).all()
    
    # Calculate totals
    ytd_tax = sum(t.amount for t in tax_transactions)
    ytd_earnings = sum(t.amount for t in all_transactions)
    ytd_taxable_earnings = sum(
        t.amount for t in all_transactions 
        if t.component.is_taxable
    )
    
    # Calculate effective tax rate
    effective_rate = (ytd_tax / ytd_taxable_earnings * 100) if ytd_taxable_earnings > 0 else 0
    
    # Get monthly breakdown
    monthly_data = {}
    for trans in tax_transactions:
        month_key = trans.payroll_period.end_date.strftime('%Y-%m')
        month_name = trans.payroll_period.end_date.strftime('%B')
        
        if month_key not in monthly_data:
            monthly_data[month_key] = {
                'month': month_key,
                'month_name': month_name,
                'tax_amount': 0,
                'periods': []
            }
        
        monthly_data[month_key]['tax_amount'] += trans.amount
        monthly_data[month_key]['periods'].append({
            'period': trans.payroll_period.period_name,
            'amount': trans.amount,
            'end_date': trans.payroll_period.end_date.isoformat()
        })
    
    # Sort months
    monthly_summary = sorted(monthly_data.values(), key=lambda x: x['month'])
    
    return jsonify({
        'employee': {
            'id': employee.id,
            'emp_code': employee.emp_code,
            'name': employee.full_name,
            'tax_id': employee.tax_id
        },
        'year': year,
        'summary': {
            'ytd_tax': ytd_tax,
            'ytd_earnings': ytd_earnings,
            'ytd_taxable_earnings': ytd_taxable_earnings,
            'effective_tax_rate': effective_rate,
            'tax_periods': len(tax_transactions),
            'average_tax_per_period': ytd_tax / len(tax_transactions) if tax_transactions else 0
        },
        'monthly_breakdown': monthly_summary,
        'transactions': [{
            'period': t.payroll_period.period_name,
            'amount': t.amount,
            'period_dates': {
                'start': t.payroll_period.start_date.isoformat(),
                'end': t.payroll_period.end_date.isoformat()
            },
            'processed_at': t.payroll_period.processed_at.isoformat() if t.payroll_period.processed_at else None
        } for t in tax_transactions]
    })