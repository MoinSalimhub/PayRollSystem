import os
from datetime import datetime, timedelta
from celery import group, chain
from app.celery_config import make_celery
from app import create_app, db
from app.models import Employee, PayrollPeriod, PayrollTransaction, AuditLog
from app.utils import send_email_notification
import pandas as pd
import json

# Create Celery app
app = create_app()
celery = make_celery(app)

@celery.task(bind=True, max_retries=3, default_retry_delay=30)
def process_payroll_for_period(self, period_id, user_id):
    """
    Process payroll for a specific period (background task)
    """
    try:
        from app.payroll_calculator import PayrollCalculator
        
        with app.app_context():
            period = PayrollPeriod.query.get(period_id)
            if not period:
                raise ValueError(f"Payroll period {period_id} not found")
            
            if period.status != 'draft':
                raise ValueError(f"Payroll period {period_id} is already processed")
            
            # Update status to processing
            period.status = 'processing'
            db.session.commit()
            
            # Get active employees
            employees = Employee.query.filter_by(is_active=True).all()
            
            # Process each employee's payroll
            total_amount = 0
            processed_count = 0
            
            for employee in employees:
                try:
                    # Calculate payroll for employee
                    calculator = PayrollCalculator(employee, period)
                    result = calculator.calculate()
                    
                    # Save transactions
                    for component in result['components']:
                        transaction = PayrollTransaction(
                            employee_id=employee.id,
                            period_id=period.id,
                            component_id=component['component_id'],
                            amount=component['amount'],
                            calculation_details=json.dumps(component.get('details', {}))
                        )
                        db.session.add(transaction)
                    
                    total_amount += result['net_pay']
                    processed_count += 1
                    
                    # Update progress
                    self.update_state(
                        state='PROGRESS',
                        meta={
                            'current': processed_count,
                            'total': len(employees),
                            'status': f'Processing {employee.full_name}'
                        }
                    )
                    
                except Exception as e:
                    # Log error but continue with other employees
                    audit_log = AuditLog(
                        user_id=user_id,
                        action='PAYROLL_PROCESS_ERROR',
                        entity_type='Employee',
                        entity_id=employee.id,
                        details=f"Error processing payroll: {str(e)}"
                    )
                    db.session.add(audit_log)
                    continue
            
            # Update payroll period
            period.status = 'processed'
            period.processed_at = datetime.utcnow()
            period.processed_by = user_id
            period.total_amount = total_amount
            period.employee_count = processed_count
            
            db.session.commit()
            
            # Log success
            audit_log = AuditLog(
                user_id=user_id,
                action='PAYROLL_PROCESSED',
                entity_type='PayrollPeriod',
                entity_id=period.id,
                details=f"Processed payroll for {processed_count} employees"
            )
            db.session.add(audit_log)
            db.session.commit()
            
            return {
                'success': True,
                'period_id': period.id,
                'employee_count': processed_count,
                'total_amount': total_amount
            }
            
    except Exception as e:
        # Update period status to failed
        with app.app_context():
            period = PayrollPeriod.query.get(period_id)
            if period:
                period.status = 'failed'
                db.session.commit()
            
            audit_log = AuditLog(
                user_id=user_id,
                action='PAYROLL_PROCESS_FAILED',
                entity_type='PayrollPeriod',
                entity_id=period_id,
                details=f"Payroll processing failed: {str(e)}"
            )
            db.session.add(audit_log)
            db.session.commit()
        
        raise self.retry(exc=e)

