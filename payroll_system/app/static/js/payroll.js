// Payroll Processing JavaScript

class PayrollManager {
    constructor() {
        this.selectedPeriod = null;
        this.selectedEmployees = [];
        this.payrollPreview = null;
        this.currentStep = 1;
        this.init();
    }
    
    init() {
        this.setupWizardNavigation();
        this.setupEventListeners();
        this.loadPayrollPeriods();
    }
    
    setupWizardNavigation() {
        // Step navigation
        document.querySelectorAll('.wizard-step').forEach((step, index) => {
            step.addEventListener('click', () => {
                if (index + 1 < this.currentStep) {
                    this.goToStep(index + 1);
                }
            });
        });
        
        // Next/Previous buttons
        document.querySelectorAll('.next-step').forEach(button => {
            button.addEventListener('click', () => {
                this.goToStep(this.currentStep + 1);
            });
        });
        
        document.querySelectorAll('.prev-step').forEach(button => {
            button.addEventListener('click', () => {
                this.goToStep(this.currentStep - 1);
            });
        });
    }
    
    setupEventListeners() {
        // Period selection
        document.addEventListener('click', (e) => {
            if (e.target.closest('.period-card')) {
                const card = e.target.closest('.period-card');
                this.selectPeriod(card.dataset.periodId);
            }
        });
        
        // Employee selection
        document.addEventListener('change', (e) => {
            if (e.target.matches('.employee-checkbox')) {
                this.updateSelectedEmployees();
            }
            
            if (e.target.matches('#select-all-employees')) {
                this.toggleAllEmployees(e.target.checked);
            }
        });
        
        // Bulk actions
        document.getElementById('validate-attendance')?.addEventListener('click', () => {
            this.validateAttendance();
        });
        
        document.getElementById('calculate-preview')?.addEventListener('click', () => {
            this.calculatePreview();
        });
        
        document.getElementById('process-payroll')?.addEventListener('click', () => {
            this.processPayroll();
        });
    }
    
    loadPayrollPeriods() {
        fetch('/api/payroll/periods?status=draft')
            .then(response => response.json())
            .then(data => {
                if (data.periods) {
                    this.renderPeriods(data.periods);
                } else {
                    this.showNoPeriodsMessage();
                }
            })
            .catch(error => {
                console.error('Error loading payroll periods:', error);
                this.showError('Failed to load payroll periods');
            });
    }
    
    renderPeriods(periods) {
        const container = document.getElementById('periods-container');
        if (!container) return;
        
        if (periods.length === 0) {
            this.showNoPeriodsMessage();
            return;
        }
        
        container.innerHTML = '';
        periods.forEach(period => {
            const card = this.createPeriodCard(period);
            container.appendChild(card);
        });
    }
    
    createPeriodCard(period) {
        const card = document.createElement('div');
        card.className = 'col-md-6';
        card.innerHTML = `
            <div class="period-card" data-period-id="${period.id}">
                <div class="d-flex justify-content-between align-items-start mb-2">
                    <h5 class="mb-0">${period.period_name}</h5>
                    <span class="badge badge-${period.status === 'draft' ? 'warning' : 'info'}">
                        ${period.status}
                    </span>
                </div>
                
                <div class="row mb-3">
                    <div class="col-6">
                        <small class="text-muted d-block">Start Date</small>
                        <strong>${period.start_date}</strong>
                    </div>
                    <div class="col-6">
                        <small class="text-muted d-block">End Date</small>
                        <strong>${period.end_date}</strong>
                    </div>
                </div>
                
                <div class="text-muted small">
                    <i class="fas fa-calendar-alt"></i>
                    ${period.duration_days || 0} days
                    <span class="mx-2">•</span>
                    <i class="fas fa-users"></i>
                    ${period.employee_count || 0} employees
                </div>
                
                <button class="btn btn-primary btn-sm mt-3 w-100 select-period-btn">
                    Select This Period
                </button>
            </div>
        `;
        return card;
    }
    
    showNoPeriodsMessage() {
        const container = document.getElementById('periods-container');
        if (container) {
            container.innerHTML = `
                <div class="col-12 text-center py-5">
                    <i class="fas fa-calendar-times fa-3x text-muted mb-3"></i>
                    <h4>No draft payroll periods available</h4>
                    <p class="text-muted">Create a new payroll period to get started</p>
                    <a href="/payroll/periods/add" class="btn btn-primary">
                        <i class="fas fa-plus"></i> Create Payroll Period
                    </a>
                </div>
            `;
        }
    }
    
