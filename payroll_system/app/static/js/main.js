// Main JavaScript file for Payroll System

// Global configuration
const CONFIG = {
    API_BASE_URL: '/api',
    CURRENCY: 'USD',
    DATE_FORMAT: 'YYYY-MM-DD'
};

// Utility functions
class Utils {
    static formatCurrency(amount, currency = CONFIG.CURRENCY) {
        return new Intl.NumberFormat('en-US', {
            style: 'currency',
            currency: currency
        }).format(amount);
    }

    static formatDate(date, format = CONFIG.DATE_FORMAT) {
        const d = new Date(date);
        if (format === 'YYYY-MM-DD') {
            return d.toISOString().split('T')[0];
        }
        return d.toLocaleDateString();
    }

    static debounce(func, wait) {
        let timeout;
        return function executedFunction(...args) {
            const later = () => {
                clearTimeout(timeout);
                func(...args);
            };
            clearTimeout(timeout);
            timeout = setTimeout(later, wait);
        };
    }

    static showToast(message, type = 'info') {
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;
        toast.innerHTML = `
            <div class="toast-icon">
                <i class="fas fa-${this.getToastIcon(type)}"></i>
            </div>
            <div class="toast-message">${message}</div>
            <button class="toast-close">&times;</button>
        `;
        
        const container = document.querySelector('.toast-container');
        if (!container) {
            const newContainer = document.createElement('div');
            newContainer.className = 'toast-container';
            document.body.appendChild(newContainer);
            container = newContainer;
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

    static getToastIcon(type) {
        const icons = {
            success: 'check-circle',
            error: 'exclamation-circle',
            warning: 'exclamation-triangle',
            info: 'info-circle'
        };
        return icons[type] || 'info-circle';
    }

    static validateEmail(email) {
        const re = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
        return re.test(email);
    }

    static validateNumber(value, min = null, max = null) {
        const num = Number(value);
        if (isNaN(num)) return false;
        if (min !== null && num < min) return false;
        if (max !== null && num > max) return false;
        return true;
    }
}

// API Service
class APIService {
    constructor(baseURL = CONFIG.API_BASE_URL) {
        this.baseURL = baseURL;
    }

    async request(endpoint, options = {}) {
        const url = `${this.baseURL}${endpoint}`;
        const defaultOptions = {
            headers: {
                'Content-Type': 'application/json',
                'X-CSRF-Token': this.getCSRFToken()
            },
            credentials: 'same-origin'
        };

        const config = { ...defaultOptions, ...options };

        try {
            const response = await fetch(url, config);
            
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }

            const data = await response.json();
            return data;
        } catch (error) {
            console.error('API Request failed:', error);
            Utils.showToast(`API Error: ${error.message}`, 'error');
            throw error;
        }
    }

    getCSRFToken() {
        const meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.content : '';
    }

    // Payroll API methods
    async calculatePayroll(data) {
        return this.request('/payroll/calculate', {
            method: 'POST',
            body: JSON.stringify(data)
        });
    }

    async processPayroll(data) {
        return this.request('/payroll/process', {
            method: 'POST',
            body: JSON.stringify(data)
        });
    }

    async getPayrollReport(periodId) {
        return this.request(`/payroll/report/${periodId}`);
    }

    // Employee API methods
    async getEmployees(params = {}) {
        const query = new URLSearchParams(params).toString();
        return this.request(`/employees?${query}`);
    }

    async getEmployee(id) {
        return this.request(`/employees/${id}`);
    }

    async getPayslip(employeeId, periodId) {
        return this.request(`/employees/${employeeId}/payslip?period_id=${periodId}`);
    }

    // Reports API methods
    async getPayrollRegister(params) {
        const query = new URLSearchParams(params).toString();
        return this.request(`/reports/payroll-register?${query}`);
    }

    async getTaxSummary(params) {
        const query = new URLSearchParams(params).toString();
        return this.request(`/reports/tax-summary?${query}`);
    }

    async getDepartmentCost(params) {
        const query = new URLSearchParams(params).toString();
        return this.request(`/reports/department-cost?${query}`);
    }

    // Attendance API methods
    async uploadAttendance(file) {
        const formData = new FormData();
        formData.append('file', file);

        return this.request('/attendance/bulk-upload', {
            method: 'POST',
            body: formData
        });
    }
}

// Initialize API Service
const api = new APIService();

// Form handling
class FormHandler {
    constructor(formId) {
        this.form = document.getElementById(formId);
        if (!this.form) return;

        this.init();
    }