@celery.task
def generate_payroll_report(period_id, report_type, user_id):
    """
    Generate payroll report in background
    """
    try:
        with app.app_context():
            from app.pdf_generator import pdf_generator
            
            period = PayrollPeriod.query.get(period_id)
            if not period:
                raise ValueError(f"Payroll period {period_id} not found")
            
            # Get payroll data
            transactions = PayrollTransaction.query.filter_by(period_id=period_id).all()
            employees = {t.employee_id: t.employee for t in transactions}
            
            # Prepare report data
            report_data = {
                'period': {
                    'id': period.id,
                    'name': period.period_name,
                    'start_date': period.start_date.isoformat(),
                    'end_date': period.end_date.isoformat()
                },
                'employees': [],
                'summary': {
                    'employee_count': len(set([t.employee_id for t in transactions])),
                    'total_gross': 0,
                    'total_deductions': 0,
                    'total_net': 0
                }
            }
            
            # Group by employee
            employee_totals = {}
            for transaction in transactions:
                emp_id = transaction.employee_id
                if emp_id not in employee_totals:
                    employee_totals[emp_id] = {
                        'earnings': 0,
                        'deductions': 0
                    }
                
                if transaction.component.component_type == 'earning':
                    employee_totals[emp_id]['earnings'] += transaction.amount
                else:
                    employee_totals[emp_id]['deductions'] += transaction.amount
            
            # Build employee data
            for emp_id, totals in employee_totals.items():
                employee = employees[emp_id]
                gross_pay = totals['earnings']
                deductions = totals['deductions']
                net_pay = gross_pay - deductions
                
                report_data['employees'].append({
                    'emp_code': employee.emp_code,
                    'full_name': employee.full_name,
                    'gross_pay': gross_pay,
                    'deductions': deductions,
                    'net_pay': net_pay,
                    'department': employee.department.name if employee.department else None
                })
                
                report_data['summary']['total_gross'] += gross_pay
                report_data['summary']['total_deductions'] += deductions
                report_data['summary']['total_net'] += net_pay
            
            # Calculate average
            if report_data['summary']['employee_count'] > 0:
                report_data['summary']['average_net'] = (
                    report_data['summary']['total_net'] / report_data['summary']['employee_count']
                )
            else:
                report_data['summary']['average_net'] = 0
            
            # Company info
            company_info = {
                'name': app.config.get('COMPANY_NAME', 'Payroll System'),
                'address': app.config.get('COMPANY_ADDRESS', ''),
                'phone': app.config.get('COMPANY_PHONE', ''),
                'email': app.config.get('COMPANY_EMAIL', ''),
                'tax_id': app.config.get('COMPANY_TAX_ID', '')
            }
            
            # Generate PDF
            if report_type == 'detailed':
                pdf_buffer = pdf_generator.generate_payroll_report(report_data, company_info)
            else:
                pdf_buffer = pdf_generator.generate_payslip(report_data, company_info)
            
            # Save to file
            report_dir = os.path.join(app.config['UPLOAD_FOLDER'], 'reports')
            os.makedirs(report_dir, exist_ok=True)
            
            filename = f"payroll_report_{period_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
            filepath = os.path.join(report_dir, filename)
            
            with open(filepath, 'wb') as f:
                f.write(pdf_buffer.read())
            
            # Log action
            audit_log = AuditLog(
                user_id=user_id,
                action='REPORT_GENERATED',
                entity_type='PayrollPeriod',
                entity_id=period_id,
                details=f"Generated {report_type} report"
            )
            db.session.add(audit_log)
            db.session.commit()
            
            return {
                'success': True,
                'filepath': filepath,
                'filename': filename
            }
            
    except Exception as e:
        with app.app_context():
            audit_log = AuditLog(
                user_id=user_id,
                action='REPORT_GENERATION_FAILED',
                entity_type='PayrollPeriod',
                entity_id=period_id,
                details=f"Report generation failed: {str(e)}"
            )
            db.session.add(audit_log)
            db.session.commit()
        
        raise