    selectPeriod(periodId) {
        // Deselect all periods
        document.querySelectorAll('.period-card').forEach(card => {
            card.classList.remove('selected');
        });
        
        // Select this period
        const selectedCard = document.querySelector(`.period-card[data-period-id="${periodId}"]`);
        if (selectedCard) {
            selectedCard.classList.add('selected');
            this.selectedPeriod = periodId;
            
            // Update step 2 title
            const periodName = selectedCard.querySelector('h5').textContent;
            document.getElementById('selected-period-name').textContent = periodName;
            document.getElementById('preview-period-name').textContent = periodName;
            
            // Enable next button
            this.enableNextButton();
        }
    }
    
    enableNextButton() {
        const nextButton = document.querySelector('.next-step');
        if (nextButton) {
            nextButton.disabled = false;
        }
    }
    
    goToStep(step) {
        if (step < 1 || step > 4) return;
        
        // Validate current step before proceeding
        if (!this.validateCurrentStep()) {
            return;
        }
        
        // Hide all steps
        document.querySelectorAll('.wizard-step-content').forEach(el => {
            el.classList.add('d-none');
        });
        
        // Update step indicators
        document.querySelectorAll('.wizard-step').forEach((el, index) => {
            el.classList.remove('active');
            if (index + 1 < step) {
                el.classList.add('completed');
            } else if (index + 1 === step) {
                el.classList.add('active');
            } else {
                el.classList.remove('completed');
            }
        });
        
        // Show selected step
        document.getElementById(`step${step}-content`).classList.remove('d-none');
        
        // Load data for the step
        switch(step) {
            case 2:
                this.loadEmployeesForPeriod();
                break;
            case 3:
                this.calculatePreview();
                break;
            case 4:
                this.processPayroll();
                break;
        }
        
        this.currentStep = step;
    }
    
    validateCurrentStep() {
        switch(this.currentStep) {
            case 1:
                if (!this.selectedPeriod) {
                    this.showError('Please select a payroll period');
                    return false;
                }
                break;
            case 2:
                if (this.selectedEmployees.length === 0) {
                    this.showError('Please select at least one employee');
                    return false;
                }
                break;
            case 3:
                if (!this.payrollPreview) {
                    this.showError('Please calculate preview first');
                    return false;
                }
                break;
        }
        return true;
    }
    
    loadEmployeesForPeriod() {
        if (!this.selectedPeriod) return;
        
        const employeeList = document.getElementById('employee-list');
        employeeList.innerHTML = `
            <tr>
                <td colspan="7" class="text-center py-4">
                    <div class="spinner-border text-primary" role="status">
                        <span class="visually-hidden">Loading...</span>
                    </div>
                    <p class="mt-2">Loading employees...</p>
                </td>
            </tr>
        `;
        
        fetch(`/api/payroll/validate-attendance/${this.selectedPeriod}`)
            .then(response => response.json())
            .then(data => {
                if (data.error) {
                    throw new Error(data.error);
                }
                
                this.renderEmployeeList(data.validation_results);
            })
            .catch(error => {
                console.error('Error loading employees:', error);
                this.showError(`Failed to load employees: ${error.message}`);
            });
    }
    
    renderEmployeeList(employees) {
        const employeeList = document.getElementById('employee-list');
        employeeList.innerHTML = '';
        
        if (employees.length === 0) {
            employeeList.innerHTML = `
                <tr>
                    <td colspan="7" class="text-center py-4 text-muted">
                        <i class="fas fa-users fa-2x mb-2"></i>
                        <p>No employees found for this period</p>
                    </td>
                </tr>
            `;
            return;
        }
        
        employees.forEach(employee => {
            const row = document.createElement('tr');
            row.innerHTML = `
                <td>
                    <input type="checkbox" class="employee-checkbox form-check-input" 
                           value="${employee.employee_id}"
                           ${employee.has_errors ? 'disabled' : 'checked'}>
                </td>
                <td>
                    <strong>${employee.name}</strong><br>
                    <small class="text-muted">${employee.emp_code}</small>
                </td>
                <td>${employee.department || 'N/A'}</td>
                <td>
                    ${employee.recorded_days}/${employee.total_days} days
                    ${employee.missing_days > 0 ? 
                      `<br><small class="text-warning"><i class="fas fa-exclamation-triangle"></i> Missing ${employee.missing_days} days</small>` : ''}
                </td>
                <td>${employee.total_hours.toFixed(2)}</td>
                <td>${employee.overtime_hours.toFixed(2)}</td>
                <td>
                    ${employee.has_errors ? 
                      '<span class="badge badge-danger"><i class="fas fa-times-circle"></i> Errors</span>' :
                      '<span class="badge badge-success"><i class="fas fa-check-circle"></i> Ready</span>'}
                    ${employee.warnings > 0 ? 
                      `<br><small class="text-warning"><i class="fas fa-exclamation-triangle"></i> ${employee.warnings} warnings</small>` : ''}
                </td>
            `;
            employeeList.appendChild(row);
        });
        
        // Initialize checkbox functionality
        this.initializeEmployeeCheckboxes();
    }
    
