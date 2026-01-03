import csv
import io
import pandas as pd
from datetime import datetime
from flask import Response
from app.models import Employee, PayrollPeriod, PayrollTransaction

class DataExporter:
    @staticmethod
    def export_employees_to_csv(filters=None):
        """
        Export employees data to CSV
        """
        query = Employee.query
        
        # Apply filters
        if filters:
            if filters.get('department_id'):
                query = query.filter_by(department_id=filters['department_id'])
            if filters.get('is_active') is not None:
                query = query.filter_by(is_active=filters['is_active'])
            if filters.get('salary_structure'):
                query = query.filter_by(salary_structure=filters['salary_structure'])
        
        employees = query.all()
        
        # Create CSV in memory
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Write header
        writer.writerow([
            'Employee ID', 'First Name', 'Last Name', 'Email', 'Phone',
            'Department', 'Hire Date', 'Salary Structure', 'Base Salary',
            'Bank Account', 'Tax ID', 'Status'
        ])
        
        # Write data
        for emp in employees:
            writer.writerow([
                emp.emp_code,
                emp.first_name,
                emp.last_name,
                emp.email,
                emp.phone or '',
                emp.department.name if emp.department else '',
                emp.hire_date.strftime('%Y-%m-%d'),
                emp.salary_structure,
                emp.base_salary,
                emp.bank_account or '',
                emp.tax_id or '',
                'Active' if emp.is_active else 'Inactive'
            ])
        
        output.seek(0)
        return output
    
    @staticmethod
    def export_payroll_to_csv(period_id):
        """
        Export payroll data for a period to CSV
        """
        period = PayrollPeriod.query.get_or_404(period_id)
        
        # Get payroll transactions
        transactions = PayrollTransaction.query.filter_by(period_id=period_id).all()
        
        # Group by employee
        employee_data = {}
        for trans in transactions:
            emp_id = trans.employee_id
            if emp_id not in employee_data:
                employee_data[emp_id] = {
                    'employee': trans.employee,
                    'earnings': 0,
                    'deductions': 0,
                    'components': {}
                }
            
            if trans.component.component_type == 'earning':
                employee_data[emp_id]['earnings'] += trans.amount
            else:
                employee_data[emp_id]['deductions'] += trans.amount
            
            # Store component details
            comp_name = trans.component.name
            employee_data[emp_id]['components'][comp_name] = trans.amount
        
        # Create CSV
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Write header
        header = [
            'Employee ID', 'Employee Name', 'Department',
            'Gross Pay', 'Total Deductions', 'Net Pay'
        ]
        
        # Add component columns (unique across all employees)
        all_components = set()
        for data in employee_data.values():
            all_components.update(data['components'].keys())
        
        header.extend(sorted(all_components))
        writer.writerow(header)
        
        # Write data
        for emp_id, data in employee_data.items():
            emp = data['employee']
            net_pay = data['earnings'] - data['deductions']
            
            row = [
                emp.emp_code,
                emp.full_name,
                emp.department.name if emp.department else '',
                data['earnings'],
                data['deductions'],
                net_pay
            ]
            
            # Add component amounts
            for comp in sorted(all_components):
                row.append(data['components'].get(comp, 0))
            
            writer.writerow(row)
        
        output.seek(0)
        return output
    
    @staticmethod
    def export_payroll_to_excel(period_id):
        """
        Export payroll data to Excel with multiple sheets
        """
        period = PayrollPeriod.query.get_or_404(period_id)
        
        # Create Excel writer
        output = io.BytesIO()
        
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            # Sheet 1: Summary
            summary_data = DataExporter._get_payroll_summary(period_id)
            summary_df = pd.DataFrame([summary_data])
            summary_df.to_excel(writer, sheet_name='Summary', index=False)
            
            # Sheet 2: Employee Details
            employee_df = DataExporter._get_employee_details(period_id)
            employee_df.to_excel(writer, sheet_name='Employee Details', index=False)
            
            # Sheet 3: Component Breakdown
            component_df = DataExporter._get_component_breakdown(period_id)
            component_df.to_excel(writer, sheet_name='Component Breakdown', index=False)
            
            # Sheet 4: Department Summary
            dept_df = DataExporter._get_department_summary(period_id)
            dept_df.to_excel(writer, sheet_name='Department Summary', index=False)
        
        output.seek(0)
        return output
    
    @staticmethod
    def _get_payroll_summary(period_id):
        """Get payroll summary for Excel export"""
        period = PayrollPeriod.query.get(period_id)
        
        # Calculate statistics
        transactions = PayrollTransaction.query.filter_by(period_id=period_id).all()
        
        employee_ids = set([t.employee_id for t in transactions])
        earnings = sum(t.amount for t in transactions if t.component.component_type == 'earning')
        deductions = sum(t.amount for t in transactions if t.component.component_type == 'deduction')
        net_pay = earnings - deductions
        
        return {
            'Period Name': period.period_name,
            'Start Date': period.start_date.strftime('%Y-%m-%d'),
            'End Date': period.end_date.strftime('%Y-%m-%d'),
            'Total Employees': len(employee_ids),
            'Total Gross Pay': earnings,
            'Total Deductions': deductions,
            'Total Net Pay': net_pay,
            'Average Net Pay': net_pay / len(employee_ids) if employee_ids else 0,
            'Status': period.status,
            'Processed Date': period.processed_at.strftime('%Y-%m-%d %H:%M') if period.processed_at else ''
        }
    
    @staticmethod
    def _get_employee_details(period_id):
        """Get employee details for Excel export"""
        transactions = PayrollTransaction.query.filter_by(period_id=period_id).all()
        
        # Group by employee
        employee_totals = {}
        for trans in transactions:
            emp_id = trans.employee_id
            if emp_id not in employee_totals:
                employee_totals[emp_id] = {
                    'employee': trans.employee,
                    'earnings': 0,
                    'deductions': 0
                }
            
            if trans.component.component_type == 'earning':
                employee_totals[emp_id]['earnings'] += trans.amount
            else:
                employee_totals[emp_id]['deductions'] += trans.amount
        
        # Prepare DataFrame
        data = []
        for emp_id, totals in employee_totals.items():
            emp = totals['employee']
            net_pay = totals['earnings'] - totals['deductions']
            
            data.append({
                'Employee ID': emp.emp_code,
                'First Name': emp.first_name,
                'Last Name': emp.last_name,
                'Email': emp.email,
                'Department': emp.department.name if emp.department else '',
                'Gross Pay': totals['earnings'],
                'Deductions': totals['deductions'],
                'Net Pay': net_pay,
                'Bank Account': emp.bank_account or '',
                'Tax ID': emp.tax_id or ''
            })
        
        return pd.DataFrame(data)
    
    @staticmethod
    def _get_component_breakdown(period_id):
        """Get component breakdown for Excel export"""
        from app.models import SalaryComponent
        
        components = SalaryComponent.query.filter_by(is_active=True).all()
        
        data = []
        for component in components:
            # Get total for this component in the period
            total = db.session.query(db.func.sum(PayrollTransaction.amount))\
                .filter_by(period_id=period_id, component_id=component.id)\
                .scalar() or 0
            
            if total > 0:  # Only include components with actual amounts
                data.append({
                    'Component Code': component.code,
                    'Component Name': component.name,
                    'Type': component.component_type.title(),
                    'Calculation Type': component.calculation_type or 'N/A',
                    'Taxable': 'Yes' if component.is_taxable else 'No',
                    'Statutory': 'Yes' if component.is_statutory else 'No',
                    'Total Amount': total
                })
        
        return pd.DataFrame(data)
    
    @staticmethod
    def _get_department_summary(period_id):
        """Get department summary for Excel export"""
        from sqlalchemy import func
        
        # Query department totals
        result = db.session.query(
            Department.name,
            func.count(func.distinct(Employee.id)).label('employee_count'),
            func.sum(
                db.case(
                    [(SalaryComponent.component_type == 'earning', PayrollTransaction.amount)],
                    else_=0
                )
            ).label('total_earnings'),
            func.sum(
                db.case(
                    [(SalaryComponent.component_type == 'deduction', PayrollTransaction.amount)],
                    else_=0
                )
            ).label('total_deductions')
        )\
        .join(Employee, Employee.department_id == Department.id)\
        .join(PayrollTransaction, PayrollTransaction.employee_id == Employee.id)\
        .join(SalaryComponent, SalaryComponent.id == PayrollTransaction.component_id)\
        .filter(PayrollTransaction.period_id == period_id)\
        .group_by(Department.id, Department.name)\
        .all()
        
        data = []
        for dept_name, emp_count, earnings, deductions in result:
            net_pay = (earnings or 0) - (deductions or 0)
            avg_pay = net_pay / emp_count if emp_count > 0 else 0
            
            data.append({
                'Department': dept_name,
                'Employee Count': emp_count,
                'Total Gross Pay': earnings or 0,
                'Total Deductions': deductions or 0,
                'Total Net Pay': net_pay,
                'Average Net Pay': avg_pay
            })
        
        return pd.DataFrame(data)
    
    @staticmethod
    def export_attendance_data(start_date, end_date, department_id=None):
        """
        Export attendance data for a date range
        """
        from app.models import AttendanceRecord
        
        query = AttendanceRecord.query\
            .join(Employee)\
            .filter(AttendanceRecord.date >= start_date)\
            .filter(AttendanceRecord.date <= end_date)
        
        if department_id:
            query = query.filter(Employee.department_id == department_id)
        
        attendance_records = query.all()
        
        # Create CSV
        output = io.StringIO()
        writer = csv.writer(output)
        
        writer.writerow([
            'Date', 'Employee ID', 'Employee Name', 'Department',
            'Hours Worked', 'Overtime Hours', 'Leave Type', 'Leave Hours',
            'Effective Hours', 'Remarks'
        ])
        
        for record in attendance_records:
            emp = record.employee
            effective_hours = record.get_effective_hours()
            
            writer.writerow([
                record.date.strftime('%Y-%m-%d'),
                emp.emp_code,
                emp.full_name,
                emp.department.name if emp.department else '',
                record.hours_worked,
                record.overtime_hours,
                record.leave_type or '',
                record.leave_hours,
                effective_hours,
                record.remarks or ''
            ])
        
        output.seek(0)
        return output