    init() {
        this.form.addEventListener('submit', this.handleSubmit.bind(this));
        
        // Add validation to required fields
        const requiredFields = this.form.querySelectorAll('[required]');
        requiredFields.forEach(field => {
            field.addEventListener('blur', this.validateField.bind(this));
        });
    }

    validateField(event) {
        const field = event.target;
        const value = field.value.trim();
        const errorElement = field.parentElement.querySelector('.error-message');

        if (!errorElement) {
            const errorDiv = document.createElement('div');
            errorDiv.className = 'error-message';
            field.parentElement.appendChild(errorDiv);
        }

        if (field.required && !value) {
            this.showError(field, 'This field is required');
            return false;
        }

        if (field.type === 'email' && !Utils.validateEmail(value)) {
            this.showError(field, 'Please enter a valid email address');
            return false;
        }

        if (field.type === 'number') {
            const min = field.min ? Number(field.min) : null;
            const max = field.max ? Number(field.max) : null;
            if (!Utils.validateNumber(value, min, max)) {
                this.showError(field, `Please enter a valid number between ${min || '0'} and ${max || '∞'}`);
                return false;
            }
        }

        this.clearError(field);
        return true;
    }

    showError(field, message) {
        const errorElement = field.parentElement.querySelector('.error-message');
        if (errorElement) {
            errorElement.textContent = message;
            errorElement.style.display = 'block';
            field.classList.add('is-invalid');
        }
    }

    clearError(field) {
        const errorElement = field.parentElement.querySelector('.error-message');
        if (errorElement) {
            errorElement.textContent = '';
            errorElement.style.display = 'none';
            field.classList.remove('is-invalid');
        }
    }

    async handleSubmit(event) {
        event.preventDefault();
        
        // Validate all fields
        const fields = this.form.querySelectorAll('[required]');
        let isValid = true;

        fields.forEach(field => {
            if (!this.validateField({ target: field })) {
                isValid = false;
            }
        });

        if (!isValid) {
            Utils.showToast('Please fix the errors in the form', 'error');
            return;
        }

        // Show loading state
        const submitBtn = this.form.querySelector('button[type="submit"]');
        const originalText = submitBtn.textContent;
        submitBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Processing...';
        submitBtn.disabled = true;

        try {
            const formData = new FormData(this.form);
            const data = Object.fromEntries(formData);
            
            // Handle form submission
            await this.onSubmit(data);
            
            // Reset form on success
            this.form.reset();
            Utils.showToast('Form submitted successfully!', 'success');
            
        } catch (error) {
            console.error('Form submission error:', error);
            Utils.showToast(`Submission failed: ${error.message}`, 'error');
        } finally {
            // Reset button state
            submitBtn.textContent = originalText;
            submitBtn.disabled = false;
        }
    }

    onSubmit(data) {
        // To be overridden by specific form handlers
        console.log('Form data:', data);
        return Promise.resolve();
    }
}

// Data Table Component
class DataTable {
    constructor(elementId, options = {}) {
        this.element = document.getElementById(elementId);
        if (!this.element) return;

        this.options = {
            searchable: true,
            pagination: true,
            pageSize: 10,
            sortable: true,
            ...options
        };

        this.currentPage = 1;
        this.data = [];
        this.filteredData = [];
        this.sortColumn = null;
        this.sortDirection = 'asc';

        this.init();
    }

    init() {
        this.renderTable();
        this.addEventListeners();
    }