    initializeEmployeeCheckboxes() {
        // Select all checkbox
        const selectAll = document.getElementById('select-all-employees');
        if (selectAll) {
            selectAll.addEventListener('change', (e) => {
                document.querySelectorAll('.employee-checkbox:not(:disabled)').forEach(checkbox => {
                    checkbox.checked = e.target.checked;
                });
                this.updateSelectedEmployees();
            });
        }
        
        // Individual checkboxes
        document.querySelectorAll('.employee-checkbox').forEach(checkbox => {
            checkbox.addEventListener('change', () => this.updateSelectedEmployees());
        });
        
        // Update selected employee IDs
        this.updateSelectedEmployees();
    }
    
    updateSelectedEmployees() {
        this.selectedEmployees = [];
        document.querySelectorAll('.employee-checkbox:checked:not(:disabled)').forEach(checkbox => {
            this.selectedEmployees.push(parseInt(checkbox.value));
        });
        
        // Update select all checkbox state
        const selectAll = document.getElementById('select-all-employees');
        if (selectAll) {
            const allCheckboxes = document.querySelectorAll('.employee-checkbox:not(:disabled)');
            const allChecked = allCheckboxes.length > 0 && 
                Array.from(allCheckboxes).every(cb => cb.checked);
            selectAll.checked = allChecked;
            selectAll.indeterminate = !allChecked && this.selectedEmployees.length > 0;
        }
    }
    
    toggleAllEmployees(checked) {
        document.querySelectorAll('.employee-checkbox:not(:disabled)').forEach(checkbox => {
            checkbox.checked = checked;
        });
        this.updateSelectedEmployees();
    }
    
    validateAttendance() {
        if (!this.selectedPeriod) return;
        
        fetch(`/api/payroll/validate-attendance/${this.selectedPeriod}`)
            .then(response => response.json())
            .then(data => {
                let message = 'Attendance validation ';
                
                if (data.errors && data.errors.length > 0) {
                    message += `found ${data.errors.length} error(s).\n\nErrors:\n`;
                    data.errors.forEach((error, index) => {
                        message += `${index + 1}. ${error.name}: ${error.message}\n`;
                    });
                    
                    if (data.warnings && data.warnings.length > 0) {
                        message += `\nWarnings:\n`;
                        data.warnings.forEach((warning, index) => {
                            message += `${index + 1}. ${warning.name}: ${warning.message}\n`;
                        });
                    }
                    
                    alert(message);
                } else {
                    message += 'passed successfully!';
                    if (data.warnings && data.warnings.length > 0) {
                        message += `\n\n${data.warnings.length} warning(s) found:\n`;
                        data.warnings.forEach((warning, index) => {
                            message += `${index + 1}. ${warning.name}: ${warning.message}\n`;
                        });
                    }
                    alert(message);
                }
            })
            .catch(error => {
                console.error('Error validating attendance:', error);
                this.showError('Failed to validate attendance');
            });
    }
    