@celery.task
def send_payslips_email(period_id, user_id):
    """
    Send payslips to employees via email
    """
    try:
        with app.app_context():
            period = PayrollPeriod.query.get(period_id)
            if not period:
                raise ValueError(f"Payroll period {period_id} not found")
            
            # Get employees with processed payroll
            transactions = PayrollTransaction.query.filter_by(period_id=period_id).all()
            employee_ids = set([t.employee_id for t in transactions])
            
            for emp_id in employee_ids:
                try:
                    # Generate individual payslip
                    from app.pdf_generator import pdf_generator
                    
                    employee = Employee.query.get(emp_id)
                    if not employee or not employee.email:
                        continue
                    
                    # Prepare payslip data
                    employee_transactions = [t for t in transactions if t.employee_id == emp_id]
                    
                    earnings = []
                    deductions = []
                    gross_pay = 0
                    total_deductions = 0
                    
                    for trans in employee_transactions:
                        if trans.component.component_type == 'earning':
                            earnings.append({
                                'name': trans.component.name,
                                'amount': trans.amount
                            })
                            gross_pay += trans.amount
                        else:
                            deductions.append({
                                'name': trans.component.name,
                                'amount': trans.amount
                            })
                            total_deductions += trans.amount
                    
                    net_pay = gross_pay - total_deductions
                    
                    payslip_data = {
                        'employee': {
                            'emp_code': employee.emp_code,
                            'full_name': employee.full_name,
                            'department': employee.department.name if employee.department else None,
                            'bank_account': employee.bank_account
                        },
                        'period': {
                            'id': period.id,
                            'name': period.period_name,
                            'start_date': period.start_date.isoformat(),
                            'end_date': period.end_date.isoformat()
                        },
                        'earnings': earnings,
                        'deductions': deductions,
                        'gross_pay': gross_pay,
                        'total_deductions': total_deductions,
                        'net_pay': net_pay,
                        'payslip_id': f"PS{period.id:06d}{employee.id:06d}"
                    }
                    
                    # Company info
                    company_info = {
                        'name': app.config.get('COMPANY_NAME', 'Payroll System'),
                        'address': app.config.get('COMPANY_ADDRESS', ''),
                        'phone': app.config.get('COMPANY_PHONE', ''),
                        'email': app.config.get('COMPANY_EMAIL', ''),
                        'tax_id': app.config.get('COMPANY_TAX_ID', '')
                    }
                    
                    # Generate PDF
                    pdf_buffer = pdf_generator.generate_payslip(payslip_data, company_info)
                    
                    # Send email
                    subject = f"Payslip for {period.period_name}"
                    body = f"""
                    Dear {employee.first_name},
                    
                    Please find attached your payslip for the period {period.period_name}.
                    
                    Gross Pay: ${gross_pay:.2f}
                    Deductions: ${total_deductions:.2f}
                    Net Pay: ${net_pay:.2f}
                    
                    If you have any questions, please contact HR.
                    
                    Regards,
                    {company_info['name']} Payroll Department
                    """
                    
                    send_email_notification(
                        to_email=employee.email,
                        subject=subject,
                        body=body,
                        attachments=[{
                            'filename': f'payslip_{employee.emp_code}_{period.period_name}.pdf',
                            'content': pdf_buffer.getvalue(),
                            'content_type': 'application/pdf'
                        }]
                    )
                    
                except Exception as e:
                    # Log error but continue with other employees
                    audit_log = AuditLog(
                        user_id=user_id,
                        action='PAYSLIP_EMAIL_ERROR',
                        entity_type='Employee',
                        entity_id=emp_id,
                        details=f"Error sending payslip email: {str(e)}"
                    )
                    db.session.add(audit_log)
                    continue
            
            db.session.commit()
            
            return {
                'success': True,
                'message': f"Payslips sent to {len(employee_ids)} employees"
            }
            
    except Exception as e:
        with app.app_context():
            audit_log = AuditLog(
                user_id=user_id,
                action='PAYSLIPS_EMAIL_FAILED',
                entity_type='PayrollPeriod',
                entity_id=period_id,
                details=f"Sending payslip emails failed: {str(e)}"
            )
            db.session.add(audit_log)
            db.session.commit()
        
        raise

