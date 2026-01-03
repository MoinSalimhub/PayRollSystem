import os
from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.pdfgen import canvas
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from datetime import datetime
import qrcode
from app import app

class PDFGenerator:
    def __init__(self):
        self.styles = getSampleStyleSheet()
        self._setup_custom_styles()
    
    def _setup_custom_styles(self):
        # Custom styles
        self.styles.add(ParagraphStyle(
            name='Title',
            parent=self.styles['Heading1'],
            fontSize=18,
            alignment=TA_CENTER,
            spaceAfter=20,
            textColor=colors.HexColor('#2c3e50')
        ))
        
        self.styles.add(ParagraphStyle(
            name='Subtitle',
            parent=self.styles['Heading2'],
            fontSize=12,
            alignment=TA_CENTER,
            spaceAfter=15,
            textColor=colors.HexColor('#7f8c8d')
        ))
        
        self.styles.add(ParagraphStyle(
            name='BodyText',
            parent=self.styles['Normal'],
            fontSize=10,
            spaceAfter=6
        ))
        
        self.styles.add(ParagraphStyle(
            name='BoldText',
            parent=self.styles['Normal'],
            fontSize=10,
            spaceAfter=6,
            fontName='Helvetica-Bold'
        ))
    
    def generate_payslip(self, payslip_data, company_info):
        """
        Generate payslip PDF
        
        Args:
            payslip_data (dict): Payslip data including employee info, earnings, deductions
            company_info (dict): Company information
        
        Returns:
            BytesIO: PDF file as bytes
        """
        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=72,
            leftMargin=72,
            topMargin=72,
            bottomMargin=72,
            title=f"Payslip - {payslip_data['employee']['full_name']}"
        )
        
        story = []
        
        # Add company header
        story.extend(self._create_header(company_info))
        
        # Add employee information
        story.extend(self._create_employee_section(payslip_data['employee'], payslip_data['period']))
        
        # Add QR code for verification
        story.extend(self._create_qr_code_section(payslip_data))
        
        # Add earnings section
        story.extend(self._create_earnings_section(payslip_data['earnings']))
        
        # Add deductions section
        story.extend(self._create_deductions_section(payslip_data['deductions']))
        
        # Add totals
        story.extend(self._create_totals_section(payslip_data))
        
        # Add footer
        story.extend(self._create_footer(company_info))
        
        # Build PDF
        doc.build(story)
        buffer.seek(0)
        return buffer
    
    def _create_header(self, company_info):
        """Create company header section"""
        elements = []
        
        # Company name
        elements.append(Paragraph(
            company_info.get('name', 'COMPANY NAME'),
            self.styles['Title']
        ))
        
        # Company address
        address_lines = [
            company_info.get('address', ''),
            f"Phone: {company_info.get('phone', '')} | Email: {company_info.get('email', '')}",
            f"Tax ID: {company_info.get('tax_id', '')}"
        ]
        
        for line in address_lines:
            if line.strip():
                elements.append(Paragraph(line, self.styles['Subtitle']))
        
        elements.append(Spacer(1, 20))
        
        # Payslip title
        elements.append(Paragraph(
            "EMPLOYEE PAYSLIP",
            ParagraphStyle(
                name='PayslipTitle',
                parent=self.styles['Heading2'],
                fontSize=14,
                alignment=TA_CENTER,
                spaceAfter=20,
                textColor=colors.HexColor('#2980b9')
            )
        ))
        
        return elements
    
    def _create_employee_section(self, employee_info, period_info):
        """Create employee information section"""
        elements = []
        
        # Create table data
        data = [
            ['Employee Information', 'Pay Period Information'],
            [
                f"Name: {employee_info['full_name']}<br/>"
                f"Employee ID: {employee_info['emp_code']}<br/>"
                f"Department: {employee_info.get('department', 'N/A')}<br/>"
                f"Bank Account: {employee_info.get('bank_account', 'N/A')}",
                
                f"Period: {period_info['name']}<br/>"
                f"From: {period_info['start_date']}<br/>"
                f"To: {period_info['end_date']}<br/>"
                f"Payment Date: {period_info.get('payment_date', datetime.now().strftime('%Y-%m-%d'))}"
            ]
        ]
        
        # Create table
        table = Table(data, colWidths=[3.5*inch, 3.5*inch])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#ecf0f1')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#bdc3c7')),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#7f8c8d')),
        ]))
        
        elements.append(table)
        elements.append(Spacer(1, 20))
        
        return elements
    
    def _create_qr_code_section(self, payslip_data):
        """Create QR code for payslip verification"""
        elements = []
        
        # Generate verification data
        verification_data = {
            'employee_id': payslip_data['employee']['emp_code'],
            'period_id': payslip_data['period']['id'],
            'net_pay': payslip_data['net_pay'],
            'date': datetime.now().isoformat()
        }
        
        # Create QR code
        qr = qrcode.QRCode(version=1, box_size=4, border=2)
        qr.add_data(str(verification_data))
        qr.make(fit=True)
        
        # Save QR code to bytes
        qr_img = qr.make_image(fill_color="black", back_color="white")
        
        # Convert PIL Image to bytes
        img_bytes = BytesIO()
        qr_img.save(img_bytes, format='PNG')
        img_bytes.seek(0)
        
        # Create verification paragraph
        elements.append(Paragraph(
            f"Payslip ID: {payslip_data.get('payslip_id', 'N/A')}<br/>"
            f"Verification Code: {hash(str(verification_data)) % 1000000:06d}",
            ParagraphStyle(
                name='Verification',
                parent=self.styles['BodyText'],
                alignment=TA_CENTER,
                fontSize=9,
                textColor=colors.HexColor('#7f8c8d')
            )
        ))
        
        elements.append(Spacer(1, 10))
        
        return elements
    
    def _create_earnings_section(self, earnings):
        """Create earnings breakdown section"""
        elements = []
        
        elements.append(Paragraph("EARNINGS", self.styles['BoldText']))
        
        # Prepare table data
        data = [['Description', 'Rate', 'Hours/Days', 'Amount']]
        
        total_earnings = 0
        for earning in earnings:
            data.append([
                earning['name'],
                f"${earning.get('rate', 0):.2f}" if earning.get('rate') else '-',
                str(earning.get('quantity', 1)),
                f"${earning['amount']:.2f}"
            ])
            total_earnings += earning['amount']
        
        # Add total row
        data.append(['Total Earnings', '', '', f"${total_earnings:.2f}"])
        
        # Create table
        table = Table(data, colWidths=[2.5*inch, 1.5*inch, 1.5*inch, 1.5*inch])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#27ae60')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#2ecc71')),
            ('TEXTCOLOR', (0, -1), (-1, -1), colors.white),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('GRID', (0, 0), (-1, -2), 0.5, colors.HexColor('#bdc3c7')),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#27ae60')),
        ]))
        
        elements.append(table)
        elements.append(Spacer(1, 20))
        
        return elements
    
    def _create_deductions_section(self, deductions):
        """Create deductions breakdown section"""
        elements = []
        
        if not deductions:
            return elements
        
        elements.append(Paragraph("DEDUCTIONS", self.styles['BoldText']))
        
        # Prepare table data
        data = [['Description', 'Type', 'Amount']]
        
        total_deductions = 0
        for deduction in deductions:
            data.append([
                deduction['name'],
                deduction.get('type', 'Standard'),
                f"${deduction['amount']:.2f}"
            ])
            total_deductions += deduction['amount']
        
        # Add total row
        data.append(['Total Deductions', '', f"${total_deductions:.2f}"])
        
        # Create table
        table = Table(data, colWidths=[3.5*inch, 2*inch, 1.5*inch])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e74c3c')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (2, 0), (-1, -1), 'RIGHT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#c0392b')),
            ('TEXTCOLOR', (0, -1), (-1, -1), colors.white),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('GRID', (0, 0), (-1, -2), 0.5, colors.HexColor('#bdc3c7')),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#e74c3c')),
        ]))
        
        elements.append(table)
        elements.append(Spacer(1, 20))
        
        return elements
    
    def _create_totals_section(self, payslip_data):
        """Create totals summary section"""
        elements = []
        
        # Prepare summary data
        summary_data = [
            ['GROSS PAY', f"${payslip_data['gross_pay']:.2f}"],
            ['TOTAL DEDUCTIONS', f"${payslip_data['total_deductions']:.2f}"],
            ['NET PAY', f"${payslip_data['net_pay']:.2f}"]
        ]
        
        # Create summary table
        table = Table(summary_data, colWidths=[4*inch, 2.5*inch])
        table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
            ('FONTNAME', (0, 0), (-1, -2), 'Helvetica-Bold'),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, -1), (-1, -1), 12),
            ('TEXTCOLOR', (0, -1), (-1, -1), colors.HexColor('#2980b9')),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#3498db')),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#2980b9')),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecf0f1')),
        ]))
        
        elements.append(table)
        elements.append(Spacer(1, 25))
        
        # Add net pay in words
        net_in_words = self._number_to_words(payslip_data['net_pay'])
        elements.append(Paragraph(
            f"Net Pay (in words): {net_in_words}",
            ParagraphStyle(
                name='NetInWords',
                parent=self.styles['BodyText'],
                fontName='Helvetica-Oblique',
                textColor=colors.HexColor('#7f8c8d')
            )
        ))
        
        return elements
    
    def _create_footer(self, company_info):
        """Create footer section"""
        elements = []
        
        elements.append(Spacer(1, 30))
        
        # Signature lines
        signature_data = [
            ['', '', ''],
            ['________________________', '________________________', '________________________'],
            ['Prepared By', 'Approved By', 'Received By'],
            ['Finance Department', 'HR Manager', 'Employee Signature']
        ]
        
        table = Table(signature_data, colWidths=[2.5*inch, 2.5*inch, 2.5*inch])
        table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#7f8c8d')),
        ]))
        
        elements.append(table)
        elements.append(Spacer(1, 20))
        
        # Footer note
        elements.append(Paragraph(
            "This is a computer-generated document and does not require a physical signature.",
            ParagraphStyle(
                name='FooterNote',
                parent=self.styles['BodyText'],
                alignment=TA_CENTER,
                fontSize=8,
                textColor=colors.HexColor('#95a5a6')
            )
        ))
        
        elements.append(Paragraph(
            f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            ParagraphStyle(
                name='Timestamp',
                parent=self.styles['BodyText'],
                alignment=TA_CENTER,
                fontSize=8,
                textColor=colors.HexColor('#95a5a6')
            )
        ))
        
        return elements
    
    def _number_to_words(self, num):
        """Convert number to words (simplified version)"""
        if num < 0:
            return "Negative " + self._number_to_words(-num)
        
        if num == 0:
            return "Zero"
        
        # Simple conversion for demonstration
        # In production, you might want to use a more complete implementation
        units = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"]
        teens = ["Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", 
                "Seventeen", "Eighteen", "Nineteen"]
        tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]
        
        def convert_hundreds(n):
            if n == 0:
                return ""
            elif n < 10:
                return units[n]
            elif n < 20:
                return teens[n - 10]
            elif n < 100:
                return tens[n // 10] + (" " + units[n % 10] if n % 10 != 0 else "")
            else:
                return units[n // 100] + " Hundred" + (" " + convert_hundreds(n % 100) if n % 100 != 0 else "")
        
        # For simplicity, only handling up to thousands
        dollars = int(num)
        cents = int(round((num - dollars) * 100))
        
        result = ""
        if dollars >= 1000:
            thousands = dollars // 1000
            result += convert_hundreds(thousands) + " Thousand "
            dollars %= 1000
        
        if dollars > 0:
            result += convert_hundreds(dollars) + " "
        
        result += "Dollars"
        
        if cents > 0:
            result += f" and {cents:02d}/100 Cents"
        
        return result
    
    def generate_payroll_report(self, payroll_data, company_info):
        """Generate comprehensive payroll report PDF"""
        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            title=f"Payroll Report - {payroll_data['period']['name']}"
        )
        
        story = []
        
        # Header
        story.append(Paragraph("PAYROLL REGISTER", self.styles['Title']))
        story.append(Paragraph(
            f"Period: {payroll_data['period']['name']} | "
            f"Date: {datetime.now().strftime('%Y-%m-%d')}",
            self.styles['Subtitle']
        ))
        
        story.append(Spacer(1, 20))
        
        # Summary statistics
        summary_data = [
            ['Total Employees', str(payroll_data['summary']['employee_count'])],
            ['Total Gross Pay', f"${payroll_data['summary']['total_gross']:.2f}"],
            ['Total Deductions', f"${payroll_data['summary']['total_deductions']:.2f}"],
            ['Total Net Pay', f"${payroll_data['summary']['total_net']:.2f}"],
            ['Average Net Pay', f"${payroll_data['summary']['average_net']:.2f}"]
        ]
        
        summary_table = Table(summary_data, colWidths=[3*inch, 2*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#3498db')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#bdc3c7')),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#2980b9')),
        ]))
        
        story.append(summary_table)
        story.append(Spacer(1, 20))
        
        # Detailed payroll data
        detailed_data = [['Emp ID', 'Name', 'Gross', 'Deductions', 'Net Pay', 'Department']]
        
        for employee in payroll_data['employees']:
            detailed_data.append([
                employee['emp_code'],
                employee['full_name'],
                f"${employee['gross_pay']:.2f}",
                f"${employee['deductions']:.2f}",
                f"${employee['net_pay']:.2f}",
                employee.get('department', 'N/A')
            ])
        
        # Add totals row
        detailed_data.append([
            '', 'TOTALS',
            f"${payroll_data['summary']['total_gross']:.2f}",
            f"${payroll_data['summary']['total_deductions']:.2f}",
            f"${payroll_data['summary']['total_net']:.2f}",
            ''
        ])
        
        detailed_table = Table(detailed_data, colWidths=[1*inch, 2*inch, 1*inch, 1*inch, 1*inch, 1.5*inch])
        detailed_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (2, 0), (4, -1), 'RIGHT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecf0f1')),
            ('GRID', (0, 0), (-1, -2), 0.5, colors.HexColor('#bdc3c7')),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#2c3e50')),
        ]))
        
        story.append(detailed_table)
        
        # Department breakdown
        story.append(Spacer(1, 30))
        story.append(Paragraph("Department Breakdown", self.styles['Heading2']))
        
        dept_data = [['Department', 'Employees', 'Total Gross', 'Total Net']]
        for dept in payroll_data.get('department_breakdown', []):
            dept_data.append([
                dept['name'],
                str(dept['employee_count']),
                f"${dept['total_gross']:.2f}",
                f"${dept['total_net']:.2f}"
            ])
        
        dept_table = Table(dept_data, colWidths=[2.5*inch, 1.5*inch, 1.5*inch, 1.5*inch])
        dept_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#9b59b6')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#bdc3c7')),
        ]))
        
        story.append(dept_table)
        
        # Footer
        story.append(Spacer(1, 30))
        story.append(Paragraph(
            "Confidential - For Internal Use Only",
            ParagraphStyle(
                name='Confidential',
                parent=self.styles['BodyText'],
                alignment=TA_CENTER,
                fontSize=9,
                textColor=colors.HexColor('#e74c3c'),
                fontName='Helvetica-Bold'
            )
        ))
        
        doc.build(story)
        buffer.seek(0)
        return buffer

# Singleton instance
pdf_generator = PDFGenerator()