    renderTable() {
        const { searchable, pagination } = this.options;
        
        let html = '';

        // Search box
        if (searchable) {
            html += `
                <div class="table-search">
                    <div class="search-box">
                        <i class="fas fa-search"></i>
                        <input type="text" class="search-input" placeholder="Search...">
                    </div>
                </div>
            `;
        }

        // Table
        html += '<div class="table-responsive">';
        html += '<table class="data-table">';
        html += this.renderHeader();
        html += this.renderBody();
        html += '</table>';
        html += '</div>';

        // Pagination
        if (pagination) {
            html += this.renderPagination();
        }

        this.element.innerHTML = html;
    }

    renderHeader() {
        if (!this.options.columns) return '';

        let html = '<thead><tr>';
        
        this.options.columns.forEach(column => {
            const sortable = column.sortable !== false && this.options.sortable;
            const sortClass = sortable ? 'sortable' : '';
            const sortIcon = this.sortColumn === column.key ? 
                (this.sortDirection === 'asc' ? 'fa-sort-up' : 'fa-sort-down') : 
                'fa-sort';
            
            html += `
                <th class="${sortClass}" data-column="${column.key}">
                    ${column.title}
                    ${sortable ? `<i class="fas ${sortIcon}"></i>` : ''}
                </th>
            `;
        });

        if (this.options.actions) {
            html += '<th>Actions</th>';
        }

        html += '</tr></thead>';
        return html;
    }

    renderBody() {
        const data = this.getPageData();
        
        if (data.length === 0) {
            return `
                <tbody>
                    <tr>
                        <td colspan="${this.options.columns.length + (this.options.actions ? 1 : 0)}" class="text-center">
                            <div class="no-data">
                                <i class="fas fa-database"></i>
                                <p>No data available</p>
                            </div>
                        </td>
                    </tr>
                </tbody>
            `;
        }

        let html = '<tbody>';
        
        data.forEach(row => {
            html += '<tr>';
            
            this.options.columns.forEach(column => {
                const value = this.formatCell(row[column.key], column);
                html += `<td>${value}</td>`;
            });

            if (this.options.actions) {
                html += '<td class="actions">';
                this.options.actions.forEach(action => {
                    html += `
                        <button class="btn btn-sm ${action.class || 'btn-primary'}" 
                                data-action="${action.name}" 
                                data-id="${row.id}">
                            <i class="fas fa-${action.icon}"></i> ${action.label}
                        </button>
                    `;
                });
                html += '</td>';
            }

            html += '</tr>';
        });

        html += '</tbody>';
        return html;
    }

    formatCell(value, column) {
        if (column.formatter) {
            return column.formatter(value);
        }

        if (column.type === 'currency') {
            return Utils.formatCurrency(value);
        }

        if (column.type === 'date') {
            return Utils.formatDate(value);
        }

        if (column.type === 'boolean') {
            return value ? 
                '<span class="badge badge-success"><i class="fas fa-check"></i> Yes</span>' :
                '<span class="badge badge-danger"><i class="fas fa-times"></i> No</span>';
        }

        return value || '-';
    }

    getPageData() {
        if (!this.options.pagination) {
            return this.filteredData;
        }

        const start = (this.currentPage - 1) * this.options.pageSize;
        const end = start + this.options.pageSize;
        return this.filteredData.slice(start, end);
    }

    renderPagination() {
        const totalPages = Math.ceil(this.filteredData.length / this.options.pageSize);
        
        if (totalPages <= 1) return '';

        let html = '<div class="pagination">';
        
        // Previous button
        html += `
            <button class="page-btn ${this.currentPage === 1 ? 'disabled' : ''}" 
                    data-page="prev">
                <i class="fas fa-chevron-left"></i>
            </button>
        `;

        // Page numbers
        for (let i = 1; i <= totalPages; i++) {
            if (i === 1 || i === totalPages || (i >= this.currentPage - 2 && i <= this.currentPage + 2)) {
                html += `
                    <button class="page-btn ${i === this.currentPage ? 'active' : ''}" 
                            data-page="${i}">
                        ${i}
                    </button>
                `;
            } else if (i === this.currentPage - 3 || i === this.currentPage + 3) {
                html += '<span class="page-dots">...</span>';
            }
        }

        // Next button
        html += `
            <button class="page-btn ${this.currentPage === totalPages ? 'disabled' : ''}" 
                    data-page="next">
                <i class="fas fa-chevron-right"></i>
            </button>
        `;

        html += '</div>';
        return html;
    }