@celery.task
def import_employees_from_csv(filepath, user_id):
    """
    Import employees from CSV file
    """
    try:
        with app.app_context():
            # Read CSV file
            df = pd.read_csv(filepath)
            
            imported_count = 0
            error_count = 0
            errors = []
            
            for index, row in df.iterrows():
                try:
                    # Validate required fields
                    required_fields = ['emp_code', 'first_name', 'last_name', 'email', 'hire_date']
                    for field in required_fields:
                        if pd.isna(row.get(field)):
                            errors.append(f"Row {index + 2}: Missing required field '{field}'")
                            error_count += 1
                            continue
                    
                    # Check if employee already exists
                    existing = Employee.query.filter_by(emp_code=row['emp_code']).first()
                    if existing:
                        errors.append(f"Row {index + 2}: Employee code {row['emp_code']} already exists")
                        error_count += 1
                        continue
                    
                    # Create employee
                    employee = Employee(
                        emp_code=str(row['emp_code']).strip(),
                        first_name=str(row['first_name']).strip(),
                        last_name=str(row['last_name']).strip(),
                        email=str(row['email']).strip().lower(),
                        phone=str(row.get('phone', '')).strip(),
                        address=str(row.get('address', '')).strip(),
                        hire_date=pd.to_datetime(row['hire_date']).date(),
                        department_id=row.get('department_id'),
                        salary_structure=row.get('salary_structure', 'monthly'),
                        base_salary=float(row.get('base_salary', 0)),
                        bank_account=str(row.get('bank_account', '')).strip(),
                        tax_id=str(row.get('tax_id', '')).strip(),
                        is_active=bool(row.get('is_active', True))
                    )
                    
                    db.session.add(employee)
                    imported_count += 1
                    
                except Exception as e:
                    errors.append(f"Row {index + 2}: {str(e)}")
                    error_count += 1
            
            db.session.commit()
            
            # Log import
            audit_log = AuditLog(
                user_id=user_id,
                action='EMPLOYEES_IMPORTED',
                details=f"Imported {imported_count} employees, {error_count} errors"
            )
            db.session.add(audit_log)
            db.session.commit()
            
            # Delete the uploaded file
            if os.path.exists(filepath):
                os.remove(filepath)
            
            return {
                'success': True,
                'imported_count': imported_count,
                'error_count': error_count,
                'errors': errors[:10]  # Return first 10 errors only
            }
            
    except Exception as e:
        with app.app_context():
            audit_log = AuditLog(
                user_id=user_id,
                action='EMPLOYEES_IMPORT_FAILED',
                details=f"Employee import failed: {str(e)}"
            )
            db.session.add(audit_log)
            db.session.commit()
        
        raise

@celery.task
def cleanup_old_data(days_to_keep=365):
    """
    Cleanup old payroll data
    """
    try:
        with app.app_context():
            cutoff_date = datetime.utcnow() - timedelta(days=days_to_keep)
            
            # Archive and delete old payroll periods
            old_periods = PayrollPeriod.query.filter(
                PayrollPeriod.created_at < cutoff_date,
                PayrollPeriod.status == 'processed'
            ).all()
            
            deleted_count = 0
            for period in old_periods:
                # Delete related transactions first
                PayrollTransaction.query.filter_by(period_id=period.id).delete()
                db.session.delete(period)
                deleted_count += 1
            
            # Cleanup old audit logs
            old_logs = AuditLog.query.filter(AuditLog.created_at < cutoff_date).delete()
            
            db.session.commit()
            
            return {
                'success': True,
                'deleted_periods': deleted_count,
                'deleted_logs': old_logs
            }
            
    except Exception as e:
        raise

@celery.task
def send_payroll_reminders():
    """
    Send reminders for upcoming payroll processing
    """
    try:
        with app.app_context():
            # Find upcoming payroll periods (within next 3 days)
            upcoming_date = datetime.utcnow().date() + timedelta(days=3)
            
            upcoming_periods = PayrollPeriod.query.filter(
                PayrollPeriod.start_date <= upcoming_date,
                PayrollPeriod.end_date >= datetime.utcnow().date(),
                PayrollPeriod.status == 'draft'
            ).all()
            
            if not upcoming_periods:
                return {'success': True, 'message': 'No upcoming payroll periods'}
            
            # Get payroll managers
            from app.models import User
            managers = User.query.filter(
                User.role.in_(['admin', 'payroll_manager']),
                User.is_active == True
            ).all()
            
            for manager in managers:
                for period in upcoming_periods:
                    subject = f"Reminder: Payroll Processing for {period.period_name}"
                    body = f"""
                    Dear {manager.username},
                    
                    This is a reminder that payroll processing is due for:
                    
                    Period: {period.period_name}
                    Dates: {period.start_date} to {period.end_date}
                    Due Date: {period.end_date}
                    
                    Please process the payroll before the due date.
                    
                    Regards,
                    Payroll System
                    """
                    
                    send_email_notification(
                        to_email=manager.email,
                        subject=subject,
                        body=body
                    )
            
            return {
                'success': True,
                'message': f"Reminders sent for {len(upcoming_periods)} periods"
            }
            
    except Exception as e:
        raise