    calculatePreview() {
        if (!this.selectedPeriod) return;
        
        const requestData = {
            period_id: this.selectedPeriod,
            employee_ids: this.selectedEmployees.length > 0 ? this.selectedEmployees : undefined
        };
        
        // Show loading state
        const previewBody = document.getElementById('preview-table-body');
        const previewContainer = document.getElementById('preview-container');
        
        if (previewBody) {
            previewBody.innerHTML = `
                <tr>
                    <td colspan="6" class="text-center py-4">
                        <div class="spinner-border text-primary" role="status">
                            <span class="visually-hidden">Calculating...</span>
                        </div>
                        <p class="mt-2">Calculating payroll preview...</p>
                    </td>
                </tr>
            `;
        }
        
        if (previewContainer) {
            previewContainer.classList.add('calculating');
        }
        
        fetch('/api/payroll/calculate', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(requestData)
        })
        .then(response => response.json())
        .then(data => {
            if (data.error) {
                throw new Error(data.error);
            }
            
            this.payrollPreview = data;
            this.renderPayrollPreview(data);
            
            // Enable process button
            const processBtn = document.getElementById('process-payroll');
            if (processBtn) {
                processBtn.disabled = false;
            }
        })
        .catch(error => {
            console.error('Error calculating payroll:', error);
            this.showError(`Failed to calculate payroll: ${error.message}`);
            
            if (previewBody) {
                previewBody.innerHTML = `
                    <tr>
                        <td colspan="6" class="text-center py-4 text-danger">
                            <i class="fas fa-exclamation-triangle fa-2x mb-2"></i>
                            <p>Error calculating payroll</p>
                            <p class="small">${error.message}</p>
                        </td>
                    </tr>
                `;
            }
        })
        .finally(() => {
            if (previewContainer) {
                previewContainer.classList.remove('calculating');
            }
        });
    }
    
    renderPayrollPreview(data) {
        // Update summary cards
        document.getElementById('preview-employee-count').textContent = data.totals.employee_count;
        document.getElementById('preview-total-gross').textContent = this.formatCurrency(data.totals.total_gross);
        document.getElementById('preview-total-deductions').textContent = this.formatCurrency(data.totals.total_deductions);
        document.getElementById('preview-net-pay').textContent = this.formatCurrency(data.totals.total_net);
        
        // Update preview table
        const previewBody = document.getElementById('preview-table-body');
        if (previewBody) {
            previewBody.innerHTML = '';
            
            data.preview.forEach(employee => {
                const row = document.createElement('tr');
                row.innerHTML = `
                    <td>
                        <strong>${employee.name}</strong><br>
                        <small class="text-muted">${employee.emp_code}</small>
                    </td>
                    <td>${this.formatCurrency(employee.gross_salary)}</td>
                    <td>${this.formatCurrency(employee.tax_amount)}</td>
                    <td>${this.formatCurrency(employee.deductions)}</td>
                    <td><strong>${this.formatCurrency(employee.net_pay)}</strong></td>
                    <td>
                        ${employee.error ? 
                          '<span class="badge badge-danger"><i class="fas fa-exclamation-triangle"></i> Error</span>' :
                          '<span class="badge badge-success"><i class="fas fa-check-circle"></i> Ready</span>'}
                    </td>
                `;
                previewBody.appendChild(row);
            });
        }
        
        // Show validation results
        const validationDiv = document.getElementById('validation-results');
        if (validationDiv) {
            if (data.errors && data.errors.length > 0) {
                validationDiv.innerHTML = `
                    <div class="alert alert-danger">
                        <h5><i class="fas fa-exclamation-triangle"></i> Validation Errors</h5>
                        <p>The following errors were found during calculation:</p>
                        <ul>
                            ${data.errors.map(error => `<li>${error.name}: ${error.error}</li>`).join('')}
                        </ul>
                    </div>
                `;
            } else {
                validationDiv.innerHTML = `
                    <div class="alert alert-success">
                        <i class="fas fa-check-circle"></i>
                        All calculations completed successfully!
                    </div>
                `;
            }
        }
    }
    
    processPayroll() {
        if (!this.selectedPeriod || !this.payrollPreview) {
            this.showError('Please calculate preview first');
            return;
        }
        
        if (!confirm('Are you sure you want to process this payroll? This action cannot be undone.')) {
            return;
        }
        
        const requestData = {
            period_id: this.selectedPeriod,
            employee_ids: this.selectedEmployees.length > 0 ? this.selectedEmployees : undefined
        };
        
        // Show processing screen
        this.goToStep(4);
        
        // Update processing status
        this.updateProcessingStatus('Starting payroll processing...', 10);
        
        fetch('/api/payroll/process', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(requestData)
        })
        .then(response => response.json())
        .then(data => {
            if (data.error) {
                throw new Error(data.error);
            }
            
            this.updateProcessingStatus('Creating payroll transactions...', 40);
            
            // Simulate progress updates
            setTimeout(() => {
                this.updateProcessingStatus('Calculating taxes and deductions...', 70);
                
                setTimeout(() => {
                    this.updateProcessingStatus('Finalizing payroll...', 90);
                    
                    setTimeout(() => {
                        this.showProcessingResults(data);
                    }, 1000);
                }, 1000);
            }, 1000);
        })
        .catch(error => {
            console.error('Error processing payroll:', error);
            this.updateProcessingStatus(`Error: ${error.message}`, 0);
            
            setTimeout(() => {
                const processingDiv = document.getElementById('processing-status');
                if (processingDiv) {
                    processingDiv.innerHTML = `
                        <div class="alert alert-danger">
                            <h4><i class="fas fa-exclamation-triangle"></i> Processing Failed</h4>
                            <p>${error.message}</p>
                            <button class="btn btn-secondary" onclick="payrollManager.goToStep(3)">
                                <i class="fas fa-arrow-left"></i> Go Back
                            </button>
                        </div>
                    `;
                }
            }, 1000);
        });
    }
    
    updateProcessingStatus(message, progress) {
        const messageEl = document.getElementById('processing-message');
        const progressBar = document.querySelector('.progress-bar');
        
        if (messageEl) messageEl.textContent = message;
        if (progressBar) progressBar.style.width = `${progress}%`;
    }
    
    showProcessingResults(data) {
        const processingDiv = document.getElementById('processing-status');
        const resultsDiv = document.getElementById('processing-results');
        const actionButtons = document.getElementById('action-buttons');
        
        if (processingDiv) processingDiv.classList.add('d-none');
        if (resultsDiv) resultsDiv.classList.remove('d-none');
        if (actionButtons) actionButtons.classList.remove('d-none');
        
        if (resultsDiv) {
            resultsDiv.innerHTML = `
                <div class="alert alert-success">
                    <h4><i class="fas fa-check-circle"></i> Payroll Processed Successfully!</h4>
                    <p>Payroll has been processed for ${data.results.total_processed} employees.</p>
                </div>
                
                <div class="row">
                    <div class="col-md-6">
                        <div class="card">
                            <div class="card-header">
                                <h5>Summary</h5>
                            </div>
                            <div class="card-body">
                                <table class="table">
                                    <tr>
                                        <td>Total Amount:</td>
                                        <td><strong>${this.formatCurrency(data.results.total_amount)}</strong></td>
                                    </tr>
                                    <tr>
                                        <td>Employees Processed:</td>
                                        <td><strong>${data.results.total_processed}</strong></td>
                                    </tr>
                                    <tr>
                                        <td>Successfully Processed:</td>
                                        <td><strong>${data.results.success_count}</strong></td>
                                    </tr>
                                    <tr>
                                        <td>Failed:</td>
                                        <td><strong class="${data.results.failed_count > 0 ? 'text-danger' : ''}">
                                            ${data.results.failed_count}
                                        </strong></td>
                                    </tr>
                                </table>
                            </div>
                        </div>
                    </div>
                    
                    <div class="col-md-6">
                        <div class="card">
                            <div class="card-header">
                                <h5>Next Steps</h5>
                            </div>
                            <div class="card-body">
                                <ul>
                                    <li>Review the payroll report</li>
                                    <li>Generate payslips for employees</li>
                                    <li>Export data for accounting</li>
                                    <li>Schedule payment transfers</li>
                                </ul>
                            </div>
                        </div>
                    </div>
                </div>
            `;
        }
    }
    
    formatCurrency(amount) {
        return new Intl.NumberFormat('en-US', {
            style: 'currency',
            currency: 'USD'
        }).format(amount);
    }
    
    showError(message) {
        // Create error toast
        const toast = document.createElement('div');
        toast.className = 'toast toast-error';
        toast.innerHTML = `
            <div class="toast-icon">
                <i class="fas fa-exclamation-circle"></i>
            </div>
            <div class="toast-message">${message}</div>
            <button class="toast-close">&times;</button>
        `;
        
        let container = document.querySelector('.toast-container');
        if (!container) {
            container = document.createElement('div');
            container.className = 'toast-container';
            document.body.appendChild(container);
        }
        
        container.appendChild(toast);
        
        // Auto remove after 5 seconds
        setTimeout(() => {
            toast.classList.add('fade-out');
            setTimeout(() => toast.remove(), 300);
        }, 5000);
        
        // Close button
        toast.querySelector('.toast-close').addEventListener('click', () => {
            toast.classList.add('fade-out');
            setTimeout(() => toast.remove(), 300);
        });
    }
    
    bulkAdjustAttendance() {
        alert('Bulk adjust attendance feature coming soon!');
    }
    
    downloadReport() {
        alert('Download report feature coming soon!');
    }
    
    viewPayroll() {
        if (this.payrollPreview && this.payrollPreview.period) {
            window.location.href = `/payroll/history/${this.payrollPreview.period.id}`;
        }
    }
}

// Initialize payroll manager when DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    window.payrollManager = new PayrollManager();
    
    // Set up modals if Bootstrap is available
    if (typeof bootstrap !== 'undefined') {
        const modals = document.querySelectorAll('.modal');
        modals.forEach(modal => {
            new bootstrap.Modal(modal);
        });
    }
});