from app import create_app, db
from app.models import User, Employee, Department, SalaryComponent, TaxConfig
from datetime import datetime
import json
import os

app = create_app()

@app.shell_context_processor
def make_shell_context():
    return {
        'db': db,
        'User': User,
        'Employee': Employee,
        'Department': Department,
        'SalaryComponent': SalaryComponent,
        'TaxConfig': TaxConfig
    }

@app.cli.command("init-db")
def init_db():
    """Initialize the database with default data"""
    print("Creating database tables...")
    db.create_all()
    
    # Create default admin user
    admin = User(
        username='admin',
        email='admin@company.com',
        role='admin'
    )
    admin.set_password('admin123')
    db.session.add(admin)
    print("✓ Created admin user (admin/admin123)")
    
    # Create payroll manager user
    manager = User(
        username='manager',
        email='manager@company.com',
        role='payroll_manager'
    )
    manager.set_password('manager123')
    db.session.add(manager)
    print("✓ Created payroll manager (manager/manager123)")
    
    # Create departments
    departments = [
        Department(code='IT', name='Information Technology', cost_center='CC-IT', location='Headquarters'),
        Department(code='HR', name='Human Resources', cost_center='CC-HR', location='Headquarters'),
        Department(code='SALES', name='Sales Department', cost_center='CC-SALES', location='Branch A'),
        Department(code='OPS', name='Operations', cost_center='CC-OPS', location='Warehouse'),
        Department(code='FIN', name='Finance', cost_center='CC-FIN', location='Headquarters')
    ]
    
    for dept in departments:
        db.session.add(dept)
    print("✓ Created 5 departments")
    
    db.session.commit()
    
    # Create salary components
    components = [
        # Earnings
        SalaryComponent(code='BASIC', name='Basic Salary', component_type='earning', 
                       calculation_type='fixed', is_taxable=True, applies_to='all'),
        SalaryComponent(code='OVERTIME', name='Overtime Pay', component_type='earning',
                       calculation_type='variable', is_taxable=True, applies_to='hourly'),
        SalaryComponent(code='BONUS', name='Performance Bonus', component_type='earning',
                       calculation_type='percentage', default_amount=10, is_taxable=True, applies_to='all'),
        SalaryComponent(code='HOUSING', name='Housing Allowance', component_type='earning',
                       calculation_type='percentage', default_amount=15, is_taxable=True, applies_to='monthly'),
        SalaryComponent(code='TRANSPORT', name='Transport Allowance', component_type='earning',
                       calculation_type='fixed', default_amount=200, is_taxable=False, applies_to='all'),
        SalaryComponent(code='MEAL', name='Meal Allowance', component_type='earning',
                       calculation_type='fixed', default_amount=150, is_taxable=False, applies_to='all'),
        # Deductions
        SalaryComponent(code='TAX', name='Income Tax', component_type='deduction',
                       calculation_type='variable', is_taxable=False, is_statutory=True, applies_to='all'),
        SalaryComponent(code='SS', name='Social Security', component_type='deduction',
                       calculation_type='percentage', default_amount=6.2, is_taxable=False, 
                       is_statutory=True, applies_to='all'),
        SalaryComponent(code='MEDICARE', name='Medicare', component_type='deduction',
                       calculation_type='percentage', default_amount=1.45, is_taxable=False,
                       is_statutory=True, applies_to='all'),
        SalaryComponent(code='HEALTH', name='Health Insurance', component_type='deduction',
                       calculation_type='fixed', default_amount=150, is_taxable=True, applies_to='all'),
        SalaryComponent(code='RETIREMENT', name='Retirement Plan', component_type='deduction',
                       calculation_type='percentage', default_amount=5, is_taxable=False, applies_to='all'),
        SalaryComponent(code='LOAN', name='Loan Repayment', component_type='deduction',
                       calculation_type='fixed', default_amount=100, is_taxable=False, applies_to='all')
    ]
    
    for comp in components:
        db.session.add(comp)
    print("✓ Created 12 salary components")
    
    # Create tax configuration
    tax_brackets = [
        {"min": 0, "max": 11000, "rate": 10},
        {"min": 11000, "max": 44725, "rate": 12},
        {"min": 44725, "max": 95375, "rate": 22},
        {"min": 95375, "max": 182100, "rate": 24},
        {"min": 182100, "max": 231250, "rate": 32},
        {"min": 231250, "max": 578125, "rate": 35},
        {"min": 578125, "max": None, "rate": 37}
    ]
    
    tax_config = TaxConfig(
        jurisdiction='US-Federal',
        year=2024,
        filing_status='single',
        standard_deduction=13850
    )
    tax_config.set_brackets(tax_brackets)
    db.session.add(tax_config)
    print("✓ Created tax configuration")
    
    db.session.commit()
    
    # Create sample employee (for testing)
    from datetime import date
    employee = Employee(
        emp_code='EMP0001',
        first_name='John',
        last_name='Doe',
        email='john.doe@company.com',
        phone='+1-555-0100',
        address='123 Main St, Anytown, USA',
        hire_date=date(2020, 1, 15),
        department_id=1,
        salary_structure='monthly',
        base_salary=5000.00,
        bank_account='1234567890',
        tax_id='123-45-6789',
        is_active=True
    )
    db.session.add(employee)
    
    # Create user for employee
    emp_user = User(
        username='john.doe',
        email='john.doe@company.com',
        role='employee'
    )
    emp_user.set_password('employee123')
    db.session.add(emp_user)
    
    employee.user_id = emp_user.id
    db.session.commit()
    print("✓ Created sample employee (john.doe/employee123)")
    
    print("\n✅ Database initialization complete!")
    print("\nDefault users created:")
    print("  Admin: admin / admin123")
    print("  Payroll Manager: manager / manager123")
    print("  Employee: john.doe / employee123")