    addEventListeners() {
        // Search
        const searchInput = this.element.querySelector('.search-input');
        if (searchInput) {
            searchInput.addEventListener('input', Utils.debounce((e) => {
                this.search(e.target.value);
            }, 300));
        }

        // Sort
        const sortableHeaders = this.element.querySelectorAll('th.sortable');
        sortableHeaders.forEach(header => {
            header.addEventListener('click', () => {
                const column = header.dataset.column;
                this.sort(column);
            });
        });

        // Pagination
        this.element.addEventListener('click', (e) => {
            if (e.target.closest('.page-btn')) {
                const btn = e.target.closest('.page-btn');
                const page = btn.dataset.page;
                
                if (page === 'prev') {
                    this.goToPage(this.currentPage - 1);
                } else if (page === 'next') {
                    this.goToPage(this.currentPage + 1);
                } else {
                    this.goToPage(parseInt(page));
                }
            }

            // Action buttons
            if (e.target.closest('[data-action]')) {
                const btn = e.target.closest('[data-action]');
                const action = btn.dataset.action;
                const id = btn.dataset.id;
                this.handleAction(action, id);
            }
        });
    }

    search(query) {
        if (!query) {
            this.filteredData = [...this.data];
        } else {
            query = query.toLowerCase();
            this.filteredData = this.data.filter(row => {
                return this.options.columns.some(column => {
                    const value = row[column.key];
                    return value && value.toString().toLowerCase().includes(query);
                });
            });
        }
        
        this.currentPage = 1;
        this.renderTable();
    }

    sort(column) {
        if (this.sortColumn === column) {
            this.sortDirection = this.sortDirection === 'asc' ? 'desc' : 'asc';
        } else {
            this.sortColumn = column;
            this.sortDirection = 'asc';
        }

        this.filteredData.sort((a, b) => {
            let aValue = a[column];
            let bValue = b[column];

            if (typeof aValue === 'string') {
                aValue = aValue.toLowerCase();
                bValue = bValue.toLowerCase();
            }

            if (aValue < bValue) return this.sortDirection === 'asc' ? -1 : 1;
            if (aValue > bValue) return this.sortDirection === 'asc' ? 1 : -1;
            return 0;
        });

        this.renderTable();
    }

    goToPage(page) {
        const totalPages = Math.ceil(this.filteredData.length / this.options.pageSize);
        if (page < 1 || page > totalPages) return;
        
        this.currentPage = page;
        this.renderTable();
        
        // Scroll to top of table
        this.element.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }

    handleAction(action, id) {
        if (this.options.onAction) {
            this.options.onAction(action, id);
        }
    }

    setData(data) {
        this.data = data;
        this.filteredData = [...data];
        this.currentPage = 1;
        this.renderTable();
    }

    updateRow(id, newData) {
        const index = this.data.findIndex(row => row.id === id);
        if (index !== -1) {
            this.data[index] = { ...this.data[index], ...newData };
            this.filteredData = [...this.data];
            this.renderTable();
        }
    }

    removeRow(id) {
        this.data = this.data.filter(row => row.id !== id);
        this.filteredData = [...this.data];
        this.renderTable();
    }
}

// Initialize when DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    // Initialize all forms with form handler
    const forms = document.querySelectorAll('form[data-validate]');
    forms.forEach(form => {
        new FormHandler(form.id);
    });

    // Add active state to current nav link
    const currentPath = window.location.pathname;
    const navLinks = document.querySelectorAll('.nav-link');
    navLinks.forEach(link => {
        if (link.getAttribute('href') === currentPath) {
            link.classList.add('active');
        }
    });

    // Add loading state to all buttons with data-loading attribute
    const buttons = document.querySelectorAll('[data-loading]');
    buttons.forEach(button => {
        button.addEventListener('click', function() {
            if (!this.classList.contains('loading')) {
                const originalHTML = this.innerHTML;
                this.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Loading...';
                this.classList.add('loading');
                this.disabled = true;

                // Restore after 5 seconds if not restored by the actual action
                setTimeout(() => {
                    if (this.classList.contains('loading')) {
                        this.innerHTML = originalHTML;
                        this.classList.remove('loading');
                        this.disabled = false;
                    }
                }, 5000);
            }
        });
    });

