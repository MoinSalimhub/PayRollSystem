import csv
import json
import io
from datetime import datetime
from flask import send_file

class ExportService:
    """Service for exporting data in various formats"""
    
    @staticmethod
    def export_to_csv(data, filename_prefix, headers=None):
        """
        Export data to CSV format
        
        Args:
            data: List of dictionaries or list of lists
            filename_prefix: Prefix for the filename
            headers: List of header names (optional)
        
        Returns:
            Flask response with CSV file
        """
        output = io.StringIO()
        writer = csv.writer(output)
        
        if isinstance(data, list) and len(data) > 0:
            # If data is list of dictionaries
            if isinstance(data[0], dict):
                if not headers:
                    headers = list(data[0].keys())
                
                writer.writerow(headers)
                
                for item in data:
                    row = []
                    for header in headers:
                        value = item.get(header, '')
                        # Format dates
                        if isinstance(value, datetime):
                            value = value.strftime('%Y-%m-%d %H:%M:%S')
                        row.append(str(value))
                    writer.writerow(row)
            
            # If data is list of lists
            elif isinstance(data[0], list):
                if headers:
                    writer.writerow(headers)
                writer.writerows(data)
        
        output.seek(0)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"{filename_prefix}_{timestamp}.csv"
        
        return send_file(
            io.BytesIO(output.getvalue().encode('utf-8')),
            mimetype='text/csv',
            as_attachment=True,
            download_name=filename
        )
    
    @staticmethod
    def export_to_json(data, filename_prefix):
        """
        Export data to JSON format
        
        Args:
            data: Data to export (must be JSON serializable)
            filename_prefix: Prefix for the filename
        
        Returns:
            Flask response with JSON file
        """
        json_data = json.dumps(data, indent=2, default=str)
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"{filename_prefix}_{timestamp}.json"
        
        return send_file(
            io.BytesIO(json_data.encode('utf-8')),
            mimetype='application/json',
            as_attachment=True,
            download_name=filename
        )
    
    @staticmethod
    def export_employees(employees, format='csv'):
        """
        Export employee data
        
        Args:
            employees: List of Employee objects
            format: Export format ('csv' or 'json')
        """
        data = []
        for emp in employees:
            data.append({
                'employee_code': emp.emp_code,
                'first_name': emp.first_name,
                'last_name': emp.last_name,
                'email': emp.email,
                'phone': emp.phone or '',
                'department': emp.department.name if emp.department else '',
                'hire_date': emp.hire_date.strftime('%Y-%m-%d') if emp.hire_date else '',
                'salary_structure': emp.salary_structure,
                'base_salary': emp.base_salary,
                'bank_account': emp.bank_account or '',
                'tax_id': emp.tax_id or '',
                'status': 'Active' if emp.is_active else 'Inactive'
            })
        
        if format == 'json':
            return ExportService.export_to_json(data, 'employees')
        else:
            headers = [
                'Employee Code', 'First Name', 'Last Name', 'Email',
                'Phone', 'Department', 'Hire Date', 'Salary Structure',
                'Base Salary', 'Bank Account', 'Tax ID', 'Status'
            ]
            return ExportService.export_to_csv(data, 'employees', headers)
    
    @staticmethod
    def export_payroll_data(transactions, format='csv'):
        """
        Export payroll transaction data
        
        Args:
            transactions: List of PayrollTransaction objects
            format: Export format ('csv' or 'json')
        """
        data = []
        for trans in transactions:
            data.append({
                'period': trans.payroll_period.period_name,
                'employee_code': trans.employee.emp_code,
                'employee_name': trans.employee.full_name,
                'department': trans.employee.department.name if trans.employee.department else '',
                'component': trans.component.name,
                'component_type': trans.component.component_type,
                'amount': trans.amount,
                'date': trans.payroll_period.end_date.strftime('%Y-%m-%d') if trans.payroll_period.end_date else ''
            })
        
        if format == 'json':
            return ExportService.export_to_json(data, 'payroll_transactions')
        else:
            headers = [
                'Period', 'Employee Code', 'Employee Name', 'Department',
                'Component', 'Component Type', 'Amount', 'Date'
            ]
            return ExportService.export_to_csv(data, 'payroll_transactions', headers)
    
    @staticmethod
    def export_attendance(records, format='csv'):
        """
        Export attendance records
        
        Args:
            records: List of AttendanceRecord objects
            format: Export format ('csv' or 'json')
        """
        data = []
        for record in records:
            data.append({
                'employee_code': record.employee.emp_code,
                'employee_name': record.employee.full_name,
                'date': record.date.strftime('%Y-%m-%d'),
                'day_of_week': record.date.strftime('%A'),
                'hours_worked': record.hours_worked,
                'overtime_hours': record.overtime_hours,
                'leave_type': record.leave_type or '',
                'leave_hours': record.leave_hours,
                'remarks': record.remarks or '',
                'effective_hours': record.get_effective_hours()
            })
        
        if format == 'json':
            return ExportService.export_to_json(data, 'attendance')
        else:
            headers = [
                'Employee Code', 'Employee Name', 'Date', 'Day',
                'Hours Worked', 'Overtime Hours', 'Leave Type',
                'Leave Hours', 'Remarks', 'Effective Hours'
            ]
            return ExportService.export_to_csv(data, 'attendance', headers)