# test_payroll.py
from app import create_app, db
from app.models import Employee, PayrollPeriod
from app.payroll_calculator import PayrollCalculator
from datetime import date

app = create_app()

with app.app_context():
    # Create test data
    test_employee = Employee(
        emp_code='TEST001',
        first_name='Test',
        last_name='Employee',
        email='test@example.com',
        hire_date=date.today(),
        salary_structure='monthly',
        base_salary=5000.00,
        is_active=True
    )
    
    test_period = PayrollPeriod(
        period_name='Test Period',
        start_date=date(2024, 1, 1),
        end_date=date(2024, 1, 31),
        status='draft'
    )
    
    # Test the calculator
    try:
        calculator = PayrollCalculator(test_employee, test_period)
        result = calculator.calculate()
        print("Payroll calculation successful!")
        print(f"Gross Pay: ${result['totals']['gross_pay']:.2f}")
        print(f"Net Pay: ${result['totals']['net_pay']:.2f}")
    except Exception as e:
        print(f"Error: {e}")