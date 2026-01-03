import json
from datetime import datetime, timedelta
from app.models import db, Employee, AttendanceRecord, SalaryComponent, TaxConfig
from app.tax_calculator import TaxCalculator

class PayrollCalculator:
    """
    Main payroll calculation engine
    Supports hourly, monthly, and contractor salary structures
    """
    
    def __init__(self, employee, payroll_period):
        """
        Initialize calculator for an employee and payroll period
        
        Args:
            employee: Employee object
            payroll_period: PayrollPeriod object
        """
        self.employee = employee
        self.period = payroll_period
        self.calculation_date = datetime.now()
        
        # Load employee's salary components
        self.salary_components = self._load_salary_components()
        
        # Initialize tax calculator
        self.tax_calculator = TaxCalculator(
            jurisdiction='US-Federal',
            year=self.period.start_date.year,
            filing_status='single'  # Default, can be extended for multiple statuses
        )
    
    def _load_salary_components(self):
        """Load and validate salary components for the employee"""
        components = []
        
        # Get default components applicable to this employee
        default_components = SalaryComponent.query.filter(
            SalaryComponent.is_active == True,
            (SalaryComponent.applies_to == 'all') | 
            (SalaryComponent.applies_to == self.employee.salary_structure)
        ).all()
        
        # Get employee's custom components
        employee_components = self.employee.get_salary_components_list()
        
        # Combine default and custom components
        for component in default_components:
            # Check if employee has custom amount for this component
            custom_amount = next(
                (ec['amount'] for ec in employee_components 
                 if ec['component_id'] == component.id),
                None
            )
            
            components.append({
                'component': component,
                'default_amount': component.default_amount,
                'amount': custom_amount if custom_amount is not None else component.default_amount,
                'calculation_type': component.calculation_type,
                'is_taxable': component.is_taxable,
                'is_statutory': component.is_statutory
            })
        
        return components
    
    def calculate_attendance_hours(self):
        """
        Calculate attendance hours for the payroll period
        Returns: total regular hours, overtime hours, and leave hours
        """
        attendance_records = AttendanceRecord.query.filter(
            AttendanceRecord.employee_id == self.employee.id,
            AttendanceRecord.date >= self.period.start_date,
            AttendanceRecord.date <= self.period.end_date
        ).all()
        
        total_hours = 0
        overtime_hours = 0
        leave_hours = 0
        
        for record in attendance_records:
            total_hours += record.hours_worked
            overtime_hours += record.overtime_hours
            leave_hours += record.leave_hours if record.leave_type == 'unpaid' else 0
        
        return {
            'regular_hours': total_hours - overtime_hours,
            'overtime_hours': overtime_hours,
            'unpaid_leave_hours': leave_hours,
            'effective_hours': total_hours - leave_hours
        }
    
    def calculate_basic_salary(self, attendance_data):
        """
        Calculate basic salary based on salary structure
        
        Args:
            attendance_data: Dictionary with attendance hours
        """
        if self.employee.salary_structure == 'hourly':
            # Hourly employees: rate * effective hours
            regular_pay = self.employee.base_salary * attendance_data['regular_hours']
            overtime_pay = self.employee.base_salary * 1.5 * attendance_data['overtime_hours']
            basic_salary = regular_pay + overtime_pay
            
            details = {
                'regular_hours': attendance_data['regular_hours'],
                'overtime_hours': attendance_data['overtime_hours'],
                'hourly_rate': self.employee.base_salary,
                'overtime_rate': self.employee.base_salary * 1.5
            }
            
        elif self.employee.salary_structure == 'monthly':
            # Monthly employees: pro-rated salary
            days_in_month = 30  # Standard assumption, can be customized
            effective_days = (attendance_data['effective_hours'] / 8)  # Convert hours to days
            
            if effective_days > days_in_month:
                effective_days = days_in_month
            
            basic_salary = (self.employee.base_salary / days_in_month) * effective_days
            
            details = {
                'monthly_salary': self.employee.base_salary,
                'effective_days': effective_days,
                'days_in_month': days_in_month,
                'daily_rate': self.employee.base_salary / days_in_month
            }
            
        else:  # contractor
            # Contractors: fixed amount or based on deliverables
            basic_salary = self.employee.base_salary
            details = {
                'contract_amount': basic_salary,
                'payment_terms': 'Fixed contract'
            }
        
        return {
            'amount': basic_salary,
            'details': details,
            'component_id': self._get_component_id('BASIC')
        }
    
    def calculate_allowances(self, basic_salary):
        """
        Calculate allowances and benefits
        """
        allowances = []
        
        for comp_data in self.salary_components:
            component = comp_data['component']
            
            if component.component_type != 'earning' or component.code == 'BASIC':
                continue
            
            if component.calculation_type == 'fixed':
                amount = comp_data['amount']
                details = {'fixed_amount': amount}
                
            elif component.calculation_type == 'percentage':
                amount = basic_salary * (comp_data['amount'] / 100)
                details = {
                    'percentage': comp_data['amount'],
                    'base_amount': basic_salary
                }
                
            elif component.calculation_type == 'variable':
                # Variable calculations based on attendance or other factors
                amount = self._calculate_variable_component(component)
                details = {'variable_calculation': True}
                
            else:
                amount = 0
                details = {'error': 'Unknown calculation type'}
            
            allowances.append({
                'component': component,
                'amount': amount,
                'details': details,
                'component_id': component.id
            })
        
        return allowances
    
    def calculate_statutory_deductions(self, gross_pay):
        """
        Calculate statutory deductions (tax, social security, medicare)
        """
        deductions = []
        
        for comp_data in self.salary_components:
            component = comp_data['component']
            
            if not component.is_statutory or component.component_type != 'deduction':
                continue
            
            if component.code == 'TAX':
                # Calculate income tax
                tax_amount = self.tax_calculator.calculate_tax(gross_pay)
                details = self.tax_calculator.get_calculation_details()
                
            elif component.calculation_type == 'percentage':
                tax_amount = gross_pay * (comp_data['amount'] / 100)
                details = {
                    'percentage': comp_data['amount'],
                    'base_amount': gross_pay
                }
                
            elif component.calculation_type == 'fixed':
                tax_amount = comp_data['amount']
                details = {'fixed_amount': tax_amount}
                
            else:
                tax_amount = 0
                details = {'error': 'Unknown calculation type'}
            
            deductions.append({
                'component': component,
                'amount': tax_amount,
                'details': details,
                'component_id': component.id
            })
        
        return deductions
    
    def calculate_other_deductions(self, gross_pay):
        """
        Calculate non-statutory deductions (health insurance, retirement, etc.)
        """
        deductions = []
        
        for comp_data in self.salary_components:
            component = comp_data['component']
            
            if component.is_statutory or component.component_type != 'deduction':
                continue
            
            if component.calculation_type == 'percentage':
                amount = gross_pay * (comp_data['amount'] / 100)
                details = {
                    'percentage': comp_data['amount'],
                    'base_amount': gross_pay
                }
                
            elif component.calculation_type == 'fixed':
                amount = comp_data['amount']
                details = {'fixed_amount': amount}
                
            elif component.calculation_type == 'variable':
                amount = self._calculate_variable_component(component)
                details = {'variable_calculation': True}
                
            else:
                amount = 0
                details = {'error': 'Unknown calculation type'}
            
            deductions.append({
                'component': component,
                'amount': amount,
                'details': details,
                'component_id': component.id
            })
        
        return deductions
    
    def _calculate_variable_component(self, component):
        """
        Calculate variable components based on specific rules
        Can be extended for custom business logic
        """
        # Placeholder for variable calculations
        # In production, this would include complex business logic
        return component.default_amount or 0
    
    def _get_component_id(self, code):
        """Get component ID by code"""
        component = SalaryComponent.query.filter_by(code=code).first()
        return component.id if component else None
    
    def calculate(self):
        """
        Main calculation method
        Returns complete payroll breakdown
        """
        try:
            # Calculate attendance
            attendance_data = self.calculate_attendance_hours()
            
            # Calculate basic salary
            basic_salary_data = self.calculate_basic_salary(attendance_data)
            basic_salary = basic_salary_data['amount']
            
            # Calculate allowances
            allowances = self.calculate_allowances(basic_salary)
            total_allowances = sum(a['amount'] for a in allowances)
            
            # Calculate gross pay
            gross_pay = basic_salary + total_allowances
            
            # Calculate statutory deductions
            statutory_deductions = self.calculate_statutory_deductions(gross_pay)
            total_statutory = sum(d['amount'] for d in statutory_deductions)
            
            # Calculate other deductions
            other_deductions = self.calculate_other_deductions(gross_pay)
            total_other = sum(d['amount'] for d in other_deductions)
            
            # Calculate net pay
            total_deductions = total_statutory + total_other
            net_pay = gross_pay - total_deductions
            
            # Prepare response
            result = {
                'employee_id': self.employee.id,
                'employee_code': self.employee.emp_code,
                'employee_name': self.employee.full_name,
                'period_id': self.period.id,
                'period_name': self.period.period_name,
                'salary_structure': self.employee.salary_structure,
                
                'attendance': attendance_data,
                'basic_salary': basic_salary_data,
                
                'allowances': allowances,
                'statutory_deductions': statutory_deductions,
                'other_deductions': other_deductions,
                
                'totals': {
                    'gross_pay': gross_pay,
                    'total_statutory_deductions': total_statutory,
                    'total_other_deductions': total_other,
                    'total_deductions': total_deductions,
                    'net_pay': net_pay
                },
                
                'components': self._prepare_components_list(
                    basic_salary_data, 
                    allowances, 
                    statutory_deductions, 
                    other_deductions
                ),
                
                'calculation_date': self.calculation_date.isoformat(),
                'status': 'calculated'
            }
            
            return result
            
        except Exception as e:
            # Log error
            error_result = {
                'error': str(e),
                'employee_id': self.employee.id,
                'period_id': self.period.id,
                'status': 'error'
            }
            raise PayrollCalculationError(f"Payroll calculation failed: {str(e)}") from e
    
    def _prepare_components_list(self, basic_salary_data, allowances, 
                                statutory_deductions, other_deductions):
        """
        Prepare unified components list for database storage
        """
        components = []
        
        # Add basic salary
        components.append({
            'component_id': basic_salary_data['component_id'],
            'amount': basic_salary_data['amount'],
            'details': basic_salary_data['details']
        })
        
        # Add allowances
        for allowance in allowances:
            components.append({
                'component_id': allowance['component_id'],
                'amount': allowance['amount'],
                'details': allowance['details']
            })
        
        # Add deductions
        for deduction in statutory_deductions + other_deductions:
            components.append({
                'component_id': deduction['component_id'],
                'amount': deduction['amount'],
                'details': deduction['details']
            })
        
        return components
    
    def validate_calculation(self, result):
        """
        Validate payroll calculation results
        """
        errors = []
        
        # Check for negative amounts
        if result['totals']['net_pay'] < 0:
            errors.append("Net pay cannot be negative")
        
        # Check if deductions exceed gross pay
        if result['totals']['total_deductions'] > result['totals']['gross_pay']:
            errors.append("Deductions exceed gross pay")
        
        # Validate component amounts
        for component in result['components']:
            if component['amount'] < 0:
                errors.append(f"Component amount cannot be negative: {component.get('component_id')}")
        
        return {
            'is_valid': len(errors) == 0,
            'errors': errors,
            'warnings': []
        }


