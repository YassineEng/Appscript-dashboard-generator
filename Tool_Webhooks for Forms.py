import json
from datetime import datetime
from typing import Dict, Any, Optional
import re

from lfx.custom.custom_component.component import Component
from lfx.io import (
    MessageTextInput,
    SecretStrInput,
    Output,
    DropdownInput,
    BoolInput,
    IntInput,
    DataInput
)
from lfx.schema.data import Data
from lfx.log.logger import logger

class WebhooksForFormsTool(Component):
    """
    Installs webhook handlers into Google Forms to process and route submissions
    Integrates forms with sheets, notifications, and external systems
    """
    
    display_name = "Tool: Webhooks for Forms"
    description = "Adds webhook processing to Google Forms to handle submissions with real-time routing"
    icon = "form-input"
    name = "WebhooksForFormsTool"
    
    inputs = [
        # Tool mode query
        MessageTextInput(
            name="natural_language_query",
            display_name="Natural Language Query",
            info="Describe what you need (e.g., 'Add webhook processing to my maintenance form')",
            tool_mode=True,
            required=False
        ),
        
        # Target configuration
        MessageTextInput(
            name="form_id",
            display_name="Google Form ID",
            info="The ID of the form to add webhooks to",
            required=True,
            tool_mode=True
        ),
        
        MessageTextInput(
            name="linked_spreadsheet_id",
            display_name="Linked Spreadsheet ID",
            info="Spreadsheet where form responses are collected (optional)",
            required=False,
            tool_mode=True
        ),
        
        # Processing configuration
        DropdownInput(
            name="processing_type",
            display_name="Processing Type",
            options=["webhook_only", "webhook_and_sheet", "conditional_routing", "full_workflow"],
            value="webhook_and_sheet",
            info="How to process form submissions",
            tool_mode=True
        ),
        
        DataInput(
            name="field_mappings",
            display_name="Field Mappings JSON",
            info='JSON mapping form fields to destinations: {"field1": "sheet_column_A", "field2": "webhook_field_name"}',
            required=False,
            tool_mode=True
        ),
        
        BoolInput(
            name="validate_responses",
            display_name="Validate Responses",
            value=True,
            info="Validate form responses before processing",
            tool_mode=True
        ),
        
        BoolInput(
            name="send_email_notifications",
            display_name="Send Email Notifications",
            value=True,
            info="Send email notifications for form submissions",
            tool_mode=True
        ),
        
        MessageTextInput(
            name="notification_emails",
            display_name="Notification Emails",
            info="Comma-separated emails for notifications",
            required=False,
            tool_mode=True
        ),
        
        # Webhook configuration
        DropdownInput(
            name="webhook_trigger",
            display_name="Webhook Trigger",
            options=["on_form_submit", "on_validation_pass", "on_critical_issue"],
            value="on_form_submit",
            info="When to trigger webhooks",
            tool_mode=True
        ),
        
        BoolInput(
            name="format_for_eventbus",
            display_name="Format for EventBus",
            value=True,
            info="Format responses for EventBus Contract v1.0",
            tool_mode=True
        ),
        
        IntInput(
            name="retry_attempts",
            display_name="Webhook Retry Attempts",
            value=3,
            info="Number of retry attempts for failed webhooks",
            advanced=True,
            tool_mode=True
        ),
        
        # Access configuration
        DropdownInput(
            name="web_app_access",
            display_name="Web App Access",
            options=["ANYONE_ANONYMOUS", "ANYONE", "DOMAIN", "MYSELF"],
            value="ANYONE_ANONYMOUS",
            info="Who can access the form webhook",
            tool_mode=True
        ),
        
        # Credentials
        SecretStrInput(
            name="oauth_client_id",
            display_name="OAuth Client ID",
            required=True
        ),
        
        SecretStrInput(
            name="oauth_client_secret",
            display_name="OAuth Client Secret",
            required=True
        ),
        
        SecretStrInput(
            name="oauth_refresh_token",
            display_name="Refresh Token",
            required=True
        ),
        
        # Tool mode toggle
        BoolInput(
            name="tool_mode_enabled",
            display_name="Enable Tool Mode",
            value=False,
            advanced=True,
            tool_mode=True
        )
    ]
    
    outputs = [
        Output(display_name="Installation Result", name="installation_result", method="install_form_webhooks"),
        Output(display_name="Webhook Endpoint", name="webhook_endpoint", method="get_webhook_endpoint"),
        Output(display_name="Tool Response", name="tool_response", method="get_tool_response"),
        Output(display_name="Form Integration Code", name="form_integration_code", method="get_integration_code")
    ]
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.installation_data = None
        self.config = {}
        self.generated_files = {}
        
    # ========== FILE GENERATION METHODS ==========
    
    def _generate_form_webhook_gs(self) -> str:
        """Generate the FormWebhook.gs file"""
        format_eventbus = getattr(self, 'format_for_eventbus', True)
        processing_type = getattr(self, 'processing_type', 'webhook_and_sheet')
        retry_attempts = getattr(self, 'retry_attempts', 3)
        validate_responses = getattr(self, 'validate_responses', True)
        send_emails = getattr(self, 'send_email_notifications', True)
        
        return f'''// Webhooks for Forms - Form Submission Handler
// Generated by LangFlow WebhooksForFormsTool
// Timestamp: {datetime.now().isoformat()}

const CONFIG = {{
  // Configuration
  FORMAT_FOR_EVENTBUS: {str(format_eventbus).lower()},
  PROCESSING_TYPE: "{processing_type}",
  RETRY_ATTEMPTS: {retry_attempts},
  VALIDATE_RESPONSES: {str(validate_responses).lower()},
  SEND_EMAIL_NOTIFICATIONS: {str(send_emails).lower()},
  
  // LANGFLOW CONFIG ZONE (Configured by ConfigScript)
  LANGFLOW_ENDPOINT: "CONFIGURE_ME",
  LANGFLOW_API_KEY: "CONFIGURE_ME"
}};

/**
 * Main form submission handler
 * Called automatically when form is submitted
 */
function onFormSubmit(e) {{
  Logger.log("Form submission received: " + JSON.stringify(e));
  
  try {{
    // 1. Extract and validate response
    const formResponse = extractFormResponse(e);
    
    if (CONFIG.VALIDATE_RESPONSES && !validateFormResponse(formResponse)) {{
      throw new Error("Form response validation failed");
    }}
    
    // 2. Process based on configuration
    let results = {{}};
    
    switch(CONFIG.PROCESSING_TYPE) {{
      case "webhook_only":
        results = processWebhookOnly(formResponse);
        break;
        
      case "webhook_and_sheet":
        results = processWebhookAndSheet(formResponse);
        break;
        
      case "conditional_routing":
        results = processConditionalRouting(formResponse);
        break;
        
      case "full_workflow":
        results = processFullWorkflow(formResponse);
        break;
        
      default:
        results = processWebhookAndSheet(formResponse);
    }}
    
    // 3. Send notifications if configured
    if (CONFIG.SEND_EMAIL_NOTIFICATIONS) {{
      sendEmailNotifications(formResponse, results);
    }}
    
    // 4. Log successful processing
    logProcessingResult(formResponse, results);
    
    return results;
    
  }} catch (error) {{
    Logger.log("Error processing form submission: " + error.toString());
    handleFormError(error, e);
    throw error;
  }}
}}

/**
 * Extract form response data from event
 */
function extractFormResponse(e) {{
  const {{ response, source, triggerUid }} = e;
  const form = FormApp.openById(source.getId());
  const formTitle = form.getTitle();
  
  // Get all item responses
  const itemResponses = response.getItemResponses();
  const responseData = {{}};
  
  itemResponses.forEach(itemResponse => {{
    const item = itemResponse.getItem();
    const title = item.getTitle();
    const answer = itemResponse.getResponse();
    const itemId = item.getId().toString();
    
    responseData[itemId] = {{
      question: title,
      answer: answer,
      type: item.getType().toString(),
      itemId: itemId
    }};
    
    // Also store by question title for easy access
    responseData[title] = answer;
  }});
  
  return {{
    formId: source.getId(),
    formTitle: formTitle,
    responseId: response.getId(),
    timestamp: response.getTimestamp(),
    respondentEmail: response.getRespondentEmail(),
    itemResponses: itemResponses,
    responseData: responseData,
    rawEvent: e
  }};
}}

/**
 * Validate form response
 */
function validateFormResponse(formResponse) {{
  // Basic validation - check required fields
  const requiredFields = ["formId", "responseId", "timestamp"];
  
  for (const field of requiredFields) {{
    if (!formResponse[field]) {{
      Logger.log("Missing required field: " + field);
      return false;
    }}
  }}
  
  // Check if there are actual responses
  if (!formResponse.itemResponses || formResponse.itemResponses.length === 0) {{
    Logger.log("No item responses found");
    return false;
  }}
  
  // Add custom validation logic here
  // Example: Check for equipment ID in maintenance forms
  if (formResponse.formTitle.toLowerCase().includes("maintenance")) {{
    if (!formResponse.responseData["Equipment ID"] && !formResponse.responseData["equipment"]) {{
      Logger.log("Maintenance form missing equipment identification");
      return false;
    }}
  }}
  
  return true;
}}

/**
 * Process: Webhook only (no sheet storage)
 */
function processWebhookOnly(formResponse) {{
  Logger.log("Processing webhook only for form: " + formResponse.formTitle);
  
  const webhookData = CONFIG.FORMAT_FOR_EVENTBUS 
    ? formatForEventBus(formResponse)
    : formatSimpleWebhook(formResponse);
  
  const webhookResult = sendToWebhook(webhookData);
  
  return {{
    processed: true,
    method: "webhook_only",
    webhookSent: webhookResult.success,
    timestamp: new Date().toISOString(),
    webhookResponse: webhookResult
  }};
}}

/**
 * Process: Webhook and sheet storage
 */
function processWebhookAndSheet(formResponse) {{
  Logger.log("Processing webhook and sheet for form: " + formResponse.formTitle);
  
  // 1. Store in linked spreadsheet
  const sheetResult = storeInSpreadsheet(formResponse);
  
  // 2. Send webhook
  const webhookData = CONFIG.FORMAT_FOR_EVENTBUS 
    ? formatForEventBus(formResponse)
    : formatSimpleWebhook(formResponse);
  
  const webhookResult = sendToWebhook(webhookData);
  
  return {{
    processed: true,
    method: "webhook_and_sheet",
    sheetStored: sheetResult.success,
    webhookSent: webhookResult.success,
    timestamp: new Date().toISOString(),
    sheetResponse: sheetResult,
    webhookResponse: webhookResult
  }};
}}

/**
 * Format for EventBus Contract v1.0
 */
function formatForEventBus(formResponse) {{
  return {{
    meta: {{
      event_id: Utilities.getUuid(),
      schema_version: "1.0",
      event_type: "form.onFormSubmit",
      source_system: "Google Forms",
      source_id: formResponse.formId,
      trigger_uid: formResponse.rawEvent.triggerUid,
      occurred_at: formResponse.timestamp.toISOString()
    }},
    auth: {{
      user_email: formResponse.respondentEmail
    }},
    payload: {{
      event_type: "form.onFormSubmit",
      form_id: formResponse.formId,
      form_title: formResponse.formTitle,
      form_url: `https://docs.google.com/forms/d/${{formResponse.formId}}/edit`,
      response_id: formResponse.responseId,
      respondent_email: formResponse.respondentEmail,
      responses: Object.values(formResponse.responseData).filter(item => typeof item === 'object'),
      timestamp: formResponse.timestamp.toISOString()
    }}
  }};
}}

/**
 * Format simple webhook payload
 */
function formatSimpleWebhook(formResponse) {{
  return {{
    form_id: formResponse.formId,
    form_title: formResponse.formTitle,
    response_id: formResponse.responseId,
    timestamp: formResponse.timestamp.toISOString(),
    respondent_email: formResponse.respondentEmail,
    responses: formResponse.responseData
  }};
}}

/**
 * Send data to webhook endpoint
 */
function sendToWebhook(data) {{
  if (!CONFIG.LANGFLOW_ENDPOINT || CONFIG.LANGFLOW_ENDPOINT === "CONFIGURE_ME") {{
    return {{ success: false, error: "Webhook endpoint not configured" }};
  }}
  
  const options = {{
    method: "POST",
    contentType: "application/json",
    headers: {{
      Authorization: "Bearer " + CONFIG.LANGFLOW_API_KEY,
      "User-Agent": "Google-Forms-Webhook/1.0"
    }},
    payload: JSON.stringify(data),
    muteHttpExceptions: true,
    followRedirects: true
  }};
  
  // Retry logic
  for (let attempt = 1; attempt <= CONFIG.RETRY_ATTEMPTS; attempt++) {{
    try {{
      Logger.log(`Webhook attempt ${{attempt}} of ${{CONFIG.RETRY_ATTEMPTS}}`);
      
      const response = UrlFetchApp.fetch(CONFIG.LANGFLOW_ENDPOINT, options);
      const responseCode = response.getResponseCode();
      const responseText = response.getContentText();
      
      if (responseCode >= 200 && responseCode < 300) {{
        Logger.log("Webhook sent successfully");
        return {{
          success: true,
          attempt: attempt,
          statusCode: responseCode,
          response: responseText,
          timestamp: new Date().toISOString()
        }};
      }} else {{
        Logger.log(`Webhook failed with status ${{responseCode}}: ${{responseText}}`);
        
        if (attempt < CONFIG.RETRY_ATTEMPTS) {{
          // Exponential backoff: 2^attempt seconds
          Utilities.sleep(Math.pow(2, attempt) * 1000);
        }}
      }}
    }} catch (error) {{
      Logger.log(`Webhook attempt ${{attempt}} failed: ${{error.toString()}}`);
      
      if (attempt < CONFIG.RETRY_ATTEMPTS) {{
        Utilities.sleep(Math.pow(2, attempt) * 1000);
      }} else {{
        return {{
          success: false,
          attempt: attempt,
          error: error.toString(),
          timestamp: new Date().toISOString()
        }};
      }}
    }}
  }}
  
  return {{
    success: false,
    error: "All retry attempts failed",
    attempts: CONFIG.RETRY_ATTEMPTS,
    timestamp: new Date().toISOString()
  }};
}}

/**
 * Store form response in linked spreadsheet
 */
function storeInSpreadsheet(formResponse) {{
  try {{
    const spreadsheetId = getLinkedSpreadsheetId();
    if (!spreadsheetId) {{
      return {{ success: false, error: "No linked spreadsheet configured" }};
    }}
    
    const spreadsheet = SpreadsheetApp.openById(spreadsheetId);
    let sheet = spreadsheet.getSheetByName("Form Responses");
    
    if (!sheet) {{
      sheet = spreadsheet.insertSheet("Form Responses");
      // Create headers
      const headers = [
        "Timestamp",
        "Form ID", 
        "Form Title",
        "Response ID",
        "Respondent Email"
      ];
      
      // Add question headers
      const itemResponses = formResponse.itemResponses;
      itemResponses.forEach(itemResponse => {{
        const item = itemResponse.getItem();
        headers.push(item.getTitle());
      }});
      
      headers.push("Processing Status", "Webhook Status", "Processed At");
      sheet.getRange(1, 1, 1, headers.length).setValues([headers]);
      sheet.setFrozenRows(1);
    }}
    
    // Prepare row data
    const rowData = [
      formResponse.timestamp,
      formResponse.formId,
      formResponse.formTitle,
      formResponse.responseId,
      formResponse.respondentEmail || "N/A"
    ];
    
    // Add response values in correct order
    const headers = sheet.getRange(1, 1, 1, sheet.getLastColumn()).getValues()[0];
    
    // For existing headers beyond the first 5, find matching responses
    for (let i = 5; i < headers.length - 3; i++) {{  // -3 for the status columns at the end
      const header = headers[i];
      const response = formResponse.responseData[header];
      rowData.push(response || "");
    }}
    
    // Add status columns
    rowData.push("PROCESSING", "PENDING", new Date().toISOString());
    
    // Append row
    sheet.appendRow(rowData);
    
    // Auto-resize columns
    sheet.autoResizeColumns(1, sheet.getLastColumn());
    
    return {{
      success: true,
      spreadsheetId: spreadsheetId,
      sheetName: sheet.getName(),
      rowAdded: sheet.getLastRow()
    }};
    
  }} catch (error) {{
    return {{
      success: false,
      error: error.toString()
    }};
  }}
}}

/**
 * Get linked spreadsheet ID
 */
function getLinkedSpreadsheetId() {{
  // First check script properties
  const scriptProperties = PropertiesService.getScriptProperties();
  const storedId = scriptProperties.getProperty("LINKED_SPREADSHEET_ID");
  
  if (storedId) return storedId;
  
  // Check if provided via configuration
  const configId = "{getattr(self, 'linked_spreadsheet_id', '')}";
  if (configId && configId !== "CONFIGURE_ME") {{
    // Store for future use
    scriptProperties.setProperty("LINKED_SPREADSHEET_ID", configId);
    return configId;
  }}
  
  return null;
}}

/**
 * Send email notifications
 */
function sendEmailNotifications(formResponse, processingResults) {{
  try {{
    const notificationEmails = getNotificationEmails();
    if (!notificationEmails || notificationEmails.length === 0) return;
    
    const subject = `Form Submitted: ${{formResponse.formTitle}}`;
    
    let body = `A new form has been submitted:\\n\\n`;
    body += `Form: ${{formResponse.formTitle}}\\n`;
    body += `Response ID: ${{formResponse.responseId}}\\n`;
    body += `Submitted: ${{formResponse.timestamp.toLocaleString()}}\\n`;
    body += `Respondent: ${{formResponse.respondentEmail || "Not provided"}}\\n\\n`;
    
    // Add response summary
    body += `Responses:\\n`;
    Object.entries(formResponse.responseData).forEach(([key, value]) => {{
      if (typeof value === 'object' && value !== null) {{
        body += `• ${{value.question}}: ${{value.answer}}\\n`;
      }}
    }});
    
    body += `\\nProcessing Results:\\n`;
    body += `• Method: ${{processingResults.method}}\\n`;
    body += `• Webhook: ${{processingResults.webhookSent ? "Sent" : "Failed"}}\\n`;
    
    if (processingResults.sheetStored !== undefined) {{
      body += `• Sheet Storage: ${{processingResults.sheetStored ? "Successful" : "Failed"}}\\n`;
    }}
    
    body += `• Timestamp: ${{new Date().toLocaleString()}}`;
    
    // Send to each notification email
    notificationEmails.forEach(email => {{
      MailApp.sendEmail({{
        to: email,
        subject: subject,
        body: body
      }});
      Logger.log(`Notification email sent to ${{email}}`);
    }});
    
  }} catch (error) {{
    Logger.log("Failed to send email notifications: " + error.toString());
  }}
}}

/**
 * Get notification emails from configuration
 */
function getNotificationEmails() {{
  const configEmails = "{getattr(self, 'notification_emails', '')}";
  if (!configEmails) return [];
  
  return configEmails.split(',').map(email => email.trim()).filter(email => email);
}}

/**
 * Log processing result
 */
function logProcessingResult(formResponse, results) {{
  Logger.log(JSON.stringify({{
    event: "FORM_PROCESSED",
    formId: formResponse.formId,
    responseId: formResponse.responseId,
    timestamp: new Date().toISOString(),
    results: results
  }}));
}}

/**
 * Handle form processing errors
 */
function handleFormError(error, originalEvent) {{
  const errorData = {{
    event: "FORM_PROCESSING_ERROR",
    error: error.toString(),
    originalEvent: originalEvent,
    timestamp: new Date().toISOString(),
    stackTrace: error.stack
  }};
  
  Logger.log(JSON.stringify(errorData));
  
  // Optionally send error notifications
  const notificationEmails = getNotificationEmails();
  if (notificationEmails.length > 0) {{
    try {{
      MailApp.sendEmail({{
        to: notificationEmails[0], // Send to first email only
        subject: "Form Processing Error",
        body: `Form processing failed:\\n\\nError: ${{error.toString()}}\\nTime: ${{new Date().toLocaleString()}}`
      }});
    }} catch (mailError) {{
      // Don't throw from error handler
      Logger.log("Failed to send error email: " + mailError.toString());
    }}
  }}
}}

/**
 * Manual trigger for testing
 */
function testFormWebhook() {{
  Logger.log("Testing form webhook configuration...");
  
  const testData = {{
    formId: "TEST_FORM_" + Utilities.getUuid(),
    formTitle: "Test Maintenance Form",
    responseId: "TEST_RESPONSE_" + Utilities.getUuid(),
    timestamp: new Date(),
    respondentEmail: Session.getActiveUser().getEmail(),
    responseData: {{
      "Equipment ID": {{ question: "Equipment ID", answer: "PUMP-101", type: "TEXT" }},
      "Issue Description": {{ question: "Issue Description", answer: "Test issue", type: "PARAGRAPH_TEXT" }},
      "Priority": {{ question: "Priority", answer: "P2 - High", type: "MULTIPLE_CHOICE" }}
    }}
  }};
  
  try {{
    const result = processWebhookAndSheet(testData);
    Logger.log("Test completed: " + JSON.stringify(result));
    return result;
  }} catch (error) {{
    Logger.log("Test failed: " + error.toString());
    return {{ success: false, error: error.toString() }};
  }}
}}

/**
 * Health check endpoint
 */
function healthCheck() {{
  return {{
    status: "OK",
    service: "Forms Webhook Processor",
    config: {{
      processingType: CONFIG.PROCESSING_TYPE,
      eventbusFormat: CONFIG.FORMAT_FOR_EVENTBUS,
      validateResponses: CONFIG.VALIDATE_RESPONSES,
      retryAttempts: CONFIG.RETRY_ATTEMPTS
    }},
    timestamp: new Date().toISOString(),
    version: "1.0.0"
  }};
}}
'''
    
    def _generate_form_config_gs(self) -> str:
        """Generate FormConfig.gs for form-specific configuration"""
        return '''// Form-specific configuration and helpers
// Generated by LangFlow WebhooksForFormsTool

const FORM_CONFIG = {
  // Field mappings for different form types
  MAINTENANCE_FORM: {
    fieldMappings: {
      // Map form field IDs to standardized names
      "equipment_id": "Equipment ID",
      "issue_description": "Issue Description", 
      "priority": "Priority",
      "technician": "Technician",
      "loto_required": "LOTO Required",
      "safety_observations": "Safety Observations"
    },
    
    // Priority mapping
    priorities: {
      "P1": "Emergency (4hr response)",
      "P2": "High (24hr response)", 
      "P3": "Medium (3 days)",
      "P4": "Low (1 week)"
    },
    
    // Equipment types
    equipmentTypes: [
      "Centrifugal Pump",
      "AC Motor", 
      "Ball Valve",
      "Conveyor Belt",
      "Refrigeration Unit",
      "Control Panel",
      "Other"
    ]
  },
  
  PM_CHECKLIST_FORM: {
    fieldMappings: {
      "equipment_id": "Equipment ID",
      "checklist_item": "Checklist Item",
      "status": "Status",
      "notes": "Notes",
      "technician": "Technician"
    }
  },
  
  SAFETY_FORM: {
    fieldMappings: {
      "hazard_type": "Hazard Type",
      "location": "Location",
      "severity": "Severity",
      "corrective_action": "Corrective Action",
      "reported_by": "Reported By"
    }
  }
};

/**
 * Detect form type based on title or questions
 */
function detectFormType(formTitle, formItems) {
  const titleLower = formTitle.toLowerCase();
  
  if (titleLower.includes("maintenance") || titleLower.includes("repair")) {
    return "MAINTENANCE_FORM";
  } else if (titleLower.includes("preventive") || titleLower.includes("pm") || titleLower.includes("checklist")) {
    return "PM_CHECKLIST_FORM";
  } else if (titleLower.includes("safety") || titleLower.includes("hazard") || titleLower.includes("incident")) {
    return "SAFETY_FORM";
  }
  
  // Check question content
  const questions = formItems.map(item => item.getTitle().toLowerCase()).join(" ");
  
  if (questions.includes("equipment") || questions.includes("machine")) {
    return "MAINTENANCE_FORM";
  } else if (questions.includes("check") || questions.includes("inspect")) {
    return "PM_CHECKLIST_FORM";
  } else if (questions.includes("safe") || questions.includes("hazard")) {
    return "SAFETY_FORM";
  }
  
  return "GENERIC_FORM";
}

/**
 * Get field mappings for form type
 */
function getFieldMappings(formType) {
  return FORM_CONFIG[formType]?.fieldMappings || {};
}

/**
 * Map form response to standardized format
 */
function mapFormResponse(formResponse, formType) {
  const mappings = getFieldMappings(formType);
  const standardized = {};
  
  // Map using field mappings
  Object.entries(formResponse.responseData).forEach(([key, value]) => {
    // Try to find mapping
    const mappedKey = Object.keys(mappings).find(mapKey => 
      key.toLowerCase().includes(mapKey.toLowerCase()) || 
      (typeof value === 'object' && value.question.toLowerCase().includes(mapKey.toLowerCase()))
    );
    
    if (mappedKey) {
      standardized[mappings[mappedKey]] = typeof value === 'object' ? value.answer : value;
    } else {
      // Use original key
      standardized[key] = typeof value === 'object' ? value.answer : value;
    }
  });
  
  // Add metadata
  standardized.form_type = formType;
  standardized.form_id = formResponse.formId;
  standardized.response_id = formResponse.responseId;
  standardized.timestamp = formResponse.timestamp.toISOString();
  standardized.respondent_email = formResponse.respondentEmail;
  
  return standardized;
}

/**
 * Validate maintenance form specific requirements
 */
function validateMaintenanceForm(formResponse) {
  const data = formResponse.responseData;
  const errors = [];
  
  // Check for equipment identification
  if (!data["Equipment ID"] && !data["equipment"]) {
    errors.push("Missing equipment identification");
  }
  
  // Check for issue description
  if (!data["Issue Description"] && !data["issue"]) {
    errors.push("Missing issue description");
  }
  
  // Check for priority if it's a maintenance form
  if (formResponse.formTitle.toLowerCase().includes("maintenance") && !data["Priority"]) {
    errors.push("Missing priority level");
  }
  
  return {
    valid: errors.length === 0,
    errors: errors
  };
}

/**
 * Get processing configuration for form type
 */
function getProcessingConfig(formType) {
  const baseConfig = {
    webhook: true,
    storeInSheet: true,
    sendEmail: true,
    validate: true
  };
  
  switch(formType) {
    case "MAINTENANCE_FORM":
      return {
        ...baseConfig,
        priorityRouting: true,
        notifySupervisor: true,
        createWorkOrder: true
      };
      
    case "PM_CHECKLIST_FORM":
      return {
        ...baseConfig,
        updateMaintenanceSchedule: true,
        notifyIfFailed: true
      };
      
    case "SAFETY_FORM":
      return {
        ...baseConfig,
        urgentNotification: true,
        requiresAcknowledgement: true
      };
      
    default:
      return baseConfig;
  }
}
'''
    
    def _generate_appsscript_json(self) -> str:
        """Generate the appsscript.json manifest"""
        access = getattr(self, 'web_app_access', 'ANYONE_ANONYMOUS')
        
        manifest = {
            "oauthScopes": [
                "https://www.googleapis.com/auth/forms",
                "https://www.googleapis.com/auth/spreadsheets",
                "https://www.googleapis.com/auth/script.external_request",
                "https://www.googleapis.com/auth/userinfo.email",
                "https://www.googleapis.com/auth/script.container.ui",
                "https://www.googleapis.com/auth/script.scriptapp"
            ],
            "exceptionLogging": "STACKDRIVER",
            "runtimeVersion": "V8",
            "timeZone": "America/New_York",
            "webapp": {
                "executeAs": "USER_DEPLOYING",
                "access": access
            },
            "triggers": [{
                "source": "forms",
                "event": "onFormSubmit"
            }]
        }
        
        return json.dumps(manifest, indent=2)
    
    def _generate_code_files_package(self) -> Dict[str, Any]:
        """Generate complete file package"""
        files = {
            "appsscript": {
                "type": "JSON",
                "content": self._generate_appsscript_json()
            },
            "FormWebhook": {
                "type": "SERVER_JS",
                "content": self._generate_form_webhook_gs()
            },
            "FormConfig": {
                "type": "SERVER_JS",
                "content": self._generate_form_config_gs()
            },
            "Utilities": {
                "type": "SERVER_JS",
                "content": "// Shared utilities for form processing\n// This file contains helper functions used by form webhooks"
            }
        }
        
        self.generated_files = files
        return files
    
    # ========== MAIN INSTALLATION METHOD ==========
    
    def install_form_webhooks(self) -> Data:
        """Main installation method"""
        start_time = datetime.now()
        
        form_id = getattr(self, 'form_id', '')
        
        if not form_id:
            return Data(
                value={"status": "error", "message": "Form ID is required"},
                text="❌ Form ID is required",
                metadata={"success": False}
            )
        
        try:
            # Store configuration
            self.config = {
                "form_id": form_id,
                "linked_spreadsheet_id": getattr(self, 'linked_spreadsheet_id', ''),
                "processing_type": getattr(self, 'processing_type', 'webhook_and_sheet'),
                "validate_responses": getattr(self, 'validate_responses', True),
                "send_email_notifications": getattr(self, 'send_email_notifications', True),
                "webhook_trigger": getattr(self, 'webhook_trigger', 'on_form_submit'),
                "format_for_eventbus": getattr(self, 'format_for_eventbus', True),
                "retry_attempts": getattr(self, 'retry_attempts', 3),
                "web_app_access": getattr(self, 'web_app_access', 'ANYONE_ANONYMOUS'),
                "timestamp": datetime.now().isoformat()
            }
            
            # Generate files
            files_package = self._generate_code_files_package()
            
            # Simulate deployment ID
            import hashlib
            deployment_sim_id = hashlib.md5(f"{form_id}{start_time.isoformat()}".encode()).hexdigest()[:10]
            
            processing_time = (datetime.now() - start_time).total_seconds()
            
            self.installation_data = {
                "status": "success",
                "form_id": form_id,
                "deployment_id": f"sim_{deployment_sim_id}",
                "webhook_endpoint": f"https://script.google.com/macros/s/{deployment_sim_id}/exec",
                "files_generated": list(files_package.keys()),
                "processing_type": self.config["processing_type"],
                "processing_time": processing_time,
                "configuration": self.config,
                "next_steps": [
                    "1. Form webhook application code has been generated",
                    "2. Use MultiFileInjector to inject these files",
                    "3. Use DeploymentManager to create web app deployment",
                    "4. Form submissions will automatically trigger webhooks"
                ]
            }
            
            result_text = f"""✅ Webhooks for Forms Application Generated Successfully!

📋 Configuration Summary:
• Target Form: {form_id}
• Processing Type: {self.config['processing_type'].replace('_', ' ')}
• EventBus Format: {'Yes' if self.config['format_for_eventbus'] else 'No'}
• Email Notifications: {'Enabled' if self.config['send_email_notifications'] else 'Disabled'}
• Validation: {'Enabled' if self.config['validate_responses'] else 'Disabled'}

📁 Files Generated: {', '.join(files_package.keys())}

⏱️ Generation Time: {processing_time:.2f}s

🚀 Next Steps:
This tool has prepared the form webhook application. To complete installation:
1. Use MultiFileInjector with these generated files
2. Use DeploymentManager to create the web app deployment
3. Form submissions will automatically trigger webhooks
4. Responses will be processed according to your configuration"""
            
            return Data(
                value=self.installation_data,
                text=result_text,
                metadata={"success": True, "tool": True}
            )
            
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Failed to generate form webhooks application: {error_msg}")
            
            return Data(
                value={
                    "status": "error",
                    "message": error_msg,
                    "form_id": form_id
                },
                text=f"❌ Failed to generate form webhooks application: {error_msg}",
                metadata={"success": False}
            )
    
    def get_webhook_endpoint(self) -> Data:
        """Get the webhook endpoint"""
        if not self.installation_data:
            return Data(
                value={"message": "No installation performed yet"},
                text="Run install_form_webhooks first to generate the application",
                metadata={}
            )
        
        url = self.installation_data.get("webhook_endpoint", "Not yet deployed")
        return Data(
            value={"webhook_endpoint": url},
            text=f"Form Webhook Endpoint (simulated): {url}",
            metadata={"simulated": True}
        )
    
    def get_tool_response(self) -> Data:
        """Get natural language tool response"""
        if not self.installation_data:
            return Data(
                value={"message": "No form webhooks application generated yet"},
                text="I haven't generated the form webhooks application yet. Please run install_form_webhooks first.",
                metadata={"tool": True}
            )
        
        data = self.installation_data
        
        if data['status'] == 'success':
            response = f"✅ I've generated the complete 'Webhooks for Forms' application for your Google Form.\n\n"
            response += f"**Target Form:** `{data['form_id']}`\n"
            response += f"**Processing Type:** {data['processing_type'].replace('_', ' ')}\n"
            response += f"**Files Prepared:** {', '.join(data['files_generated'])}\n\n"
            
            response += "📋 **The application is ready for deployment.**\n"
            response += "Once deployed, form submissions will:\n"
            response += "1. Automatically trigger webhooks to your LangFlow endpoint\n"
            response += "2. Store responses in the linked spreadsheet (if configured)\n"
            response += "3. Send email notifications (if enabled)\n"
            response += "4. Format data for EventBus Contract v1.0\n\n"
            
            response += "⏱️ Generated in {data['processing_time']:.2f} seconds."
            
        else:
            response = f"❌ Failed to generate form webhooks application: {data.get('message', 'Unknown error')}"
        
        return Data(
            value={"response": response, "details": data},
            text=response,
            metadata={"tool": True}
        )
    
    def get_integration_code(self) -> Data:
        """Get the integration code snippets"""
        if not self.generated_files:
            return Data(
                value={"message": "No code generated yet"},
                text="Run install_form_webhooks first to generate code",
                metadata={}
            )
        
        form_webhook_code = self.generated_files.get("FormWebhook", {}).get("content", "")
        form_config_code = self.generated_files.get("FormConfig", {}).get("content", "")
        
        # Extract key functions for display
        key_functions = []
        lines = form_webhook_code.split('\n')
        for line in lines:
            if line.strip().startswith('function ') and '{' in line:
                func_name = line.split('function ')[1].split('(')[0].strip()
                if func_name not in ['onFormSubmit', 'testFormWebhook', 'healthCheck']:
                    key_functions.append(func_name)
        
        return Data(
            value={
                "form_webhook_code": form_webhook_code[:1000] + "..." if len(form_webhook_code) > 1000 else form_webhook_code,
                "form_config_code": form_config_code[:500] + "..." if len(form_config_code) > 500 else form_config_code,
                "key_functions": key_functions[:10],
                "total_functions": len(key_functions)
            },
            text=f"Generated {len(key_functions)} functions including: {', '.join(key_functions[:5])}...",
            metadata={"success": True}
        )