@app.cli.command("seed-employees")
def seed_employees():
    """Seed database with more sample employees"""
    from faker import Faker
    import random
    from datetime import date, timedelta
    
    fake = Faker()
    
    # Get existing departments
    departments = Department.query.all()
    if not departments:
        print("❌ Please run 'init-db' first to create departments")
        return
    
    print(f"Seeding employees...")
    
    # Create 20 more employees
    for i in range(2, 22):  # Start from 2 since we already have EMP0001
        dept = random.choice(departments)
        salary_structure = random.choice(['hourly', 'monthly', 'monthly', 'contractor'])
        
        if salary_structure == 'hourly':
            base_salary = round(random.uniform(15, 50), 2)  # Hourly rate
        else:
            base_salary = round(random.uniform(3000, 10000), 2)  # Monthly salary
        
        # Create employee
        employee = Employee(
            emp_code=f'EMP{str(i).zfill(4)}',
            first_name=fake.first_name(),
            last_name=fake.last_name(),
            email=fake.email(),
            phone=fake.phone_number()[:20],
            address=fake.address(),
            hire_date=fake.date_between(start_date='-5y', end_date='today'),
            department_id=dept.id,
            salary_structure=salary_structure,
            base_salary=base_salary,
            bank_account=fake.bban(),
            tax_id=fake.ssn(),
            is_active=random.choices([True, False], weights=[0.9, 0.1])[0]
        )
        
        db.session.add(employee)
    
    db.session.commit()
    print(f"✓ Added 20 sample employees")

@app.cli.command("create-payroll-period")
def create_payroll_period():
    """Create a sample payroll period for current month"""
    from datetime import date, datetime
    from app.models import PayrollPeriod
    
    # Create payroll period for current month
    today = date.today()
    start_date = date(today.year, today.month, 1)
    
    if today.month == 12:
        end_date = date(today.year, 12, 31)
    else:
        end_date = date(today.year, today.month + 1, 1) - timedelta(days=1)
    
    period = PayrollPeriod(
        period_name=f"{today.strftime('%B %Y')} Payroll",
        start_date=start_date,
        end_date=end_date,
        status='draft'
    )
    
    db.session.add(period)
    db.session.commit()
    
    print(f"✓ Created payroll period: {period.period_name}")
    print(f"  Start: {start_date}, End: {end_date}")
    print(f"  Status: {period.status}")

if __name__ == '__main__':
    app.run(debug=True)