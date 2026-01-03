from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from datetime import datetime
import io

class PDFService:
    """Service for generating PDF documents"""
    
    def __init__(self):
        self.styles = getSampleStyleSheet()
        
        # Custom styles
        self.styles.add(ParagraphStyle(
            name='Title',
            parent=self.styles['Heading1'],
            fontSize=16,
            alignment=TA_CENTER,
            spaceAfter=12
        ))
        
        self.styles.add(ParagraphStyle(
            name='Subtitle',
            parent=self.styles['Heading2'],
            fontSize=12,
            alignment=TA_CENTER,
            spaceAfter=6
        ))
        
        self.styles.add(ParagraphStyle(
            name='NormalRight',
            parent=self.styles['Normal'],
            alignment=TA_RIGHT
        ))
        
        self.styles.add(ParagraphStyle(
            name='TableCell',
            parent=self.styles['Normal'],
            fontSize=8
        ))
    
    def generate_payslip(self, employee, period, transactions):
        """Generate PDF payslip for an employee"""
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        elements = []
        
        # Company Header
        elements.append(Paragraph("PAYROLL MANAGEMENT SYSTEM", self.styles['Title']))
        elements.append(Paragraph("Employee Payslip", self.styles['Subtitle']))
        elements.append(Spacer(1, 12))
        
        # Employee and Period Information
        employee_data = [
            ['Employee Information', 'Period Information'],
            [f"Name: {employee.full_name}", f"Period: {period.period_name}"],
            [f"Employee Code: {employee.emp_code}", f"Start Date: {period.start_date.strftime('%Y-%m-%d')}"],
            [f"Department: {employee.department.name if employee.department else 'N/A'}", f"End Date: {period.end_date.strftime('%Y-%m-%d')}"],
            [f"Bank Account: {employee.bank_account or 'N/A'}", f"Payment Date: {period.processed_at.strftime('%Y-%m-%d') if period.processed_at else 'N/A'}"]
        ]
        
        employee_table = Table(employee_data, colWidths=[3*inch, 3*inch])
        employee_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('ALIGN', (0, 1), (-1, -1), 'LEFT'),
        ]))
        elements.append(employee_table)
        elements.append(Spacer(1, 20))
        
        # Earnings
        earnings = [t for t in transactions if t.component.component_type == 'earning']
        if earnings:
            elements.append(Paragraph("Earnings", self.styles['Heading2']))
            
            earnings_data = [['Description', 'Amount']]
            total_earnings = 0
            
            for earning in earnings:
                earnings_data.append([
                    earning.component.name,
                    f"${earning.amount:,.2f}"
                ])
                total_earnings += earning.amount
            
            earnings_data.append(['Total Earnings', f"${total_earnings:,.2f}"])
            
            earnings_table = Table(earnings_data, colWidths=[4*inch, 2*inch])
            earnings_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.black),
                ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -2), colors.whitesmoke),
                ('BACKGROUND', (0, -1), (-1, -1), colors.lightgrey),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('ALIGN', (1, 1), (-1, -1), 'RIGHT'),
                ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ]))
            elements.append(earnings_table)
            elements.append(Spacer(1, 12))
        
        # Deductions
        deductions = [t for t in transactions if t.component.component_type == 'deduction']
        if deductions:
            elements.append(Paragraph("Deductions", self.styles['Heading2']))
            
            deductions_data = [['Description', 'Amount']]
            total_deductions = 0
            
            for deduction in deductions:
                deductions_data.append([
                    deduction.component.name,
                    f"${deduction.amount:,.2f}"
                ])
                total_deductions += deduction.amount
            
            deductions_data.append(['Total Deductions', f"${total_deductions:,.2f}"])
            
            deductions_table = Table(deductions_data, colWidths=[4*inch, 2*inch])
            deductions_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.lightcoral),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.black),
                ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -2), colors.whitesmoke),
                ('BACKGROUND', (0, -1), (-1, -1), colors.lightgrey),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('ALIGN', (1, 1), (-1, -1), 'RIGHT'),
                ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ]))
            elements.append(deductions_table)
            elements.append(Spacer(1, 12))
        
        # Summary
        net_pay = total_earnings - total_deductions
        
        summary_data = [
            ['Summary', 'Amount'],
            ['Total Earnings', f"${total_earnings:,.2f}"],
            ['Total Deductions', f"${total_deductions:,.2f}"],
            ['Net Pay', f"${net_pay:,.2f}"]
        ]
        
        summary_table = Table(summary_data, colWidths=[4*inch, 2*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.darkblue),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -2), colors.whitesmoke),
            ('BACKGROUND', (0, -1), (-1, -1), colors.lightgreen),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('ALIGN', (1, 1), (-1, -1), 'RIGHT'),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, -1), (-1, -1), 12),
        ]))
        elements.append(summary_table)
        
        # Footer
        elements.append(Spacer(1, 20))
        elements.append(Paragraph("This is a computer-generated document and does not require a signature.", 
                                 self.styles['Normal']))
        elements.append(Paragraph(f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", 
                                 self.styles['Normal']))
        
        # Build PDF
        doc.build(elements)
        buffer.seek(0)
        return buffer.getvalue()
    
    def generate_report(self, data, report_title, totals=None):
        """Generate a generic report PDF"""
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=landscape(letter))
        elements = []
        
        # Report Header
        elements.append(Paragraph("PAYROLL MANAGEMENT SYSTEM", self.styles['Title']))
        elements.append(Paragraph(report_title, self.styles['Subtitle']))
        elements.append(Paragraph(f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", 
                                 self.styles['Normal']))
        elements.append(Spacer(1, 12))
        
        # Convert data to table format
        if isinstance(data, dict):
            data = list(data.values())
        
        if not data:
            elements.append(Paragraph("No data available for this report.", self.styles['Normal']))
        else:
            # Get headers from first item
            first_item = data[0]
            if isinstance(first_item, dict):
                headers = list(first_item.keys())
                # Prepare table data
                table_data = [headers]
                
                for item in data:
                    row = []
                    for header in headers:
                        value = item.get(header, '')
                        # Format values
                        if isinstance(value, (int, float)):
                            if header.lower().find('amount') >= 0 or header.lower().find('cost') >= 0 or header.lower().find('total') >= 0:
                                value = f"${value:,.2f}"
                            elif header.lower().find('percentage') >= 0 or header.lower().find('rate') >= 0:
                                value = f"{value:.2f}%"
                            else:
                                value = f"{value:,.2f}"
                        row.append(str(value))
                    table_data.append(row)
                
                # Create table
                col_widths = [doc.width / len(headers)] * len(headers)
                table = Table(table_data, colWidths=col_widths, repeatRows=1)
                
                # Style table
                table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                    ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 10),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.whitesmoke),
                    ('GRID', (0, 0), (-1, -1), 1, colors.grey),
                    ('FONTSIZE', (0, 1), (-1, -1), 8),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ]))
                
                elements.append(table)
        
        # Add totals if provided
        if totals:
            elements.append(Spacer(1, 20))
            elements.append(Paragraph("Report Summary", self.styles['Heading2']))
            
            if isinstance(totals, dict):
                totals_data = [['Metric', 'Value']]
                for key, value in totals.items():
                    if isinstance(value, (int, float)):
                        if key.lower().find('amount') >= 0 or key.lower().find('cost') >= 0 or key.lower().find('total') >= 0:
                            display_value = f"${value:,.2f}"
                        else:
                            display_value = f"{value:,.2f}"
                    else:
                        display_value = str(value)
                    totals_data.append([key.replace('_', ' ').title(), display_value])
                
                totals_table = Table(totals_data, colWidths=[3*inch, 3*inch])
                totals_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#3498db')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                    ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 10),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.lightblue),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ]))
                elements.append(totals_table)
        
        # Build PDF
        doc.build(elements)
        buffer.seek(0)
        return buffer.getvalue()