class PayrollCalculationError(Exception):
    """Custom exception for payroll calculation errors"""
    pass


# Helper functions for batch processing
def calculate_batch_payroll(employee_ids, period_id):
    """
    Calculate payroll for multiple employees
    """
    from app.models import Employee, PayrollPeriod
    
    results = []
    errors = []
    
    period = PayrollPeriod.query.get(period_id)
    if not period:
        raise ValueError(f"Payroll period {period_id} not found")
    
    for emp_id in employee_ids:
        try:
            employee = Employee.query.get(emp_id)
            if not employee:
                errors.append(f"Employee {emp_id} not found")
                continue
            
            if not employee.is_active:
                errors.append(f"Employee {employee.emp_code} is not active")
                continue
            
            calculator = PayrollCalculator(employee, period)
            result = calculator.calculate()
            results.append(result)
            
        except Exception as e:
            errors.append(f"Error calculating for employee {emp_id}: {str(e)}")
    
    return {
        'results': results,
        'errors': errors,
        'total_processed': len(results),
        'total_errors': len(errors)
    }


def create_payroll_summary(results):
    """
    Create summary from batch calculation results
    """
    if not results:
        return {}
    
    total_gross = sum(r['totals']['gross_pay'] for r in results)
    total_deductions = sum(r['totals']['total_deductions'] for r in results)
    total_net = sum(r['totals']['net_pay'] for r in results)
    
    # Count by salary structure
    structures = {}
    for r in results:
        struct = r['salary_structure']
        structures[struct] = structures.get(struct, 0) + 1
    
    # Department summary
    departments = {}
    for r in results:
        # This requires employee department info in results
        pass
    
    return {
        'total_employees': len(results),
        'total_gross_pay': total_gross,
        'total_deductions': total_deductions,
        'total_net_pay': total_net,
        'average_net_pay': total_net / len(results) if results else 0,
        'salary_structure_breakdown': structures,
        'calculation_timestamp': datetime.now().isoformat()
    }