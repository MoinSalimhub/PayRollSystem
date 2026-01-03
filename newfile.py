import os
from pathlib import Path

def create_folder_structure():
    """Creates the folder structure for the payroll system"""
    
    base_dir = Path("payroll_system")
    
    # List of all directories to create
    directories = [
        base_dir,
        base_dir / "instance",
        base_dir / "app",
        base_dir / "app" / "static" / "css",
        base_dir / "app" / "static" / "js",
        base_dir / "app" / "static" / "images",
        base_dir / "app" / "templates" / "auth",
        base_dir / "app" / "templates" / "dashboard",
        base_dir / "app" / "templates" / "employees",
        base_dir / "app" / "templates" / "payroll",
        base_dir / "app" / "templates" / "reports",
        base_dir / "app" / "templates" / "self_service",
        base_dir / "app" / "api",
        base_dir / "app" / "services",
        base_dir / "migrations" / "versions",
        base_dir / "tests",
        base_dir / "scripts",
        base_dir / "uploads" / "attendance",
        base_dir / "uploads" / "documents",
        base_dir / "uploads" / "exports",
        base_dir / "docs",
    ]
    
    # List of all files to create (empty)
    files = [
        # Root files
        base_dir / ".env.example",
        base_dir / ".gitignore",
        base_dir / "README.md",
        base_dir / "requirements.txt",
        base_dir / "config.py",
        base_dir / "run.py",
        base_dir / "app.py",
        
        # App files
        base_dir / "app" / "__init__.py",
        base_dir / "app" / "models.py",
        base_dir / "app" / "auth.py",
        base_dir / "app" / "routes.py",
        base_dir / "app" / "forms.py",
        base_dir / "app" / "payroll_calculator.py",
        base_dir / "app" / "tax_calculator.py",
        base_dir / "app" / "utils.py",
        base_dir / "app" / "decorators.py",
        
        # Static files
        base_dir / "app" / "static" / "css" / "style.css",
        base_dir / "app" / "static" / "css" / "dashboard.css",
        base_dir / "app" / "static" / "css" / "payroll.css",
        base_dir / "app" / "static" / "js" / "main.js",
        base_dir / "app" / "static" / "js" / "dashboard.js",
        base_dir / "app" / "static" / "js" / "payroll.js",
        base_dir / "app" / "static" / "js" / "employees.js",
        base_dir / "app" / "static" / "js" / "reports.js",
        base_dir / "app" / "static" / "js" / "utils.js",
        base_dir / "app" / "static" / "images" / "logo.png",
        base_dir / "app" / "static" / "images" / "favicon.ico",
        
        # Template files
        base_dir / "app" / "templates" / "base.html",
        base_dir / "app" / "templates" / "index.html",
        base_dir / "app" / "templates" / "auth" / "login.html",
        base_dir / "app" / "templates" / "auth" / "register.html",
        base_dir / "app" / "templates" / "dashboard" / "index.html",
        base_dir / "app" / "templates" / "employees" / "list.html",
        base_dir / "app" / "templates" / "employees" / "add.html",
        base_dir / "app" / "templates" / "employees" / "edit.html",
        base_dir / "app" / "templates" / "employees" / "view.html",
        base_dir / "app" / "templates" / "employees" / "attendance.html",
        base_dir / "app" / "templates" / "payroll" / "periods.html",
        base_dir / "app" / "templates" / "payroll" / "process.html",
        base_dir / "app" / "templates" / "payroll" / "preview.html",
        base_dir / "app" / "templates" / "payroll" / "review.html",
        base_dir / "app" / "templates" / "payroll" / "payslip.html",
        base_dir / "app" / "templates" / "payroll" / "history.html",
        base_dir / "app" / "templates" / "reports" / "index.html",
        base_dir / "app" / "templates" / "reports" / "payroll_register.html",
        base_dir / "app" / "templates" / "reports" / "tax_summary.html",
        base_dir / "app" / "templates" / "reports" / "department_cost.html",
        base_dir / "app" / "templates" / "self_service" / "dashboard.html",
        base_dir / "app" / "templates" / "self_service" / "payslips.html",
        base_dir / "app" / "templates" / "self_service" / "profile.html",
        
        # API files
        base_dir / "app" / "api" / "__init__.py",
        base_dir / "app" / "api" / "payroll.py",
        base_dir / "app" / "api" / "employees.py",
        base_dir / "app" / "api" / "reports.py",
        base_dir / "app" / "api" / "attendance.py",
        base_dir / "app" / "api" / "tax.py",
        
        # Services files
        base_dir / "app" / "services" / "__init__.py",
        base_dir / "app" / "services" / "payroll_service.py",
        base_dir / "app" / "services" / "tax_service.py",
        base_dir / "app" / "services" / "pdf_service.py",
        base_dir / "app" / "services" / "export_service.py",
        base_dir / "app" / "services" / "validation_service.py",
        
        # Migrations files
        base_dir / "migrations" / "env.py",
        base_dir / "migrations" / "README",
        base_dir / "migrations" / "script.py.mako",
        
        # Test files
        base_dir / "tests" / "__init__.py",
        base_dir / "tests" / "conftest.py",
        base_dir / "tests" / "test_models.py",
        base_dir / "tests" / "test_calculations.py",
        base_dir / "tests" / "test_api.py",
        base_dir / "tests" / "test_auth.py",
        base_dir / "tests" / "test_services.py",
        
        # Script files
        base_dir / "scripts" / "seed_data.py",
        base_dir / "scripts" / "create_admin.py",
        base_dir / "scripts" / "backup_database.py",
        base_dir / "scripts" / "generate_reports.py",
        
        # Documentation files
        base_dir / "docs" / "api.md",
        base_dir / "docs" / "deployment.md",
        base_dir / "docs" / "database.md",
        base_dir / "docs" / "user_guide.md",
    ]
    
    print("Creating folder structure...")
    
    # Create all directories
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)
        print(f"Created directory: {directory}")
    
    # Create all files (empty)
    for file_path in files:
        if not file_path.exists():
            file_path.touch()
            print(f"Created file: {file_path}")
        else:
            print(f"File already exists: {file_path}")
    
    # Note: payroll.db will be auto-generated by the application
    print("\nFolder structure created successfully!")
    print(f"Base directory: {base_dir.absolute()}")
    print("Note: payroll.db will be auto-generated in the instance folder")

if __name__ == "__main__":
    create_folder_structure()