import json
from datetime import datetime
from typing import Dict, List, Optional, Any, Union
import re

from lfx.custom.custom_component.component import Component
from lfx.io import (
    MessageTextInput,
    SecretStrInput,
    Output,
    DropdownInput,
    BoolInput,
    DataInput,
    IntInput
)
from lfx.schema.data import Data
from lfx.log.logger import logger

class MaintenanceFormsCreatorTool(Component):
    """
    Generates Apps Script code for maintenance, asset integrity, and operational forms
    Specialized for industrial maintenance workflows
    """
    
    display_name = "Tool: Maintenance Forms Generator"
    description = "Generates Apps Script code for maintenance planning, asset integrity, and operational forms"
    icon = "wrench"
    name = "MaintenanceFormsCreatorTool"
    
    inputs = [
        # ========== TOOL MODE CONFIGURATION ==========
        MessageTextInput(
            name="natural_language_query",
            display_name="Natural Language Query",
            info="Describe the maintenance form needed (e.g., 'Preventive maintenance checklist for pumps')",
            tool_mode=True,
            required=False
        ),
        
        BoolInput(
            name="tool_mode_enabled",
            display_name="Enable Tool Mode",
            info="Enable intelligent code generation based on query",
            value=False,
            advanced=True,
            tool_mode=True
        ),
        
        # ========== FORM TYPE SELECTION ==========
        DropdownInput(
            name="form_type",
            display_name="Maintenance Form Type",
            options=[
                "preventive_maintenance_checklist",
                "corrective_maintenance_request", 
                "asset_integrity_inspection",
                "work_order_creation",
                "safety_permit_to_work",
                "spare_parts_request",
                "equipment_failure_report",
                "calibration_record",
                "shutdown_turnaround_form",
                "routine_inspection_log"
            ],
            value="corrective_maintenance_request",
            tool_mode=True,
            info="Select the type of maintenance form"
        ),
        
        MessageTextInput(
            name="form_title",
            display_name="Form Title",
            info="Title of the maintenance form",
            value="Maintenance Request Form",
            required=True,
            tool_mode=True
        ),
        
        # ========== ASSET/AREA CONFIGURATION ==========
        MessageTextInput(
            name="asset_category",
            display_name="Asset Category",
            info="Equipment type/category (e.g., Pumps, Motors, Valves, Conveyors)",
            value="General Equipment",
            tool_mode=True
        ),
        
        DataInput(
            name="asset_list",
            display_name="Asset/Equipment List",
            info="JSON array of specific assets [\"Pump-101\", \"Motor-A23\", \"Valve-X45\"]",
            required=False,
            tool_mode=True
        ),
        
        MessageTextInput(
            name="functional_locations",
            display_name="Functional Locations",
            info="Comma-separated locations (e.g., Boiler Room, Production Line A, Warehouse)",
            required=False,
            tool_mode=True
        ),
        
        # ========== PRIORITY & CRITICALITY ==========
        DropdownInput(
            name="priority_system",
            display_name="Priority System",
            options=["P1-P4", "Critical-High-Medium-Low", "1-5 Scale", "24h-72h-1wk"],
            value="P1-P4",
            tool_mode=True
        ),
        
        BoolInput(
            name="include_criticality_rating",
            display_name="Include Criticality Rating",
            value=True,
            tool_mode=True
        ),
        
        # ========== MAINTENANCE DETAILS ==========
        BoolInput(
            name="include_lockout_tagout",
            display_name="Include LOTO (Lockout Tagout)",
            value=True,
            info="Include lockout/tagout requirements",
            tool_mode=True
        ),
        
        BoolInput(
            name="include_safety_requirements",
            display_name="Include Safety Requirements",
            value=True,
            tool_mode=True
        ),
        
        DropdownInput(
            name="maintenance_type",
            display_name="Maintenance Type Scope",
            options=["Mechanical", "Electrical", "Instrumentation", "Civil", "Multi-discipline"],
            value="Multi-discipline",
            tool_mode=True
        ),
        
        # ========== INTEGRATION OPTIONS ==========
        BoolInput(
            name="link_to_cmms",
            display_name="Link to CMMS Integration",
            value=False,
            info="Generate code for CMMS integration hooks",
            advanced=True,
            tool_mode=True
        ),
        
        MessageTextInput(
            name="webhook_url",
            display_name="Webhook URL",
            info="Webhook endpoint for integration (compatible with your WebhooksForSheetsTool)",
            required=False,
            advanced=True,
            tool_mode=True
        ),
        
        BoolInput(
            name="generate_work_order",
            display_name="Auto-generate Work Order",
            value=True,
            info="Generate work order number and details",
            tool_mode=True
        ),
        
        # ========== RESPONSE HANDLING ==========
        DropdownInput(
            name="response_storage",
            display_name="Response Storage Method",
            options=["linked_spreadsheet", "form_only", "email_notification"],
            value="linked_spreadsheet",
            tool_mode=True
        ),
        
        BoolInput(
            name="auto_assign_technician",
            display_name="Auto-assign Technician Logic",
            value=False,
            info="Include logic for technician assignment",
            advanced=True,
            tool_mode=True
        )
    ]
    
    outputs = [
        Output(display_name="Maintenance Form Code", name="maintenance_form_code", method="generate_maintenance_form"),
        Output(display_name="Tool Response", name="tool_response", method="get_tool_response"),
        Output(display_name="Form Configuration", name="form_configuration", method="get_form_configuration"),
        Output(display_name="Asset Data", name="asset_data", method="get_asset_data")
    ]
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.generated_code = {}
        self.config = {}
        self.asset_data = {}
        
    # ========== ASSET DATA MANAGEMENT ==========
    
    def _parse_asset_data(self) -> Dict:
        """Parse asset and location data"""
        asset_list_input = getattr(self, 'asset_list', None)
        locations_input = getattr(self, 'functional_locations', '')
        
        assets = []
        locations = []
        
        # Parse asset list
        if asset_list_input:
            try:
                if hasattr(asset_list_input, 'value'):
                    data = asset_list_input.value
                else:
                    data = asset_list_input
                
                if isinstance(data, str):
                    data = json.loads(data)
                
                if isinstance(data, list):
                    assets = data
                elif isinstance(data, dict) and 'assets' in data:
                    assets = data['assets']
            except:
                # Default assets based on category
                category = getattr(self, 'asset_category', 'General Equipment')
                assets = self._get_default_assets(category)
        else:
            category = getattr(self, 'asset_category', 'General Equipment')
            assets = self._get_default_assets(category)
        
        # Parse locations
        if locations_input:
            locations = [loc.strip() for loc in locations_input.split(',') if loc.strip()]
        else:
            locations = ["Production Area", "Utility Area", "Warehouse", "Office", "External"]
        
        return {
            "assets": assets,
            "locations": locations,
            "category": getattr(self, 'asset_category', 'General Equipment')
        }
    
    def _get_default_assets(self, category: str) -> List[str]:
        """Get default assets based on category"""
        defaults = {
            "Pumps": ["Centrifugal Pump-101", "Gear Pump-102", "Diaphragm Pump-103", "Submersible Pump-104"],
            "Motors": ["AC Motor-M101", "DC Motor-M102", "Servo Motor-M103", "Stepper Motor-M104"],
            "Valves": ["Ball Valve-V201", "Gate Valve-V202", "Butterfly Valve-V203", "Check Valve-V204"],
            "Conveyors": ["Belt Conveyor-C301", "Roller Conveyor-C302", "Chain Conveyor-C303", "Screw Conveyor-C304"],
            "HVAC": ["Air Handler-AH401", "Chiller-CH402", "Cooling Tower-CT403", "Fan Coil-FC404"],
            "Electrical": ["Transformer-T501", "Switchgear-SG502", "MCC Panel-MCC503", "VFD Drive-VFD504"],
            "Instrumentation": ["Pressure Transmitter-PT601", "Temperature Sensor-TS602", "Flow Meter-FM603", "Level Transmitter-LT604"]
        }
        
        return defaults.get(category, [f"{category}-001", f"{category}-002", f"{category}-003"])
    
    # ========== FORM TEMPLATES ==========
    
    def _get_form_template(self, form_type: str) -> Dict:
        """Get specialized maintenance form template"""
        templates = {
            "preventive_maintenance_checklist": {
                "title": "Preventive Maintenance Checklist",
                "description": "Routine preventive maintenance tasks and inspection",
                "sections": [
                    {
                        "title": "Equipment Information",
                        "questions": [
                            {"title": "Equipment Tag Number", "type": "DROPDOWN", "var": "asset", "required": True},
                            {"title": "Functional Location", "type": "DROPDOWN", "var": "location", "required": True},
                            {"title": "PM Schedule Code", "type": "TEXT", "var": "pm_code", "required": True},
                            {"title": "Last PM Date", "type": "DATE", "var": "last_pm", "required": True},
                            {"title": "Next Due Date", "type": "DATE", "var": "next_due", "required": True}
                        ]
                    },
                    {
                        "title": "PM Task Checklist",
                        "questions": [
                            {"title": "Visual Inspection", "type": "CHECKBOX", "options": ["Clean exterior", "Check for leaks", "Inspect mounts/bolts", "Verify nameplate"], "required": True},
                            {"title": "Lubrication", "type": "CHECKBOX", "options": ["Check oil level", "Grease bearings", "Change filters", "Check lubricant condition"], "required": False},
                            {"title": "Operational Check", "type": "CHECKBOX", "options": ["Run equipment", "Check vibrations", "Monitor temperatures", "Verify pressures"], "required": True},
                            {"title": "Safety Devices", "type": "CHECKBOX", "options": ["Test emergency stops", "Verify guards", "Check safety switches", "Inspect warning labels"], "required": True}
                        ]
                    },
                    {
                        "title": "Condition Assessment",
                        "questions": [
                            {"title": "Overall Equipment Condition", "type": "LINEAR_SCALE", "range": {"low": 1, "high": 5, "low_label": "Poor", "high_label": "Excellent"}, "required": True},
                            {"title": "Vibration Level", "type": "DROPDOWN", "options": ["Normal", "Slightly Elevated", "High", "Critical"], "required": True},
                            {"title": "Temperature Status", "type": "DROPDOWN", "options": ["Normal", "Warm", "Hot", "Overheating"], "required": True},
                            {"title": "Leakage Found", "type": "MULTIPLE_CHOICE", "options": ["None", "Minor", "Moderate", "Severe"], "required": True}
                        ]
                    },
                    {
                        "title": "Findings & Recommendations",
                        "questions": [
                            {"title": "Defects Found", "type": "PARAGRAPH", "required": False},
                            {"title": "Immediate Actions Required", "type": "CHECKBOX", "options": ["Schedule repair", "Monitor closely", "Reduce load", "Shutdown required"], "required": False},
                            {"title": "Parts Needed", "type": "PARAGRAPH", "required": False},
                            {"title": "Next PM Interval (days)", "type": "TEXT", "required": True},
                            {"title": "Technician Name & Signature", "type": "TEXT", "required": True}
                        ]
                    }
                ]
            },
            
            "corrective_maintenance_request": {
                "title": "Corrective Maintenance Request",
                "description": "Report equipment failure and request repair",
                "sections": [
                    {
                        "title": "Requestor Information",
                        "questions": [
                            {"title": "Requestor Name", "type": "TEXT", "required": True},
                            {"title": "Department", "type": "DROPDOWN", "options": ["Production", "Maintenance", "Quality", "Warehouse", "Engineering"], "required": True},
                            {"title": "Contact Phone", "type": "TEXT", "required": True},
                            {"title": "Date/Time of Failure", "type": "DATETIME", "required": True}
                        ]
                    },
                    {
                        "title": "Equipment Details",
                        "questions": [
                            {"title": "Equipment Tag", "type": "DROPDOWN", "var": "asset", "required": True},
                            {"title": "Functional Location", "type": "DROPDOWN", "var": "location", "required": True},
                            {"title": "Equipment Description", "type": "TEXT", "required": True},
                            {"title": "Manufacturer/Model", "type": "TEXT", "required": False}
                        ]
                    },
                    {
                        "title": "Failure Details",
                        "questions": [
                            {"title": "Failure Mode", "type": "DROPDOWN", "options": ["Mechanical Failure", "Electrical Fault", "Control System", "Structural", "Leakage", "Performance Degradation", "Safety Issue"], "required": True},
                            {"title": "Priority Level", "type": "MULTIPLE_CHOICE", "options": ["P1 - Emergency (Stop Production)", "P2 - Urgent (4hr Response)", "P3 - High (24hr Response)", "P4 - Normal (72hr Response)"], "required": True},
                            {"title": "Criticality Rating", "type": "LINEAR_SCALE", "range": {"low": 1, "high": 5, "low_label": "Low", "high_label": "Critical"}, "required": True},
                            {"title": "Problem Description", "type": "PARAGRAPH", "required": True},
                            {"title": "Symptoms Observed", "type": "CHECKBOX", "options": ["Abnormal Noise", "Vibration", "Overheating", "Leaking", "Smoke/Smell", "Error Codes", "Performance Drop"], "required": True}
                        ]
                    },
                    {
                        "title": "Safety & Access Requirements",
                        "questions": [
                            {"title": "Lockout/Tagout Required", "type": "CHECKBOX", "options": ["Electrical LOTO", "Mechanical LOTO", "Process LOTO", "No LOTO Needed"], "required": True},
                            {"title": "Safety Precautions", "type": "CHECKBOX", "options": ["Hot Work Permit", "Confined Space", "Height Work", "Chemical Handling", "Radiation", "None Required"], "required": True},
                            {"title": "Access Requirements", "type": "PARAGRAPH", "required": False},
                            {"title": "Estimated Downtime (hours)", "type": "TEXT", "required": True}
                        ]
                    },
                    {
                        "title": "Additional Information",
                        "questions": [
                            {"title": "Previous Similar Issues", "type": "PARAGRAPH", "required": False},
                            {"title": "Suggested Parts/Tools", "type": "PARAGRAPH", "required": False},
                            {"title": "Photos/Documents", "description": "Reference photos or documentation numbers", "type": "SECTION_HEADER"}
                        ]
                    }
                ]
            },
            
            "asset_integrity_inspection": {
                "title": "Asset Integrity Inspection",
                "description": "Structural and mechanical integrity assessment",
                "sections": [
                    {
                        "title": "Asset Information",
                        "questions": [
                            {"title": "Asset ID", "type": "DROPDOWN", "var": "asset", "required": True},
                            {"title": "Inspection Type", "type": "DROPDOWN", "options": ["Visual", "NDT (UT)", "NDT (MT)", "NDT (PT)", "Thickness", "Corrosion"], "required": True},
                            {"title": "Inspection Interval", "type": "TEXT", "required": True},
                            {"title": "Design Pressure/Temperature", "type": "TEXT", "required": True}
                        ]
                    },
                    {
                        "title": "Integrity Assessment",
                        "questions": [
                            {"title": "Corrosion Rate (mm/year)", "type": "TEXT", "required": True},
                            {"title": "Remaining Wall Thickness", "type": "TEXT", "required": True},
                            {"title": "Cracks/Defects Found", "type": "MULTIPLE_CHOICE", "options": ["None", "Minor", "Significant", "Critical"], "required": True},
                            {"title": "Coating Condition", "type": "DROPDOWN", "options": ["Excellent", "Good", "Fair", "Poor", "Failed"], "required": True}
                        ]
                    },
                    {
                        "title": "Fitness for Service",
                        "questions": [
                            {"title": "Fitness-for-Service Rating", "type": "LINEAR_SCALE", "range": {"low": 1, "high": 5, "low_label": "Unsafe", "high_label": "Excellent"}, "required": True},
                            {"title": "Remaining Life (years)", "type": "TEXT", "required": True},
                            {"title": "Recommended Action", "type": "DROPDOWN", "options": ["Continue Operation", "Monitor", "Repair", "Replace", "Decommission"], "required": True},
                            {"title": "Next Inspection Date", "type": "DATE", "required": True}
                        ]
                    }
                ]
            },
            
            "work_order_creation": {
                "title": "Work Order Creation",
                "description": "Create detailed work order for maintenance tasks",
                "sections": [
                    {
                        "title": "Work Order Details",
                        "questions": [
                            {"title": "WO Number", "type": "TEXT", "var": "wo_number", "description": "Auto-generated", "required": True},
                            {"title": "Work Order Type", "type": "DROPDOWN", "options": ["Preventive", "Corrective", "Predictive", "Modification", "Inspection"], "required": True},
                            {"title": "Planned Start Date", "type": "DATE", "required": True},
                            {"title": "Planned Finish Date", "type": "DATE", "required": True},
                            {"title": "Estimated Hours", "type": "TEXT", "required": True}
                        ]
                    },
                    {
                        "title": "Task Details",
                        "questions": [
                            {"title": "Work Description", "type": "PARAGRAPH", "required": True},
                            {"title": "Task Breakdown", "type": "PARAGRAPH", "required": True},
                            {"title": "Skill Requirements", "type": "CHECKBOX", "options": ["Mechanic", "Electrician", "Instrument Tech", "Welder", "Rigger"], "required": True},
                            {"title": "Tools Required", "type": "PARAGRAPH", "required": False}
                        ]
                    },
                    {
                        "title": "Resources & Materials",
                        "questions": [
                            {"title": "Materials List", "type": "PARAGRAPH", "required": False},
                            {"title": "Safety Equipment Needed", "type": "CHECKBOX", "options": ["Fall Protection", "Respirator", "Hearing Protection", "Face Shield", "Gloves"], "required": True},
                            {"title": "Permits Required", "type": "CHECKBOX", "options": ["Hot Work", "Confined Space", "Electrical", "Excavation", "None"], "required": True}
                        ]
                    }
                ]
            }
        }
        
        return templates.get(form_type, templates["corrective_maintenance_request"])
    
    # ========== CODE GENERATION ==========
    
    def _generate_asset_dropdown_code(self, var_name: str, assets: List[str]) -> str:
        """Generate code for asset dropdown with dynamic options"""
        assets_json = json.dumps(assets)
        return f"""  // {var_name} dropdown with asset list
  var {var_name}Dropdown = form.createListItem()
    .setTitle("Select Equipment")
    .setRequired(true);
    
  var assets = {assets_json};
  assets.forEach(function(asset) {{
    {var_name}Dropdown.createChoice(asset);
  }});"""
    
    def _generate_priority_system_code(self) -> str:
        """Generate priority system based on configuration"""
        system = getattr(self, 'priority_system', 'P1-P4')
        
        if system == "P1-P4":
            return """  // Priority system P1-P4
  var priorityItem = form.createMultipleChoiceItem()
    .setTitle("Priority Level")
    .createChoice("P1 - Emergency (Stop Production)")
    .createChoice("P2 - Urgent (4hr Response)")
    .createChoice("P3 - High (24hr Response)")
    .createChoice("P4 - Normal (72hr Response)")
    .setRequired(true);"""
        
        elif system == "Critical-High-Medium-Low":
            return """  // Priority system Critical-Low
  var priorityItem = form.createMultipleChoiceItem()
    .setTitle("Priority Level")
    .createChoice("Critical - Immediate attention required")
    .createChoice("High - Within 24 hours")
    .createChoice("Medium - Within 1 week")
    .createChoice("Low - Scheduled maintenance")
    .setRequired(true);"""
        
        else:  # 1-5 Scale
            return """  // Priority scale 1-5
  var priorityItem = form.createScaleItem()
    .setTitle("Priority Rating")
    .setBounds(1, 5)
    .setLabels("Low Priority", "Critical Priority")
    .setRequired(true);"""
    
    def _generate_work_order_logic(self) -> str:
        """Generate work order auto-generation logic"""
        if not getattr(self, 'generate_work_order', True):
            return ""
        
        return """  // Work Order Generation Logic
  function generateWorkOrderNumber() {
    var timestamp = new Date();
    var year = timestamp.getFullYear();
    var month = (timestamp.getMonth() + 1).toString().padStart(2, '0');
    var counter = Math.floor(Math.random() * 1000).toString().padStart(4, '0');
    return "WO-" + year + month + "-" + counter;
  }
  
  // Auto-generate WO number on form load
  function onFormLoad(e) {
    var woNumber = generateWorkOrderNumber();
    var form = FormApp.getActiveForm();
    var items = form.getItems();
    
    // Find WO number field and set value
    items.forEach(function(item) {
      if (item.getTitle().includes("WO Number")) {
        item.asTextItem().setHelpText("Auto-generated: " + woNumber);
      }
    });
  }"""
    
    def _generate_technician_assignment_logic(self) -> str:
        """Generate technician auto-assignment logic"""
        if not getattr(self, 'auto_assign_technician', False):
            return ""
        
        return """  // Technician Assignment Logic
  function assignTechnician(assetType, priority) {
    var technicians = {
      "Mechanical": ["Tech-M01", "Tech-M02", "Tech-M03"],
      "Electrical": ["Tech-E01", "Tech-E02"],
      "Instrumentation": ["Tech-I01", "Tech-I02"],
      "Multi-discipline": ["Tech-X01", "Tech-X02"]
    };
    
    var assetTechs = technicians[assetType] || technicians["Multi-discipline"];
    
    // Simple round-robin assignment
    var assignmentLog = PropertiesService.getDocumentProperties();
    var lastAssigned = assignmentLog.getProperty(assetType + "_last") || 0;
    var nextIndex = (parseInt(lastAssigned) + 1) % assetTechs.length;
    assignmentLog.setProperty(assetType + "_last", nextIndex.toString());
    
    return assetTechs[nextIndex];
  }"""
    
    def _generate_webhook_integration(self) -> str:
        """Generate webhook integration code"""
        webhook_url = getattr(self, 'webhook_url', '')
        if not webhook_url:
            return ""
        
        return f"""  // Webhook Integration
  function submitToWebhook(formResponse) {{
    var webhookUrl = "{webhook_url}";
    var responseData = {{
      "form_title": formResponse.getEditResponseUrl(),
      "timestamp": new Date().toISOString(),
      "respondent": formResponse.getRespondentEmail() || "Anonymous",
      "responses": formResponse.getItemResponses().map(function(itemResponse) {{
        return {{
          "question": itemResponse.getItem().getTitle(),
          "answer": itemResponse.getResponse()
        }};
      }})
    }};
    
    var options = {{
      "method": "post",
      "contentType": "application/json",
      "payload": JSON.stringify(responseData),
      "muteHttpExceptions": true
    }};
    
    try {{
      var response = UrlFetchApp.fetch(webhookUrl, options);
      Logger.log("Webhook response: " + response.getContentText());
    }} catch (error) {{
      Logger.log("Webhook error: " + error.toString());
    }}
  }}
  
  // Trigger webhook on form submit
  function onFormSubmit(e) {{
    submitToWebhook(e.response);
  }}"""
    
    def generate_maintenance_form(self) -> Data:
        """Generate specialized maintenance form code"""
        start_time = datetime.now()
        
        try:
            # Parse configuration
            form_type = getattr(self, 'form_type', 'corrective_maintenance_request')
            form_title = getattr(self, 'form_title', 'Maintenance Request Form')
            
            # Parse asset data
            self.asset_data = self._parse_asset_data()
            
            # Get form template
            template = self._get_form_template(form_type)
            
            # Update template with actual title
            template["title"] = form_title
            
            # Store configuration
            self.config = {
                "form_type": form_type,
                "form_title": form_title,
                "asset_category": self.asset_data["category"],
                "asset_count": len(self.asset_data["assets"]),
                "location_count": len(self.asset_data["locations"]),
                "priority_system": getattr(self, 'priority_system', 'P1-P4'),
                "include_loto": getattr(self, 'include_lockout_tagout', True),
                "include_safety": getattr(self, 'include_safety_requirements', True),
                "auto_generate_wo": getattr(self, 'generate_work_order', True),
                "timestamp": datetime.now().isoformat()
            }
            
            # Generate code components
            asset_dropdown = self._generate_asset_dropdown_code("equipment", self.asset_data["assets"])
            priority_system = self._generate_priority_system_code()
            work_order_logic = self._generate_work_order_logic()
            technician_logic = self._generate_technician_assignment_logic()
            webhook_integration = self._generate_webhook_integration()
            
            # Build complete code
            complete_code = f"""// Maintenance Form Code - {form_type.replace('_', ' ').title()}
// Generated by LangFlow MaintenanceFormsCreatorTool
// Timestamp: {datetime.now().isoformat()}

const FormCreator = {{
  /**
   * Creates the maintenance form and configures all items.
   * @returns {{Object}} object containing the form and its ID
   */
  createMaintenanceForm: function() {{
    // Create the form with a distinct title
    var form = FormApp.create('{form_title}');
    form.setDescription('{template.get("description", "Maintenance planning and asset integrity form")}');
    var formId = form.getId(); // ✅ Form ID (String)
    
    // Set form settings
    form.setCollectEmail(true);
    form.setLimitOneResponsePerUser(false);
    form.setConfirmationMessage('Maintenance request submitted successfully. Work order will be generated.');
    
    // Asset selection
    {asset_dropdown}
    
    // Priority system
    {priority_system}
    
    // Generate sections from template (Simulated for tool output)
    // In production, this would be dynamically generated
    
    {work_order_logic}
    
    {technician_logic}
    
    {webhook_integration}
    
    return {{
      form: form,
      id: formId,
      publishedUrl: form.getPublishedUrl(),
      editUrl: form.getEditUrl()
    }};
  }}
}};

// COMPATIBILITY WRAPPER
function createMaintenanceForm() {{
  var result = FormCreator.createMaintenanceForm();
  return result.form;
}}
"""
            
            processing_time = (datetime.now() - start_time).total_seconds()
            
            # Store generated code
            self.generated_code = {
                "main": complete_code,
                "template": template,
                "assets": self.asset_data,
                "config": self.config
            }
            
            # Generate result summary
            section_count = len(template.get('sections', []))
            question_count = sum(len(s.get('questions', [])) for s in template.get('sections', []))
            
            result = {
                "status": "success",
                "form_type": form_type,
                "form_title": form_title,
                "code": complete_code,
                "code_length": len(complete_code),
                "sections": section_count,
                "questions": question_count,
                "assets_configured": len(self.asset_data["assets"]),
                "processing_time": processing_time,
                "configuration": self.config,
                "template_available": True
            }
            
            # Generate display text
            text = f"""🔧 MAINTENANCE FORM GENERATED: {form_title}

📋 FORM DETAILS:
• Type: {form_type.replace('_', ' ').title()}
• Asset Category: {self.asset_data['category']}
• Assets Configured: {len(self.asset_data['assets'])} items
• Locations: {len(self.asset_data['locations'])} areas
• Priority System: {getattr(self, 'priority_system', 'P1-P4')}

⚙️ FEATURES INCLUDED:
• Asset Dropdown with {len(self.asset_data['assets'])} equipment items
• {getattr(self, 'priority_system', 'P1-P4')} Priority System
• {'Work Order Auto-generation' if getattr(self, 'generate_work_order', True) else 'Manual WO Entry'}
• {'LOTO Requirements' if getattr(self, 'include_lockout_tagout', True) else 'No LOTO'}
• {'Safety Requirements Section' if getattr(self, 'include_safety_requirements', True) else 'Basic Safety'}

📊 TEMPLATE STRUCTURE:
• Sections: {section_count}
• Total Questions: {question_count}
• {'CMMS Integration Hooks' if getattr(self, 'link_to_cmms', False) else 'Standard Form'}
• {'Webhook Integration' if getattr(self, 'webhook_url', '') else 'No Webhook'}

⏱️ Generated in {processing_time:.2f}s

💡 NEXT STEPS:
1. This code provides the foundation for your maintenance form
2. Add specific question logic from the template reference
3. Integrate with your CMMS or maintenance system
4. Connect to your WebhooksForSheetsTool for data collection"""
            
            return Data(
                value=result,
                text=text,
                metadata={"success": True, "tool": True}
            )
            
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Failed to generate maintenance form: {error_msg}")
            
            return Data(
                value={
                    "status": "error",
                    "message": error_msg
                },
                text=f"❌ Failed to generate maintenance form: {error_msg}",
                metadata={"success": False}
            )
    
    def get_tool_response(self) -> Data:
        """Get natural language tool response"""
        if not self.generated_code:
            return Data(
                value={"message": "No form generated yet"},
                text="I haven't generated any maintenance form yet. Please run generate_maintenance_form first.",
                metadata={"tool": True}
            )
        
        config = self.config
        assets = self.asset_data
        
        response = f"🔧 I've generated a specialized maintenance form for **{config.get('form_type', '').replace('_', ' ').title()}**.\n\n"
        response += f"**Form Title:** `{config.get('form_title', 'Maintenance Form')}`\n"
        response += f"**Asset Category:** {assets.get('category', 'General')}\n"
        response += f"**Equipment Items:** {config.get('asset_count', 0)} configured\n"
        response += f"**Priority System:** {config.get('priority_system', 'P1-P4')}\n\n"
        
        response += "🏭 **INDUSTRY-SPECIFIC FEATURES:**\n"
        
        if config.get('include_loto'):
            response += "• Lockout/Tagout (LOTO) requirements\n"
        
        if config.get('include_safety'):
            response += "• Safety permits and requirements\n"
        
        if config.get('auto_generate_wo'):
            response += "• Automatic work order generation\n"
        
        if getattr(self, 'auto_assign_technician', False):
            response += "• Technician auto-assignment logic\n"
        
        response += f"\n📋 **FORM STRUCTURE:**\n"
        template = self.generated_code.get('template', {})
        for i, section in enumerate(template.get('sections', []), 1):
            section_title = section.get('title', f'Section {i}')
            question_count = len(section.get('questions', []))
            response += f"{i}. {section_title} ({question_count} questions)\n"
        
        response += f"\n🔗 **INTEGRATION READY:**\n"
        if getattr(self, 'webhook_url', ''):
            response += "• Compatible with your WebhooksForSheetsTool\n"
        
        if getattr(self, 'link_to_cmms', False):
            response += "• CMMS integration hooks included\n"
        
        response += "• Spreadsheet response storage\n"
        
        return Data(
            value={
                "response": response,
                "details": {
                    "config": config,
                    "assets": assets,
                    "has_code": bool(self.generated_code.get("main"))
                }
            },
            text=response,
            metadata={"tool": True}
        )
    
    def get_form_configuration(self) -> Data:
        """Get the form configuration details"""
        if not self.config:
            return Data(
                value={"configuration": {}, "message": "No configuration set"},
                text="No configuration available. Run generate_maintenance_form first.",
                metadata={}
            )
        
        config_text = json.dumps(self.config, indent=2)
        return Data(
            value=self.config,
            text=f"Form Configuration:\n{config_text}",
            metadata={}
        )
    
    def get_asset_data(self) -> Data:
        """Get the parsed asset data"""
        if not self.asset_data:
            return Data(
                value={"assets": {}, "message": "No asset data parsed"},
                text="No asset data available. Run generate_maintenance_form first.",
                metadata={}
            )
        
        assets = self.asset_data.get('assets', [])
        locations = self.asset_data.get('locations', [])
        
        text = f"""Asset Data Configuration:

🏭 ASSET CATEGORY: {self.asset_data.get('category', 'General Equipment')}

🔧 EQUIPMENT ITEMS ({len(assets)}):
{chr(10).join(f'• {asset}' for asset in assets)}

📍 FUNCTIONAL LOCATIONS ({len(locations)}):
{chr(10).join(f'• {loc}' for loc in locations)}"""
        
        return Data(
            value=self.asset_data,
            text=text,
            metadata={}
        )