    // Auto-dismiss alerts after 5 seconds
    const alerts = document.querySelectorAll('.alert');
    alerts.forEach(alert => {
        setTimeout(() => {
            alert.style.opacity = '0';
            setTimeout(() => alert.remove(), 300);
        }, 5000);
    });

    // Add confirm dialog to destructive actions
    const destructiveButtons = document.querySelectorAll('[data-confirm]');
    destructiveButtons.forEach(button => {
        button.addEventListener('click', function(e) {
            const message = this.dataset.confirm || 'Are you sure you want to perform this action?';
            if (!confirm(message)) {
                e.preventDefault();
                e.stopPropagation();
            }
        });
    });

    // Initialize tooltips
    const tooltips = document.querySelectorAll('[title]');
    tooltips.forEach(element => {
        element.addEventListener('mouseenter', function() {
            const tooltip = document.createElement('div');
            tooltip.className = 'tooltip';
            tooltip.textContent = this.title;
            document.body.appendChild(tooltip);

            const rect = this.getBoundingClientRect();
            tooltip.style.left = `${rect.left + rect.width / 2 - tooltip.offsetWidth / 2}px`;
            tooltip.style.top = `${rect.top - tooltip.offsetHeight - 10}px`;

            this._tooltip = tooltip;
        });

        element.addEventListener('mouseleave', function() {
            if (this._tooltip) {
                this._tooltip.remove();
                delete this._tooltip;
            }
        });
    });

    // Add copy to clipboard functionality
    const copyButtons = document.querySelectorAll('[data-copy]');
    copyButtons.forEach(button => {
        button.addEventListener('click', function() {
            const text = this.dataset.copy;
            navigator.clipboard.writeText(text).then(() => {
                const originalHTML = this.innerHTML;
                this.innerHTML = '<i class="fas fa-check"></i> Copied!';
                setTimeout(() => {
                    this.innerHTML = originalHTML;
                }, 2000);
            });
        });
    });
});

// Toast styles (injected dynamically)
const toastStyles = `
.toast-container {
    position: fixed;
    top: 20px;
    right: 20px;
    z-index: 9999;
    max-width: 400px;
}

.toast {
    background: white;
    border-radius: 8px;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
    padding: 1rem;
    margin-bottom: 1rem;
    display: flex;
    align-items: center;
    gap: 1rem;
    animation: slideInRight 0.3s ease-out;
    border-left: 4px solid #3498db;
}

.toast-success {
    border-left-color: #27ae60;
}

.toast-error {
    border-left-color: #e74c3c;
}

.toast-warning {
    border-left-color: #f39c12;
}

.toast-icon {
    font-size: 1.5rem;
}

.toast-success .toast-icon {
    color: #27ae60;
}

.toast-error .toast-icon {
    color: #e74c3c;
}

.toast-warning .toast-icon {
    color: #f39c12;
}

.toast-message {
    flex: 1;
}

.toast-close {
    background: none;
    border: none;
    font-size: 1.5rem;
    cursor: pointer;
    color: #95a5a6;
    padding: 0;
    width: 24px;
    height: 24px;
    display: flex;
    align-items: center;
    justify-content: center;
}

.toast-close:hover {
    color: #7f8c8d;
}

.fade-out {
    animation: fadeOut 0.3s ease-out forwards;
}

@keyframes slideInRight {
    from {
        transform: translateX(100%);
        opacity: 0;
    }
    to {
        transform: translateX(0);
        opacity: 1;
    }
}

@keyframes fadeOut {
    from {
        transform: translateX(0);
        opacity: 1;
    }
    to {
        transform: translateX(100%);
        opacity: 0;
    }
}
`;

// Inject toast styles
const styleSheet = document.createElement('style');
styleSheet.textContent = toastStyles;
document.head.appendChild(styleSheet);

// Export utilities for use in other modules
window.Utils = Utils;
window.APIService = APIService;
window.DataTable = DataTable;
window.FormHandler = FormHandler;