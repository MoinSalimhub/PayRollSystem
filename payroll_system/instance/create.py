# create_database.py
from app import create_app, db
from app.models import User, Employee, Department, SalaryComponent, TaxConfig, PayrollPeriod
from datetime import date

app = create_app()

with app.app_context():
    print("Creating database tables...")
    
    # Drop all existing tables
    db.drop_all()
    
    # Create all tables
    db.create_all()
    
    print("Tables created successfully!")
    
    # Create default admin user
    admin = User(
        username='admin',
        email='admin@company.com',
        role='admin'
    )
    admin.set_password('admin123')
    db.session.add(admin)
    
    # Create payroll manager
    manager = User(
        username='manager',
        email='manager@company.com',
        role='payroll_manager'
    )
    manager.set_password('manager123')
    db.session.add(manager)
    
    # Create employee user
    employee_user = User(
        username='john.doe',
        email='john.doe@company.com',
        role='employee'
    )
    employee_user.set_password('employee123')
    db.session.add(employee_user)
    
    # Create departments
    departments = [
        Department(code='IT', name='Information Technology', cost_center='CC-IT', location='Headquarters'),
        Department(code='HR', name='Human Resources', cost_center='CC-HR', location='Headquarters'),
        Department(code='SALES', name='Sales Department', cost_center='CC-SALES', location='Branch A'),
        Department(code='OPS', name='Operations', cost_center='CC-OPS', location='Warehouse')
    ]
    
    for dept in departments:
        db.session.add(dept)
    
    db.session.commit()
    print("Departments created!")
    
    # Create salary components
    components = [
        # Earnings
        SalaryComponent(code='BASIC', name='Basic Salary', component_type='earning', 
                       calculation_type='fixed', is_taxable=True, applies_to='all'),
        SalaryComponent(code='OVERTIME', name='Overtime Pay', component_type='earning',
                       calculation_type='variable', is_taxable=True, applies_to='hourly'),
        SalaryComponent(code='HOUSING', name='Housing Allowance', component_type='earning',
                       calculation_type='percentage', default_amount=10, is_taxable=True, applies_to='monthly'),
        SalaryComponent(code='TRANSPORT', name='Transport Allowance', component_type='earning',
                       calculation_type='fixed', default_amount=200, is_taxable=False, applies_to='all'),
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
                       calculation_type='percentage', default_amount=5, is_taxable=False, applies_to='all')
    ]
    
    for comp in components:
        db.session.add(comp)
    
    # Create tax configuration
    tax_brackets = [
        {"min": 0, "max": 11600, "rate": 10},
        {"min": 11600, "max": 47150, "rate": 12},
        {"min": 47150, "max": 100525, "rate": 22},
        {"min": 100525, "max": 191950, "rate": 24},
        {"min": 191950, "max": 243725, "rate": 32},
        {"min": 243725, "max": 609350, "rate": 35},
        {"min": 609350, "max": None, "rate": 37}
    ]
    
    tax_config = TaxConfig(
        jurisdiction='US-Federal',
        year=2024,
        filing_status='single',
        standard_deduction=14600
    )
    tax_config.set_brackets(tax_brackets)
    db.session.add(tax_config)
    
    db.session.commit()
    print("Salary components and tax config created!")
    
    # Create sample employee for john.doe user
    hr_dept = Department.query.filter_by(code='HR').first()
    if hr_dept and employee_user:
        employee = Employee(
            emp_code='EMP001',
            first_name='John',
            last_name='Doe',
            email='john.doe@company.com',
            phone='+1-555-0123',
            address='123 Main St, Anytown, USA',
            hire_date=date(2023, 1, 15),
            department_id=hr_dept.id,
            salary_structure='monthly',
            base_salary=5000.00,
            bank_account='US1234567890',
            tax_id='123-45-6789',
            is_active=True,
            user_id=employee_user.id
        )
        db.session.add(employee)
        db.session.commit()
        print("Sample employee created for john.doe!")
    
    print("\nDatabase initialization complete!")
    print("\nDefault login credentials:")
    print("  Admin: admin / admin123")
    print("  Payroll Manager: manager / manager123")
    print("  Employee: john.doe / employee123")