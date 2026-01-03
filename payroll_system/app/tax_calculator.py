import json
from app.models import TaxConfig

class TaxCalculator:
    """
    Tax calculation engine supporting progressive tax brackets
    """
    
    def __init__(self, jurisdiction='US-Federal', year=2024, filing_status='single'):
        self.jurisdiction = jurisdiction
        self.year = year
        self.filing_status = filing_status
        self.tax_config = self._load_tax_config()
        self.calculation_details = {}
    
    def _load_tax_config(self):
        """Load tax configuration from database"""
        config = TaxConfig.query.filter_by(
            jurisdiction=self.jurisdiction,
            year=self.year,
            filing_status=self.filing_status
        ).first()
        
        if not config:
            # Fallback to default configuration
            config = self._get_default_config()
        
        return config
    
    def _get_default_config(self):
        """Get default tax configuration"""
        # US Federal Tax Brackets 2024 (Single)
        default_brackets = [
            {"min": 0, "max": 11600, "rate": 10},
            {"min": 11600, "max": 47150, "rate": 12},
            {"min": 47150, "max": 100525, "rate": 22},
            {"min": 100525, "max": 191950, "rate": 24},
            {"min": 191950, "max": 243725, "rate": 32},
            {"min": 243725, "max": 609350, "rate": 35},
            {"min": 609350, "max": None, "rate": 37}
        ]
        
        # Create a mock config object
        class DefaultConfig:
            def __init__(self):
                self.tax_brackets = json.dumps(default_brackets)
                self.standard_deduction = 14600
            
            def get_brackets(self):
                return json.loads(self.tax_brackets)
        
        return DefaultConfig()
    
    def calculate_tax(self, taxable_income):
        """
        Calculate tax using progressive tax brackets
        
        Args:
            taxable_income: Annual taxable income
            
        Returns:
            float: Calculated tax amount
        """
        # Apply standard deduction
        standard_deduction = self.tax_config.standard_deduction
        income_after_deduction = max(0, taxable_income - standard_deduction)
        
        # Get tax brackets
        brackets = self.tax_config.get_brackets()
        
        tax_amount = 0
        previous_max = 0
        
        self.calculation_details = {
            'taxable_income': taxable_income,
            'standard_deduction': standard_deduction,
            'income_after_deduction': income_after_deduction,
            'brackets_used': []
        }
        
        for bracket in brackets:
            bracket_min = bracket['min']
            bracket_max = bracket['max']
            tax_rate = bracket['rate'] / 100  # Convert percentage to decimal
            
            # If income is below bracket minimum, break
            if income_after_deduction <= bracket_min:
                break
            
            # Calculate taxable amount in this bracket
            if bracket_max is None:  # Last bracket (no upper limit)
                taxable_in_bracket = income_after_deduction - bracket_min
            else:
                taxable_in_bracket = min(bracket_max - bracket_min, 
                                        income_after_deduction - bracket_min)
            
            # Ensure taxable amount is not negative
            taxable_in_bracket = max(0, taxable_in_bracket)
            
            # Calculate tax for this bracket
            tax_in_bracket = taxable_in_bracket * tax_rate
            tax_amount += tax_in_bracket
            
            # Store calculation details
            self.calculation_details['brackets_used'].append({
                'bracket': f"${bracket_min:,.0f} - ${bracket_max or '∞':,}",
                'rate': f"{bracket['rate']}%",
                'taxable_amount': taxable_in_bracket,
                'tax_amount': tax_in_bracket
            })
            
            previous_max = bracket_max
        
        # Add to calculation details
        self.calculation_details['total_tax'] = tax_amount
        self.calculation_details['effective_tax_rate'] = (
            (tax_amount / taxable_income * 100) if taxable_income > 0 else 0
        )
        
        return tax_amount
    
    def calculate_social_security(self, gross_pay):
        """
        Calculate Social Security tax (OASDI)
        
        Args:
            gross_pay: Gross pay amount
            
        Returns:
            float: Social Security tax amount
        """
        # 2024 Social Security wage base limit
        wage_base_limit = 168600  # 2024 limit
        tax_rate = 0.062  # 6.2%
        
        # For simplicity, we'll assume this is monthly calculation
        # In production, you would track year-to-date earnings
        taxable_amount = min(gross_pay * 12, wage_base_limit) / 12
        
        return taxable_amount * tax_rate
    
    def calculate_medicare(self, gross_pay):
        """
        Calculate Medicare tax
        
        Args:
            gross_pay: Gross pay amount
            
        Returns:
            float: Medicare tax amount
        """
        tax_rate = 0.0145  # 1.45%
        
        # Additional Medicare tax for high earners (0.9% over $200,000)
        additional_threshold = 200000
        
        # For simplicity, assuming monthly calculation
        annual_gross = gross_pay * 12
        medicare_tax = gross_pay * tax_rate
        
        if annual_gross > additional_threshold:
            additional_tax = (annual_gross - additional_threshold) * 0.009 / 12
            medicare_tax += additional_tax
        
        return medicare_tax
    
    def calculate_state_tax(self, gross_pay, state_code):
        """
        Calculate state income tax
        
        Args:
            gross_pay: Gross pay amount
            state_code: State code (e.g., 'CA', 'NY')
            
        Returns:
            float: State tax amount
        """
        # Simplified state tax calculation
        # In production, you would have state-specific tax tables
        
        state_tax_rates = {
            'CA': 0.093,  # California (simplified)
            'NY': 0.109,  # New York (simplified)
            'TX': 0.000,  # Texas (no state income tax)
            'FL': 0.000,  # Florida (no state income tax)
            # Add more states as needed
        }
        
        rate = state_tax_rates.get(state_code.upper(), 0.05)  # Default 5%
        return gross_pay * rate
    
    def get_calculation_details(self):
        """Get detailed breakdown of tax calculation"""
        return self.calculation_details
    
    def validate_tax_config(self):
        """Validate tax configuration"""
        try:
            brackets = self.tax_config.get_brackets()
            
            if not brackets:
                return False, "No tax brackets configured"
            
            # Check bracket consistency
            prev_max = 0
            for bracket in brackets:
                if bracket['min'] < prev_max:
                    return False, f"Bracket overlap detected: {bracket}"
                prev_max = bracket.get('max', float('inf'))
            
            return True, "Tax configuration is valid"
            
        except Exception as e:
            return False, f"Error validating tax config: {str(e)}"