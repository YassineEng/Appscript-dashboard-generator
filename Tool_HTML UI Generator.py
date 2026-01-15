import json
from datetime import datetime
from typing import Dict, List, Optional, Any

from lfx.custom.custom_component.component import Component
from lfx.io import (
    MessageTextInput,
    Output,
    DropdownInput,
    BoolInput,
    DataInput
)
from lfx.schema.data import Data
from lfx.log.logger import logger

class HTMLUIGeneratorTool(Component):
    """
    Generates HTML UI components for Google Apps Script Web Apps
    Tool for maintenance system dashboards and interfaces
    """
    
    display_name = "Tool: HTML UI Generator"
    description = "Generates HTML interfaces for maintenance web apps"
    icon = "layout"
    name = "HTMLUIGeneratorTool"
    
    inputs = [
        MessageTextInput(
            name="natural_language_query",
            display_name="Natural Language Query",
            info="Describe the UI needed (e.g., 'Equipment dashboard with status cards')",
            tool_mode=True,
            required=False
        ),
        
        DropdownInput(
            name="ui_type",
            display_name="UI Type",
            options=[
                "maintenance_dashboard",
                "equipment_form", 
                "status_report",
                "admin_panel"
            ],
            value="maintenance_dashboard",
            tool_mode=True
        ),
        
        DataInput(
            name="data_structure",
            display_name="Data Structure JSON",
            info="JSON describing data to display",
            required=False,
            tool_mode=True
        ),
        
        BoolInput(
            name="include_css_framework",
            display_name="Include CSS Framework",
            value=True,
            tool_mode=True
        ),
        
        DropdownInput(
            name="css_framework",
            display_name="CSS Framework",
            options=["bootstrap", "tailwind", "materialize", "custom", "none"],
            value="bootstrap",
            tool_mode=True
        ),
        
        BoolInput(
            name="include_javascript",
            display_name="Include JavaScript",
            value=True,
            tool_mode=True
        ),
        
        BoolInput(
            name="responsive_design",
            display_name="Responsive Design",
            value=True,
            tool_mode=True
        ),
        
        BoolInput(
            name="dark_mode",
            display_name="Dark Mode Support",
            value=True,
            tool_mode=True
        )
    ]
    
    outputs = [
        Output(display_name="HTML Code", name="html_code", method="generate_html"),
        Output(display_name="Full UI Package", name="full_package", method="generate_full_package")
    ]
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.generated_components = {}
        
    def _generate_maintenance_dashboard(self) -> Dict:
        """Generate maintenance supervisor dashboard"""
        return {
            "html": """<!DOCTYPE html>
<html>
<head>
    <base target="_top">
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Maintenance Dashboard</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css">
</head>
<body>
    <div class="container-fluid">
        <!-- Header -->
        <nav class="navbar navbar-dark bg-primary mb-4">
            <div class="container-fluid">
                <a class="navbar-brand" href="#">
                    <i class="fas fa-tools me-2"></i>Maintenance Dashboard
                </a>
                <div class="d-flex">
                    <span class="navbar-text me-3" id="current-time"></span>
                    <button class="btn btn-outline-light btn-sm" onclick="toggleDarkMode()">
                        <i class="fas fa-moon"></i>
                    </button>
                </div>
            </div>
        </nav>
        
        <!-- Stats Cards -->
        <div class="row mb-4">
            <div class="col-md-3 col-sm-6 mb-3">
                <div class="card border-primary">
                    <div class="card-body">
                        <div class="d-flex justify-content-between">
                            <div>
                                <h6 class="card-subtitle text-muted">Active Work Orders</h6>
                                <h2 class="card-title mt-2" id="active-wo">0</h2>
                            </div>
                            <div class="align-self-center">
                                <i class="fas fa-clipboard-list fa-2x text-primary"></i>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
            
            <div class="col-md-3 col-sm-6 mb-3">
                <div class="card border-warning">
                    <div class="card-body">
                        <div class="d-flex justify-content-between">
                            <div>
                                <h6 class="card-subtitle text-muted">Pending Requests</h6>
                                <h2 class="card-title mt-2" id="pending-requests">0</h2>
                            </div>
                            <div class="align-self-center">
                                <i class="fas fa-exclamation-triangle fa-2x text-warning"></i>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
            
            <div class="col-md-3 col-sm-6 mb-3">
                <div class="card border-success">
                    <div class="card-body">
                        <div class="d-flex justify-content-between">
                            <div>
                                <h6 class="card-subtitle text-muted">Completed Today</h6>
                                <h2 class="card-title mt-2" id="completed-today">0</h2>
                            </div>
                            <div class="align-self-center">
                                <i class="fas fa-check-circle fa-2x text-success"></i>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
            
            <div class="col-md-3 col-sm-6 mb-3">
                <div class="card border-danger">
                    <div class="card-body">
                        <div class="d-flex justify-content-between">
                            <div>
                                <h6 class="card-subtitle text-muted">Critical Issues</h6>
                                <h2 class="card-title mt-2" id="critical-issues">0</h2>
                            </div>
                            <div class="align-self-center">
                                <i class="fas fa-skull-crossbones fa-2x text-danger"></i>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
        
        <!-- Equipment Status Table -->
        <div class="card mb-4">
            <div class="card-header bg-light">
                <h5 class="mb-0"><i class="fas fa-server me-2"></i>Equipment Status</h5>
            </div>
            <div class="card-body p-0">
                <div class="table-responsive">
                    <table class="table table-hover mb-0" id="equipment-table">
                        <thead class="table-light">
                            <tr>
                                <th>Equipment ID</th>
                                <th>Type</th>
                                <th>Location</th>
                                <th>Status</th>
                                <th>Last Maintenance</th>
                                <th>Actions</th>
                            </tr>
                        </thead>
                        <tbody id="equipment-tbody">
                            <!-- Dynamic content -->
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
        
        <!-- Quick Actions -->
        <div class="row mb-4">
            <div class="col-12">
                <div class="card">
                    <div class="card-header bg-light">
                        <h5 class="mb-0"><i class="fas fa-bolt me-2"></i>Quick Actions</h5>
                    </div>
                    <div class="card-body">
                        <div class="row g-2">
                            <div class="col-md-3 col-sm-6">
                                <button class="btn btn-primary w-100" onclick="openNewRequest()">
                                    <i class="fas fa-plus me-2"></i>New Request
                                </button>
                            </div>
                            <div class="col-md-3 col-sm-6">
                                <button class="btn btn-success w-100" onclick="openPMChecklist()">
                                    <i class="fas fa-clipboard-check me-2"></i>PM Checklist
                                </button>
                            </div>
                            <div class="col-md-3 col-sm-6">
                                <button class="btn btn-warning w-100" onclick="openPartsRequest()">
                                    <i class="fas fa-box-open me-2"></i>Parts Request
                                </button>
                            </div>
                            <div class="col-md-3 col-sm-6">
                                <button class="btn btn-info w-100" onclick="generateReport()">
                                    <i class="fas fa-chart-bar me-2"></i>Generate Report
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>
    
    <!-- Bootstrap JS -->
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
    
    <script>
        // Dashboard JavaScript
        let darkMode = false;
        
        function toggleDarkMode() {
            darkMode = !darkMode;
            document.body.setAttribute('data-theme', darkMode ? 'dark' : 'light');
            localStorage.setItem('darkMode', darkMode);
            
            const button = document.querySelector('[onclick="toggleDarkMode()"]');
            const icon = button.querySelector('i');
            icon.className = darkMode ? 'fas fa-sun' : 'fas fa-moon';
        }
        
        function loadDashboardData() {
            google.script.run
                .withSuccessHandler(updateDashboard)
                .withFailureHandler(showError)
                .getDashboardData();
        }
        
        function updateDashboard(data) {
            document.getElementById('active-wo').textContent = data.activeWorkOrders || 0;
            document.getElementById('pending-requests').textContent = data.pendingRequests || 0;
            document.getElementById('completed-today').textContent = data.completedToday || 0;
            document.getElementById('critical-issues').textContent = data.criticalIssues || 0;
        }
        
        function openNewRequest() {
            google.script.run
                .withSuccessHandler(response => {
                    window.open(response.url, '_blank');
                })
                .withFailureHandler(showError)
                .createNewRequestForm();
        }
        
        function showError(error) {
            console.error('Error:', error);
            alert('Error: ' + error.message);
        }
        
        // Initialize dashboard
        document.addEventListener('DOMContentLoaded', function() {
            const savedDarkMode = localStorage.getItem('darkMode') === 'true';
            if (savedDarkMode) {
                toggleDarkMode();
            }
            
            function updateTime() {
                const now = new Date();
                document.getElementById('current-time').textContent = 
                    now.toLocaleDateString() + ' ' + now.toLocaleTimeString();
            }
            
            updateTime();
            setInterval(updateTime, 1000);
            
            loadDashboardData();
            setInterval(loadDashboardData, 60000);
        });
    </script>
</body>
</html>""",
            "css": """/* Custom CSS for Maintenance Dashboard */
:root {
    --primary-color: #4285F4;
    --secondary-color: #34A853;
}

[data-theme="dark"] {
    --bg-color: #1a1a1a;
    --text-color: #ffffff;
}

body {
    font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    background-color: #f8f9fa;
}

.card {
    transition: transform 0.2s;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
}

.card:hover {
    transform: translateY(-2px);
    box-shadow: 0 4px 8px rgba(0,0,0,0.15);
}

.status-badge {
    padding: 0.25rem 0.75rem;
    border-radius: 1rem;
    font-size: 0.875rem;
    font-weight: 500;
}

.status-operational {
    background-color: #d4edda;
    color: #155724;
}

.status-maintenance {
    background-color: #fff3cd;
    color: #856404;
}

.status-down {
    background-color: #f8d7da;
    color: #721c24;
}

@media (max-width: 768px) {
    .table-responsive {
        font-size: 0.875rem;
    }
    
    .card-body {
        padding: 1rem;
    }
}""",
            "javascript": """// Additional JavaScript utilities
function formatDate(dateString) {
    if (!dateString) return 'Never';
    const date = new Date(dateString);
    return date.toLocaleDateString();
}

function showMessage(message, type = 'info') {
    const toast = document.createElement('div');
    toast.className = `toast align-items-center text-white bg-${type} border-0`;
    toast.innerHTML = `
        <div class="d-flex">
            <div class="toast-body">${message}</div>
            <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
        </div>
    `;
    
    const container = document.getElementById('toast-container') || createToastContainer();
    container.appendChild(toast);
    
    const bsToast = new bootstrap.Toast(toast);
    bsToast.show();
    
    toast.addEventListener('hidden.bs.toast', () => {
        toast.remove();
    });
}

function createToastContainer() {
    const container = document.createElement('div');
    container.id = 'toast-container';
    container.className = 'toast-container position-fixed bottom-0 end-0 p-3';
    container.style.zIndex = '1050';
    document.body.appendChild(container);
    return container;
}"""
        }
    
    def _generate_equipment_form(self) -> Dict:
        """Generate equipment maintenance form"""
        return {
            "html": """<!DOCTYPE html>
<html>
<head>
    <base target="_top">
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Equipment Maintenance Form</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
</head>
<body>
    <div class="container mt-4">
        <h2 class="mb-4"><i class="fas fa-tools me-2"></i>Equipment Maintenance Form</h2>
        
        <form id="maintenance-form">
            <!-- Equipment Selection -->
            <div class="card mb-3">
                <div class="card-header">Equipment Information</div>
                <div class="card-body">
                    <div class="mb-3">
                        <label class="form-label">Equipment *</label>
                        <select class="form-select" id="equipment-select" required>
                            <option value="">Select Equipment</option>
                            <option value="PUMP-101">PUMP-101 - Centrifugal Pump</option>
                            <option value="MOTOR-A23">MOTOR-A23 - AC Motor</option>
                            <option value="VALVE-X45">VALVE-X45 - Ball Valve</option>
                        </select>
                    </div>
                    
                    <div class="row">
                        <div class="col-md-6">
                            <label class="form-label">Maintenance Type *</label>
                            <select class="form-select" id="maintenance-type" required>
                                <option value="">Select Type</option>
                                <option value="preventive">Preventive Maintenance</option>
                                <option value="corrective">Corrective Maintenance</option>
                                <option value="emergency">Emergency Repair</option>
                                <option value="inspection">Inspection</option>
                            </select>
                        </div>
                        <div class="col-md-6">
                            <label class="form-label">Priority *</label>
                            <select class="form-select" id="priority" required>
                                <option value="">Select Priority</option>
                                <option value="P1">P1 - Emergency (4hr response)</option>
                                <option value="P2">P2 - High (24hr response)</option>
                                <option value="P3">P3 - Medium (3 days)</option>
                                <option value="P4">P4 - Low (1 week)</option>
                            </select>
                        </div>
                    </div>
                </div>
            </div>
            
            <!-- Maintenance Details -->
            <div class="card mb-3">
                <div class="card-header">Maintenance Details</div>
                <div class="card-body">
                    <div class="mb-3">
                        <label class="form-label">Issue Description *</label>
                        <textarea class="form-control" id="issue-description" rows="3" required 
                                  placeholder="Describe the issue or maintenance required..."></textarea>
                    </div>
                    
                    <div class="mb-3">
                        <label class="form-label">Work Performed *</label>
                        <textarea class="form-control" id="work-performed" rows="3" required 
                                  placeholder="Describe the work performed..."></textarea>
                    </div>
                    
                    <div class="row">
                        <div class="col-md-6">
                            <label class="form-label">Technician *</label>
                            <input type="text" class="form-control" id="technician" required>
                        </div>
                        <div class="col-md-6">
                            <label class="form-label">Hours Spent</label>
                            <input type="number" class="form-control" id="hours-spent" min="0" step="0.5">
                        </div>
                    </div>
                </div>
            </div>
            
            <!-- Safety & Compliance -->
            <div class="card mb-3">
                <div class="card-header">Safety & Compliance</div>
                <div class="card-body">
                    <div class="mb-3">
                        <div class="form-check">
                            <input class="form-check-input" type="checkbox" id="loto-required">
                            <label class="form-check-label">Lockout/Tagout (LOTO) Required</label>
                        </div>
                    </div>
                    
                    <div class="mb-3">
                        <label class="form-label">Safety Observations</label>
                        <textarea class="form-control" id="safety-observations" rows="2"></textarea>
                    </div>
                    
                    <div class="mb-3">
                        <label class="form-label">Parts Used</label>
                        <textarea class="form-control" id="parts-used" rows="2" 
                                  placeholder="List any parts or materials used..."></textarea>
                    </div>
                </div>
            </div>
            
            <!-- Submit -->
            <div class="d-flex justify-content-between">
                <button type="button" class="btn btn-secondary" onclick="cancelForm()">
                    Cancel
                </button>
                <button type="submit" class="btn btn-primary">
                    <i class="fas fa-save me-2"></i>Submit Maintenance Record
                </button>
            </div>
        </form>
    </div>
    
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
    
    <script>
        document.getElementById('maintenance-form').addEventListener('submit', function(e) {
            e.preventDefault();
            
            const formData = {
                equipment: document.getElementById('equipment-select').value,
                maintenanceType: document.getElementById('maintenance-type').value,
                priority: document.getElementById('priority').value,
                issueDescription: document.getElementById('issue-description').value,
                workPerformed: document.getElementById('work-performed').value,
                technician: document.getElementById('technician').value,
                hoursSpent: document.getElementById('hours-spent').value,
                lotoRequired: document.getElementById('loto-required').checked,
                safetyObservations: document.getElementById('safety-observations').value,
                partsUsed: document.getElementById('parts-used').value,
                timestamp: new Date().toISOString()
            };
            
            google.script.run
                .withSuccessHandler(response => {
                    alert('Maintenance record saved successfully!');
                    window.location.reload();
                })
                .withFailureHandler(error => {
                    alert('Error saving record: ' + error.message);
                })
                .saveMaintenanceRecord(formData);
        });
        
        function cancelForm() {
            if (confirm('Are you sure you want to cancel? Any unsaved changes will be lost.')) {
                window.location.href = 'https://script.google.com';
            }
        }
    </script>
</body>
</html>"""
        }
    
    def _generate_status_report(self) -> Dict:
        """Generate status report UI"""
        return {
            "html": """<!DOCTYPE html>
<html>
<head>
    <base target="_top">
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Maintenance Status Report</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css">
</head>
<body>
    <div class="container-fluid mt-3">
        <h2 class="mb-4"><i class="fas fa-chart-bar me-2"></i>Maintenance Status Report</h2>
        
        <!-- Report Controls -->
        <div class="card mb-3">
            <div class="card-body">
                <div class="row g-3">
                    <div class="col-md-3">
                        <label class="form-label">Report Period</label>
                        <select class="form-select" id="report-period">
                            <option value="today">Today</option>
                            <option value="week" selected>This Week</option>
                            <option value="month">This Month</option>
                            <option value="quarter">This Quarter</option>
                            <option value="year">This Year</option>
                            <option value="custom">Custom Range</option>
                        </select>
                    </div>
                    <div class="col-md-3">
                        <label class="form-label">Report Type</label>
                        <select class="form-select" id="report-type">
                            <option value="summary">Summary Report</option>
                            <option value="detailed">Detailed Report</option>
                            <option value="equipment">Equipment Analysis</option>
                            <option value="downtime">Downtime Analysis</option>
                        </select>
                    </div>
                    <div class="col-md-3">
                        <label class="form-label">Department</label>
                        <select class="form-select" id="department">
                            <option value="all">All Departments</option>
                            <option value="mechanical">Mechanical</option>
                            <option value="electrical">Electrical</option>
                            <option value="instrumentation">Instrumentation</option>
                        </select>
                    </div>
                    <div class="col-md-3 d-flex align-items-end">
                        <button class="btn btn-primary w-100" onclick="generateReport()">
                            <i class="fas fa-sync me-2"></i>Generate Report
                        </button>
                    </div>
                </div>
            </div>
        </div>
        
        <!-- Report Results -->
        <div id="report-results">
            <!-- Dynamic content will be loaded here -->
            <div class="text-center py-5">
                <i class="fas fa-chart-pie fa-3x text-muted mb-3"></i>
                <p class="text-muted">Select report options and click "Generate Report"</p>
            </div>
        </div>
        
        <!-- Export Options -->
        <div class="card mt-3">
            <div class="card-body">
                <h5 class="card-title">Export Options</h5>
                <div class="btn-group" role="group">
                    <button type="button" class="btn btn-outline-primary" onclick="exportToPDF()">
                        <i class="fas fa-file-pdf me-2"></i>Export as PDF
                    </button>
                    <button type="button" class="btn btn-outline-success" onclick="exportToExcel()">
                        <i class="fas fa-file-excel me-2"></i>Export as Excel
                    </button>
                    <button type="button" class="btn btn-outline-info" onclick="exportToCSV()">
                        <i class="fas fa-file-csv me-2"></i>Export as CSV
                    </button>
                </div>
            </div>
        </div>
    </div>
    
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
    
    <script>
        function generateReport() {
            const reportData = {
                period: document.getElementById('report-period').value,
                type: document.getElementById('report-type').value,
                department: document.getElementById('department').value
            };
            
            google.script.run
                .withSuccessHandler(displayReport)
                .withFailureHandler(showError)
                .generateMaintenanceReport(reportData);
        }
        
        function displayReport(data) {
            const container = document.getElementById('report-results');
            
            if (data.summary) {
                container.innerHTML = `
                    <div class="card">
                        <div class="card-header">
                            <h5 class="mb-0">Report Summary</h5>
                        </div>
                        <div class="card-body">
                            <div class="row mb-4">
                                <div class="col-md-3">
                                    <div class="card text-white bg-primary">
                                        <div class="card-body">
                                            <h6 class="card-title">Total Work Orders</h6>
                                            <h2>${data.summary.totalWorkOrders || 0}</h2>
                                        </div>
                                    </div>
                                </div>
                                <div class="col-md-3">
                                    <div class="card text-white bg-success">
                                        <div class="card-body">
                                            <h6 class="card-title">Completed</h6>
                                            <h2>${data.summary.completed || 0}</h2>
                                        </div>
                                    </div>
                                </div>
                                <div class="col-md-3">
                                    <div class="card text-white bg-warning">
                                        <div class="card-body">
                                            <h6 class="card-title">In Progress</h6>
                                            <h2>${data.summary.inProgress || 0}</h2>
                                        </div>
                                    </div>
                                </div>
                                <div class="col-md-3">
                                    <div class="card text-white bg-danger">
                                        <div class="card-body">
                                            <h6 class="card-title">Overdue</h6>
                                            <h2>${data.summary.overdue || 0}</h2>
                                        </div>
                                    </div>
                                </div>
                            </div>
                            
                            ${data.details ? `
                                <h6>Details:</h6>
                                <div class="table-responsive">
                                    <table class="table table-striped">
                                        <thead>
                                            <tr>
                                                <th>Work Order</th>
                                                <th>Equipment</th>
                                                <th>Type</th>
                                                <th>Status</th>
                                                <th>Assigned To</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            ${data.details.map(item => `
                                                <tr>
                                                    <td>${item.workOrder || ''}</td>
                                                    <td>${item.equipment || ''}</td>
                                                    <td>${item.type || ''}</td>
                                                    <td><span class="badge bg-${getStatusColor(item.status)}">${item.status || ''}</span></td>
                                                    <td>${item.assignedTo || ''}</td>
                                                </tr>
                                            `).join('')}
                                        </tbody>
                                    </table>
                                </div>
                            ` : ''}
                        </div>
                    </div>
                `;
            }
        }
        
        function getStatusColor(status) {
            switch(status?.toLowerCase()) {
                case 'completed': return 'success';
                case 'in progress': return 'warning';
                case 'overdue': return 'danger';
                default: return 'secondary';
            }
        }
        
        function exportToPDF() {
            google.script.run
                .withSuccessHandler(url => {
                    window.open(url, '_blank');
                })
                .exportReportToPDF();
        }
        
        function exportToExcel() {
            google.script.run.exportReportToExcel();
        }
        
        function exportToCSV() {
            google.script.run.exportReportToCSV();
        }
        
        function showError(error) {
            alert('Error generating report: ' + error.message);
        }
    </script>
</body>
</html>"""
        }
    
    def generate_html(self) -> Data:
        """Generate HTML for the selected UI type"""
        ui_type = getattr(self, 'ui_type', 'maintenance_dashboard')
        
        templates = {
            "maintenance_dashboard": self._generate_maintenance_dashboard(),
            "equipment_form": self._generate_equipment_form(),
            "status_report": self._generate_status_report(),
            "admin_panel": self._generate_maintenance_dashboard()  # Placeholder
        }
        
        template = templates.get(ui_type, self._generate_maintenance_dashboard())
        self.generated_components = template
        
        return Data(
            value={
                "html": template["html"],
                "ui_type": ui_type,
                "timestamp": datetime.now().isoformat()
            },
            text=f"✅ Generated HTML for {ui_type.replace('_', ' ')}",
            metadata={"success": True, "tool": True}
        )
    
    def generate_full_package(self) -> Data:
        """Generate complete UI package with HTML, CSS, and JS"""
        if not self.generated_components:
            self.generate_html()
        
        ui_type = getattr(self, 'ui_type', 'maintenance_dashboard')
        
        return Data(
            value={
                "html": self.generated_components.get("html", ""),
                "css": self.generated_components.get("css", ""),
                "javascript": self.generated_components.get("javascript", ""),
                "ui_type": ui_type,
                "file_name": self._get_file_name(ui_type),
                "instructions": self._get_instructions(ui_type)
            },
            text=f"✅ Complete UI package for {ui_type.replace('_', ' ')}\n• HTML: {len(self.generated_components.get('html', ''))} chars\n• CSS: {len(self.generated_components.get('css', ''))} chars\n• JS: {len(self.generated_components.get('javascript', ''))} chars",
            metadata={"success": True, "tool": True}
        )
    
    def _get_file_name(self, ui_type: str) -> str:
        """Get appropriate file name for UI type"""
        names = {
            "maintenance_dashboard": "Dashboard",
            "equipment_form": "EquipmentForm",
            "status_report": "StatusReport",
            "admin_panel": "AdminPanel"
        }
        return names.get(ui_type, "Index")
    
    def _get_instructions(self, ui_type: str) -> str:
        """Get deployment instructions for the UI"""
        instructions = {
            "maintenance_dashboard": "Add to your AppScript project as 'Dashboard.html'. Call it from doGet() function.",
            "equipment_form": "Add as 'EquipmentForm.html'. Use for maintenance request submissions.",
            "status_report": "Add as 'StatusReport.html'. Use for reporting and analytics.",
            "admin_panel": "Add as 'AdminPanel.html'. Use for administrative functions."
        }
        return instructions.get(ui_type, "Add to your AppScript project as an HTML file.")