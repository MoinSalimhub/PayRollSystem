// Dashboard-specific JavaScript

class DashboardManager {
    constructor() {
        this.charts = {};
        this.stats = {};
        this.init();
    }
    
    init() {
        this.loadDashboardStats();
        this.setupEventListeners();
        this.startAutoRefresh();
    }
    
    loadDashboardStats() {
        fetch('/api/dashboard/stats')
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    this.stats = data;
                    this.updateStatsDisplay();
                    this.renderCharts();
                } else {
                    console.error('Failed to load dashboard stats:', data.error);
                }
            })
            .catch(error => {
                console.error('Error loading dashboard stats:', error);
                this.showError('Failed to load dashboard data');
            });
    }
    
    updateStatsDisplay() {
        // Update quick stats
        document.querySelectorAll('.stat-value').forEach(element => {
            const statType = element.parentElement.querySelector('.stat-label').textContent.toLowerCase();
            if (statType.includes('employee')) {
                element.textContent = this.stats.total_employees || 0;
            } else if (statType.includes('payroll')) {
                element.textContent = this.formatCurrency(this.stats.current_month_payroll || 0);
            } else if (statType.includes('department')) {
                element.textContent = this.stats.total_departments || 0;
            } else if (statType.includes('pending')) {
                element.textContent = this.stats.pending_approvals || 0;
            }
        });
        
        // Update additional stats if elements exist
        const todayAttendance = document.getElementById('attendanceToday');
        const avgSalary = document.getElementById('avgSalary');
        const ytdPayroll = document.getElementById('ytdPayroll');
        const processedCount = document.getElementById('processedCount');
        
        if (todayAttendance) todayAttendance.textContent = this.stats.today_attendance || 0;
        if (avgSalary) avgSalary.textContent = this.formatCurrency(this.stats.avg_salary || 0);
        if (ytdPayroll) ytdPayroll.textContent = this.formatCurrency(this.stats.ytd_payroll || 0);
        if (processedCount) processedCount.textContent = this.stats.processed_periods || 0;
    }
    
    renderCharts() {
        // Department Distribution Chart
        this.renderDepartmentChart();
        
        // Payroll Trend Chart (if data available)
        if (this.stats.payroll_trend) {
            this.renderPayrollTrendChart();
        }
    }
    
    renderDepartmentChart() {
        const ctx = document.getElementById('departmentChart');
        if (!ctx) return;
        
        if (this.charts.department) {
            this.charts.department.destroy();
        }
        
        const data = this.stats.department_data || [];
        const labels = data.map(d => d.name);
        const values = data.map(d => d.employee_count);
        
        this.charts.department = new Chart(ctx, {
            type: 'pie',
            data: {
                labels: labels,
                datasets: [{
                    data: values,
                    backgroundColor: [
                        '#3498db', '#2ecc71', '#e74c3c', '#f39c12',
                        '#9b59b6', '#1abc9c', '#d35400', '#34495e'
                    ],
                    borderWidth: 1
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'right',
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                let label = context.label || '';
                                if (label) {
                                    label += ': ';
                                }
                                label += context.raw + ' employees';
                                return label;
                            }
                        }
                    }
                }
            }
        });
    }
    
    renderPayrollTrendChart() {
        const canvas = document.getElementById('payrollTrendChart');
        if (!canvas || !this.stats.payroll_trend) return;
        
        const ctx = canvas.getContext('2d');
        const trendData = this.stats.payroll_trend;
        
        if (this.charts.trend) {
            this.charts.trend.destroy();
        }
        
        this.charts.trend = new Chart(ctx, {
            type: 'line',
            data: {
                labels: trendData.labels,
                datasets: [{
                    label: 'Payroll Amount',
                    data: trendData.values,
                    borderColor: '#3498db',
                    backgroundColor: 'rgba(52, 152, 219, 0.1)',
                    fill: true,
                    tension: 0.4
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            callback: function(value) {
                                return '$' + value.toLocaleString();
                            }
                        }
                    }
                },
                plugins: {
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                return 'Amount: $' + context.parsed.y.toLocaleString();
                            }
                        }
                    }
                }
            }
        });
    }
    
    setupEventListeners() {
        // Quick action buttons
        document.querySelectorAll('.quick-action').forEach(button => {
            button.addEventListener('click', (e) => {
                const action = e.target.dataset.action;
                this.handleQuickAction(action);
            });
        });
        
        // Refresh button
        const refreshBtn = document.getElementById('refreshDashboard');
        if (refreshBtn) {
            refreshBtn.addEventListener('click', () => {
                this.refreshDashboard();
            });
        }
        
        // Chart period selector
        const periodSelect = document.getElementById('chartPeriod');
        if (periodSelect) {
            periodSelect.addEventListener('change', () => {
                this.updateChartPeriod(periodSelect.value);
            });
        }
    }
    
    handleQuickAction(action) {
        switch(action) {
            case 'run_payroll':
                window.location.href = '/payroll/process';
                break;
            case 'add_employee':
                window.location.href = '/employees/add';
                break;
            case 'generate_report':
                window.location.href = '/reports';
                break;
            case 'view_attendance':
                window.location.href = '/attendance';
                break;
            default:
                console.warn('Unknown action:', action);
        }
    }
    
    refreshDashboard() {
        const refreshBtn = document.getElementById('refreshDashboard');
        if (refreshBtn) {
            refreshBtn.disabled = true;
            refreshBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Refreshing...';
        }
        
        this.loadDashboardStats();
        
        setTimeout(() => {
            if (refreshBtn) {
                refreshBtn.disabled = false;
                refreshBtn.innerHTML = '<i class="fas fa-sync-alt"></i> Refresh';
            }
        }, 1000);
    }
    
    updateChartPeriod(period) {
        // Update charts based on selected period
        fetch(`/api/dashboard/stats?period=${period}`)
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    this.stats = data;
                    this.renderCharts();
                }
            })
            .catch(error => {
                console.error('Error updating chart period:', error);
            });
    }
    
    startAutoRefresh() {
        // Auto-refresh every 5 minutes
        setInterval(() => {
            this.loadDashboardStats();
        }, 300000); // 5 minutes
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
}

// Initialize dashboard when DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    window.dashboard = new DashboardManager();
    
    // Set up activity item clicks
    document.querySelectorAll('.activity-item').forEach(item => {
        item.addEventListener('click', function() {
            const entityId = this.dataset.entityId;
            const entityType = this.dataset.entityType;
            
            if (entityId && entityType) {
                switch(entityType) {
                    case 'payroll':
                        window.location.href = `/payroll/history/${entityId}`;
                        break;
                    case 'employee':
                        window.location.href = `/employees/${entityId}`;
                        break;
                    // Add more cases as needed
                }
            }
        });
    });
    
    // Set up upcoming payroll actions
    document.querySelectorAll('.process-payroll-btn').forEach(button => {
        button.addEventListener('click', function(e) {
            e.stopPropagation();
            const periodId = this.dataset.periodId;
            if (periodId) {
                window.location.href = `/payroll/process/${periodId}`;
            }
        });
    });
    
    // Initialize tooltips
    const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    tooltipTriggerList.map(function (tooltipTriggerEl) {
        return new bootstrap.Tooltip(tooltipTriggerEl);
    });
});