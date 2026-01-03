from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime
import json

from app import db
from app.models import TaxConfig, PayrollTransaction, SalaryComponent, Employee
from app.decorators import role_required
from app.tax_calculator import TaxCalculator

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
    state_code = data.get('state_code')
    
    if taxable_income is None:
        return jsonify({'error': 'Taxable income is required'}), 400
    
    try:
        taxable_income = float(taxable_income)
        if taxable_income < 0:
            return jsonify({'error': 'Taxable income cannot be negative'}), 400
    except ValueError:
        return jsonify({'error': 'Invalid taxable income value'}), 400
    
    try:
        # Create tax calculator
        tax_calculator = TaxCalculator(
            jurisdiction=jurisdiction,
            year=year,
            filing_status=filing_status
        )
        
        # Get tax configuration from database
        config = TaxConfig.query.filter_by(
            jurisdiction=jurisdiction,
            year=year,
            filing_status=filing_status
        ).first()
        
        if config:
            tax_calculator.tax_config = config
        
        # Calculate federal tax
        federal_tax = tax_calculator.calculate_tax(float(taxable_income))
        
        # Calculate Social Security and Medicare
        ss_tax = tax_calculator.calculate_social_security(float(taxable_income))
        medicare_tax = tax_calculator.calculate_medicare(float(taxable_income))
        
        # Calculate state tax if state_code provided
        state_tax = 0
        if state_code:
            state_tax = tax_calculator.calculate_state_tax(float(taxable_income), state_code)
        
        total_tax = federal_tax + ss_tax + medicare_tax + state_tax
        
        # Calculate with standard deduction
        standard_deduction = tax_calculator.tax_config.standard_deduction if hasattr(tax_calculator.tax_config, 'standard_deduction') else 14600
        effective_income = max(0, taxable_income - standard_deduction)
        
        # Calculate effective tax rate
        effective_rate = (total_tax / taxable_income * 100) if taxable_income > 0 else 0
        
        # Calculate marginal tax rate
        marginal_rate = 0
        brackets = tax_calculator.tax_config.get_brackets() if hasattr(tax_calculator.tax_config, 'get_brackets') else []
        sorted_brackets = sorted(brackets, key=lambda x: x['min'])
        
        for bracket in sorted_brackets:
            bracket_min = bracket['min']
            bracket_max = bracket.get('max', float('inf'))
            rate = bracket['rate']
            
            if taxable_income > bracket_min:
                if bracket_max is None or taxable_income <= bracket_max:
                    marginal_rate = rate
                    break
        
        calculation_details = tax_calculator.get_calculation_details()
        
        return jsonify({
            'calculation': {
                'taxable_income': taxable_income,
                'standard_deduction': standard_deduction,
                'effective_income': effective_income,
                'jurisdiction': jurisdiction,
                'year': year,
                'filing_status': filing_status,
                'state_code': state_code
            },
            'results': {
                'federal_income_tax': round(federal_tax, 2),
                'social_security_tax': round(ss_tax, 2),
                'medicare_tax': round(medicare_tax, 2),
                'state_income_tax': round(state_tax, 2),
                'total_tax': round(total_tax, 2),
                'effective_tax_rate': round(effective_rate, 2),
                'marginal_tax_rate': marginal_rate,
                'net_income': round(taxable_income - total_tax, 2)
            },
            'breakdown': calculation_details,
            'brackets': brackets
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@bp.route('/calculate/bulk', methods=['POST'])
@login_required
@role_required(['admin', 'payroll_manager'])
def calculate_bulk_tax():
    """Calculate tax for multiple income levels"""
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    income_list = data.get('incomes', [])
    jurisdiction = data.get('jurisdiction', 'US-Federal')
    year = data.get('year', datetime.now().year)
    filing_status = data.get('filing_status', 'single')
    
    if not income_list:
        return jsonify({'error': 'Income list is required'}), 400
    
    try:
        tax_calculator = TaxCalculator(
            jurisdiction=jurisdiction,
            year=year,
            filing_status=filing_status
        )
        
        results = []
        for income_data in income_list:
            try:
                income = float(income_data.get('income', 0))
                employee_id = income_data.get('employee_id')
                
                if income < 0:
                    continue
                
                # Calculate taxes
                federal_tax = tax_calculator.calculate_tax(income)
                ss_tax = tax_calculator.calculate_social_security(income)
                medicare_tax = tax_calculator.calculate_medicare(income)
                total_tax = federal_tax + ss_tax + medicare_tax
                
                results.append({
                    'income': income,
                    'employee_id': employee_id,
                    'tax_breakdown': {
                        'federal': round(federal_tax, 2),
                        'social_security': round(ss_tax, 2),
                        'medicare': round(medicare_tax, 2),
                        'total': round(total_tax, 2)
                    },
                    'net_income': round(income - total_tax, 2),
                    'effective_rate': round((total_tax / income * 100), 2) if income > 0 else 0
                })
                
            except Exception as e:
                results.append({
                    'income': income_data.get('income'),
                    'employee_id': employee_id,
                    'error': str(e)
                })
        
        # Calculate summary
        if results and all('error' not in r for r in results):
            total_income = sum(r['income'] for r in results)
            total_tax = sum(r['tax_breakdown']['total'] for r in results)
            avg_rate = (total_tax / total_income * 100) if total_income > 0 else 0
            
            summary = {
                'count': len(results),
                'total_income': round(total_income, 2),
                'total_tax': round(total_tax, 2),
                'average_tax_rate': round(avg_rate, 2),
                'average_net_income': round(sum(r['net_income'] for r in results) / len(results), 2) if results else 0
            }
        else:
            summary = {}
        
        return jsonify({
            'success': True,
            'results': results,
            'summary': summary,
            'parameters': {
                'jurisdiction': jurisdiction,
                'year': year,
                'filing_status': filing_status
            }
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@bp.route('/simulate', methods=['POST'])
@login_required
@role_required(['admin', 'payroll_manager'])
def simulate_tax_scenarios():
    """Simulate tax for different scenarios"""
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    base_income = data.get('base_income', 50000)
    jurisdiction = data.get('jurisdiction', 'US-Federal')
    year = data.get('year', datetime.now().year)
    filing_status = data.get('filing_status', 'single')
    
    try:
        base_income = float(base_income)
        if base_income < 0:
            return jsonify({'error': 'Income cannot be negative'}), 400
    except ValueError:
        return jsonify({'error': 'Invalid income value'}), 400
    
    try:
        tax_calculator = TaxCalculator(
            jurisdiction=jurisdiction,
            year=year,
            filing_status=filing_status
        )
        
        scenarios = []
        
        # Scenario 1: Base income
        federal_base = tax_calculator.calculate_tax(base_income)
        ss_base = tax_calculator.calculate_social_security(base_income)
        medicare_base = tax_calculator.calculate_medicare(base_income)
        total_base = federal_base + ss_base + medicare_base
        
        scenarios.append({
            'name': 'Base Scenario',
            'income': base_income,
            'total_tax': round(total_base, 2),
            'net_income': round(base_income - total_base, 2),
            'effective_rate': round((total_base / base_income * 100), 2) if base_income > 0 else 0
        })
        
        # Scenario 2: 10% increase
        income_10pct = base_income * 1.1
        federal_10pct = tax_calculator.calculate_tax(income_10pct)
        ss_10pct = tax_calculator.calculate_social_security(income_10pct)
        medicare_10pct = tax_calculator.calculate_medicare(income_10pct)
        total_10pct = federal_10pct + ss_10pct + medicare_10pct
        
        scenarios.append({
            'name': '10% Increase',
            'income': round(income_10pct, 2),
            'total_tax': round(total_10pct, 2),
            'net_income': round(income_10pct - total_10pct, 2),
            'effective_rate': round((total_10pct / income_10pct * 100), 2) if income_10pct > 0 else 0,
            'change_from_base': round(total_10pct - total_base, 2)
        })
        
        # Scenario 3: 10% decrease
        income_10dec = base_income * 0.9
        federal_10dec = tax_calculator.calculate_tax(income_10dec)
        ss_10dec = tax_calculator.calculate_social_security(income_10dec)
        medicare_10dec = tax_calculator.calculate_medicare(income_10dec)
        total_10dec = federal_10dec + ss_10dec + medicare_10dec
        
        scenarios.append({
            'name': '10% Decrease',
            'income': round(income_10dec, 2),
            'total_tax': round(total_10dec, 2),
            'net_income': round(income_10dec - total_10dec, 2),
            'effective_rate': round((total_10dec / income_10dec * 100), 2) if income_10dec > 0 else 0,
            'change_from_base': round(total_10dec - total_base, 2)
        })
        
        # Scenario 4: With $5000 deduction
        income_deduct = base_income - 5000
        if income_deduct > 0:
            federal_deduct = tax_calculator.calculate_tax(income_deduct)
            ss_deduct = tax_calculator.calculate_social_security(base_income)  # SS on gross
            medicare_deduct = tax_calculator.calculate_medicare(base_income)  # Medicare on gross
            total_deduct = federal_deduct + ss_deduct + medicare_deduct
            
            scenarios.append({
                'name': 'With $5,000 Deduction',
                'income': base_income,
                'deduction': 5000,
                'taxable_income': income_deduct,
                'total_tax': round(total_deduct, 2),
                'net_income': round(base_income - total_deduct, 2),
                'effective_rate': round((total_deduct / base_income * 100), 2) if base_income > 0 else 0,
                'tax_savings': round(total_base - total_deduct, 2)
            })
        
        # Scenario 5: Different filing status (if available)
        if filing_status == 'single':
            alt_status = 'married'
        else:
            alt_status = 'single'
            
        try:
            alt_calculator = TaxCalculator(jurisdiction, year, alt_status)
            federal_alt = alt_calculator.calculate_tax(base_income)
            ss_alt = alt_calculator.calculate_social_security(base_income)
            medicare_alt = alt_calculator.calculate_medicare(base_income)
            total_alt = federal_alt + ss_alt + medicare_alt
            
            scenarios.append({
                'name': f'Filing Status: {alt_status.title()}',
                'income': base_income,
                'filing_status': alt_status,
                'total_tax': round(total_alt, 2),
                'net_income': round(base_income - total_alt, 2),
                'effective_rate': round((total_alt / base_income * 100), 2) if base_income > 0 else 0,
                'difference': round(total_alt - total_base, 2)
            })
        except:
            pass  # Skip if alternative status not available
        
        return jsonify({
            'success': True,
            'base_parameters': {
                'income': base_income,
                'jurisdiction': jurisdiction,
                'year': year,
                'filing_status': filing_status
            },
            'scenarios': scenarios,
            'recommendations': _generate_tax_recommendations(scenarios)
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

def _generate_tax_recommendations(scenarios):
    """Generate tax optimization recommendations"""
    if not scenarios:
        return []
    
    recommendations = []
    base_scenario = scenarios[0]
    
    # Check for deduction benefits
    for scenario in scenarios:
        if 'deduction' in scenario and scenario.get('tax_savings', 0) > 0:
            recommendations.append({
                'type': 'deduction',
                'message': f'A ${scenario["deduction"]:,.0f} deduction saves ${scenario["tax_savings"]:,.2f} in taxes',
                'savings': scenario['tax_savings']
            })
    
    # Check for filing status differences
    for scenario in scenarios:
        if 'filing_status' in scenario and 'difference' in scenario:
            diff = scenario['difference']
            if diff < 0:
                recommendations.append({
                    'type': 'filing_status',
                    'message': f'Changing to {scenario["filing_status"]} filing status saves ${abs(diff):,.2f}',
                    'savings': abs(diff)
                })
    
    # General recommendations
    effective_rate = base_scenario.get('effective_rate', 0)
    if effective_rate > 25:
        recommendations.append({
            'type': 'general',
            'message': 'Consider tax-advantaged retirement accounts to reduce taxable income',
            'priority': 'high'
        })
    elif effective_rate > 15:
        recommendations.append({
            'type': 'general',
            'message': 'Explore itemized deductions if they exceed the standard deduction',
            'priority': 'medium'
        })
    
    return recommendations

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
    include_projections = request.args.get('projections', 'false').lower() == 'true'
    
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
    
    # Tax projections for rest of the year
    projections = []
    if include_projections and tax_transactions:
        avg_monthly_tax = ytd_tax / len(monthly_summary) if monthly_summary else 0
        current_month = datetime.now().month
        
        for month in range(current_month + 1, 13):
            month_key = f'{year}-{month:02d}'
            projections.append({
                'month': month_key,
                'month_name': datetime(year, month, 1).strftime('%B'),
                'projected_tax': round(avg_monthly_tax, 2),
                'is_projected': True
            })
    
    response_data = {
        'employee': {
            'id': employee.id,
            'emp_code': employee.emp_code,
            'name': employee.full_name,
            'tax_id': employee.tax_id,
            'department': employee.department.name if employee.department else None
        },
        'year': year,
        'summary': {
            'ytd_tax': round(ytd_tax, 2),
            'ytd_earnings': round(ytd_earnings, 2),
            'ytd_taxable_earnings': round(ytd_taxable_earnings, 2),
            'effective_tax_rate': round(effective_rate, 2),
            'tax_periods': len(tax_transactions),
            'average_tax_per_period': round(ytd_tax / len(tax_transactions), 2) if tax_transactions else 0
        },
        'monthly_breakdown': monthly_summary,
        'projections': projections,
        'transactions': [{
            'period': t.payroll_period.period_name,
            'amount': round(t.amount, 2),
            'period_dates': {
                'start': t.payroll_period.start_date.isoformat(),
                'end': t.payroll_period.end_date.isoformat()
            },
            'processed_at': t.payroll_period.processed_at.isoformat() if t.payroll_period.processed_at else None
        } for t in tax_transactions]
    }
    
    return jsonify(response_data)

@bp.route('/validate', methods=['GET'])
@login_required
@role_required(['admin', 'payroll_manager'])
def validate_tax_configs():
    """Validate all tax configurations"""
    configs = TaxConfig.query.all()
    
    results = []
    for config in configs:
        try:
            tax_calculator = TaxCalculator(
                config.jurisdiction,
                config.year,
                config.filing_status
            )
            tax_calculator.tax_config = config
            
            # Test with sample incomes
            test_incomes = [10000, 50000, 100000, 200000]
            test_results = []
            
            for income in test_incomes:
                tax = tax_calculator.calculate_tax(income)
                test_results.append({
                    'income': income,
                    'tax': round(tax, 2),
                    'effective_rate': round((tax / income * 100), 2) if income > 0 else 0
                })
            
            results.append({
                'config': {
                    'id': config.id,
                    'jurisdiction': config.jurisdiction,
                    'year': config.year,
                    'filing_status': config.filing_status
                },
                'status': 'valid',
                'test_results': test_results,
                'brackets': config.get_brackets()
            })
            
        except Exception as e:
            results.append({
                'config': {
                    'id': config.id,
                    'jurisdiction': config.jurisdiction,
                    'year': config.year,
                    'filing_status': config.filing_status
                },
                'status': 'error',
                'error': str(e)
            })
    
    return jsonify({
        'success': True,
        'validation_results': results,
        'summary': {
            'total_configs': len(configs),
            'valid': len([r for r in results if r['status'] == 'valid']),
            'errors': len([r for r in results if r['status'] == 'error'])
        }
    })