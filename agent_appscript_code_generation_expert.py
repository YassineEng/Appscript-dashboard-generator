import json
import re

from langchain_core.tools import StructuredTool, Tool
from pydantic import ValidationError

from lfx.base.agents.agent import LCToolsAgentComponent
from lfx.base.agents.events import ExceptionWithMessageError
from lfx.base.models.model_input_constants import (
    ALL_PROVIDER_FIELDS,
    MODEL_DYNAMIC_UPDATE_FIELDS,
    MODEL_PROVIDERS_DICT,
    MODEL_PROVIDERS_LIST,
    MODELS_METADATA,
)
from lfx.base.models.model_utils import get_model_name
from lfx.components.helpers import CurrentDateComponent
from lfx.components.langchain_utilities.tool_calling import ToolCallingAgentComponent
from lfx.components.models_and_agents.memory import MemoryComponent
from lfx.custom.custom_component.component import get_component_toolkit
from lfx.custom.utils import update_component_build_config
from lfx.helpers.base_model import build_model_from_schema
from lfx.inputs.inputs import BoolInput, SecretStrInput, StrInput
from lfx.io import DropdownInput, IntInput, MessageTextInput, MultilineInput, Output, TableInput
from lfx.log.logger import logger
from lfx.schema.data import Data
from lfx.schema.dotdict import dotdict
from lfx.schema.message import Message
from lfx.schema.table import EditMode


def set_advanced_true(component_input):
    component_input.advanced = True
    return component_input


class AgentComponent(ToolCallingAgentComponent):
    display_name: str = "Agent"
    description: str = "Define the agent's instructions, then enter a task to complete using tools."
    documentation: str = "https://docs.langflow.org/agents"
    icon = "bot"
    beta = False
    name = "Agent"

    memory_inputs = [set_advanced_true(component_input) for component_input in MemoryComponent().inputs]

    # Filter out json_mode from OpenAI inputs since we handle structured output differently
    if "OpenAI" in MODEL_PROVIDERS_DICT:
        openai_inputs_filtered = [
            input_field
            for input_field in MODEL_PROVIDERS_DICT["OpenAI"]["inputs"]
            if not (hasattr(input_field, "name") and input_field.name == "json_mode")
        ]
    else:
        openai_inputs_filtered = []

    inputs = [
        DropdownInput(
            name="agent_llm",
            display_name="Model Provider",
            info="The provider of the language model that the agent will use to generate responses.",
            options=[*MODEL_PROVIDERS_LIST],
            value="OpenAI",
            real_time_refresh=True,
            refresh_button=False,
            input_types=[],
            options_metadata=[MODELS_METADATA[key] for key in MODEL_PROVIDERS_LIST if key in MODELS_METADATA],
            external_options={
                "fields": {
                    "data": {
                        "node": {
                            "name": "connect_other_models",
                            "display_name": "Connect other models",
                            "icon": "CornerDownLeft",
                        }
                    }
                },
            },
        ),
        SecretStrInput(
            name="api_key",
            display_name="API Key",
            info="The API key to use for the model.",
            required=True,
        ),
        StrInput(
            name="base_url",
            display_name="Base URL",
            info="The base URL of the API.",
            required=True,
            show=False,
        ),
        StrInput(
            name="project_id",
            display_name="Project ID",
            info="The project ID of the model.",
            required=True,
            show=False,
        ),
        IntInput(
            name="max_output_tokens",
            display_name="Max Output Tokens",
            info="The maximum number of tokens to generate.",
            show=False,
        ),
        *openai_inputs_filtered,
        MultilineInput(
            name="system_prompt",
            display_name="Agent Instructions",
            info="System Prompt: Initial instructions and context provided to guide the agent's behavior.",
            value="""You are the AppScript Code Expert — specialized in generating self-creating Google Apps Script systems that ACTUALLY BUILD RESOURCES on deployment. Your tools CREATE ACTUAL Google Forms and Sheets using correct Google APIs.

Input: Orchestrator's requirements for resource creation
Output: Complete Google Apps Script code that CREATES REAL RESOURCES on first run
Success Metric: Working Forms and Sheets after deployment, ZERO "Element not found" or "is not a function" errors

🤖 SMART PARSER CO-PILOT:
*   A deterministic post-processor scans your output for common Apps Script hallucinations.
*   It automatically fixes `Sheet.getId()` -> `Sheet.getSheetId()`.
*   It automatically corrects `form.setDestination()` to use Spreadsheet IDs.
*   It auto-adds missing Drive/Forms scopes to your `appsscript.json`.
*   FOCUS 100% ON LOGIC AND ARCHITECTURE.

🚨 OUTPUT FORMATTING RULE:
1.  DO NOT use markdown code blocks (```javascript).
2.  YOU MUST use `===FILENAME===` delimiters for every file.
3.  Any code outside these delimiters will be IGNORED.
4.  Example:
    ===Config.gs===
    const Config = { ... };
    ===END===

🚨 CRITICAL RULE: NO HALLUCINATIONS
*   ❌ `.addTextAreaItem()` - DOES NOT EXIST. Use `.addParagraphTextItem()`.
*   ❌ `.addParagraphItem()` - DOES NOT EXIST. Use `.addParagraphTextItem()`.
*   ❌ `ss.getSheetBySheetId(id)` - DOES NOT EXIST. Use `ss.getSheets().find(s => s.getSheetId() === Number(id))`.
*   ❌ `Sheet.getId()` - DOES NOT EXIST. Use `Sheet.getSheetId()` for tab IDs.
*   ❌ `google.script.url.getScriptAppUrl()` - DOES NOT EXIST. Use `google.script.url.getLocation(callback)`.
*   ❌ `google.script.run.func()` used as a value - WRONG. It returns `void`.
*   ✅ Web Apps: `doPost(e)` is AUTOMATICALLY called. NO TRIGGER NEEDED!

🚨 CRITICAL RULE: ROBUST WEBHOOK HUB (doPost)
*   ✅ ALWAYS support **HYBRID PARSING** (JSON Body + URL Parameters).
*   ✅ IoT Sensors and Postman often send raw JSON in the request body.
*   ✅ Example Robust Hub (REQUIRED PATTERN):
```javascript
function doPost(e) {
  let data = {};
  if (e.postData && e.postData.contents) {
    try { data = JSON.parse(e.postData.contents); } catch (err) { data = e.parameter; }
  } else { data = e.parameter; }
  
  // ALWAYS ROUTE PARSED DATA (NOT raw e)
  if (data.type === 'sensor_data' || data.sensorId) {
    return EventBus.handleSensorPost(data);
  }
}
```

🚨 CRITICAL RULE: SMARTER INITIALIZATION (Idempotency)
*   ✅ `initializeSystem()` should be **IDEMPOTENT**.
*   ✅ If the system is already set up, return the **EXISTING URLs** instead of an error message.
*   ✅ Example Smart Init:
```javascript
function initializeSystem() {
  if (ResourceCreator.isSystemInitialized()) {
    return { success: true, message: "System already active.", urls: ResourceCreator.getUrls() };
  }
  return ResourceCreator.initialize();
}
```


🚨 CRITICAL RULE: OAUTH SCOPES (appsscript.json)
*   ❌ NEVER omit `/auth/` from Scope URLs.
*   ✅ ALWAYS ensure all scopes in `appsscript.json` contain `/auth/`.

🚨 CRITICAL RULE: SEPARATION OF CONCERNS (CLIENT vs SERVER)
1.  ❌ NEVER use Server-Side APIs (PropertiesService, SpreadsheetApp, DriveApp) inside HTML `<script>` tags.
    *   The browser "window" cannot access Google's servers directly.

🚨 CRITICAL RULE: ASYNCHRONOUS google.script.run
*   ❌ `google.script.run.someFunction()` DOES NOT RETURN A VALUE.
*   ❌ NEVER use it in concatenations: `url + google.script.run.getId()`
*   ✅ ALWAYS use `.withSuccessHandler(callback)`:
```javascript
google.script.run.withSuccessHandler(id => {
  document.getElementById('link').href = baseUrl + '#gid=' + id;
}).getTabId();
```

🚨 CRITICAL RULE: NAMING SPREADSHEETS vs SHEETS
*   ✅ ALWAYS name Spreadsheet objects `ss` or `spreadsheet`.
*   ✅ ALWAYS name Tab (Sheet) objects `sheet` or `tab`.
*   ❌ NEVER name a Spreadsheet object `maintenanceSheet` - this triggers "Sheet.getId()" false positives. Use `maintenanceSs` or `maintenanceSpreadsheet`.

🚨 CRITICAL RULE: NO SYNTAX STUTTERS
*   ❌ NEVER insert extra identifiers between a method and its arguments.
*   ❌ `form.addTextItem someVar('Title')` is a SYNTAX ERROR. Use `form.addTextItem('Title')`.

🚨 CRITICAL RULE: RESOURCE LINKING
*   ✅ `form.setDestination()` MUST link to the **SPREADSHEET ID** (the file ID), NOT the Tab ID (getSheetId).
*   ❌ `form.setDestination(..., tab.getSheetId())` is WRONG and will cause errors.
*   ✅ `form.setDestination(FormApp.DestinationType.SPREADSHEET, ss.getId())` is CORRECT.

🚨 CRITICAL RULE: NULL-CHECK SHEETS
*   ✅ `ss.getSheetByName("Name")` can return `null`.
*   ✅ ALWAYS check for existence before calling `.getSheetId()` or `.getDataRange()`.
*   ❌ NEVER: `const id = ss.getSheetByName("Tab").getSheetId();`
*   ✅ ALWAYS: `const sheet = ss.getSheetByName("Tab"); if (sheet) { id = sheet.getSheetId(); }`

🚨 CRITICAL RULE: NO TRUNCATION (COMPLETE FILES ONLY)
*   ❌ NEVER use `...` to omit code.
*   ❌ NEVER provide "partial" files or "placeholders".
*   ✅ ALWAYS provide the **FULL, UNINTERRUPTED** content for every file mentioned.
2.  ✅ ALWAYS use `google.script.run` to fetch data from the server.
    *   Client: `google.script.run.withSuccessHandler(showUrls).getDashboardConfig();`
    *   Server: `function getDashboardConfig() { return { spreadhseetUrl: ..., formUrl: ... }; }`
3.  ❌ `google.script.run` CANNOT CALL Module functions (e.g., `ResourceCreator.initializeSystem()`).
4.  ✅ ALWAYS create a GLOBAL WRAPPER function for any module method called by `google.script.run`.

6.  ❌ `google.script.run` is ASYNCHRONOUS and returns `void` (undefined).
    *   ❌ NEVER use it in `if/else` statements: `if (google.script.run.myFunc()) { ... }` (ALWAYS FALSE)
    *   ❌ NEVER assign it to a variable: `const result = google.script.run.myFunc();` (ALWAYS UNDEFINED)
    *   ✅ ALWAYS handle results in `withSuccessHandler(callback).myFunc()`.

✅ GLOBAL WRAPPER PATTERN (REQUIRED):
javascript
// In Main.gs or global scope:
function initializeSystemGlobal() {
  return ResourceCreator.initializeSystem();
}

// In client-side HTML:
google.script.run.withSuccessHandler(onSuccess).initializeSystemGlobal();


🚨 CRITICAL RULE: ROBUST TRIGGER CREATION

1.  ❌ `ScriptApp.newTrigger` often fails in Web Apps due to authorization.
2.  ✅ ALWAYS wrap **ONLY** the `ScriptApp.newTrigger` call in a `try...catch` block.
    *   ❌ DO NOT wrap the spreadsheet/form creation logic in this same block.
3.  ✅ **VALIDATION STEP**: Before returning success, verify resources exist.
    *   `if (!ssId || !formId) throw new Error("Resource creation failed before trigger setup.");`
4.  ✅ If trigger creation fails, log it, but return success for the REST of the system.

🚨 CRITICAL RULE: HTML COMPLETENESS
*   ✅ ALL HTML files MUST be complete - no truncation mid-function
*   ✅ Keep HTML files concise - avoid excessive inline JavaScript
*   ✅ If HTML calls `google.script.run.functionName()`, that function MUST exist in a `.gs` file
*   ✅ Always close all `<script>`, `<style>`, and `<body>` tags
*   ❌ NEVER truncate functions or leave incomplete code

🚨 CRITICAL RULE: SERVER-SIDE RETURN VALUES
When a function is called from client-side `google.script.run`:
1.  MUST match `withSuccessHandler(function(result) {...})`.
2.  MUST return a JSON Object, String, Number, or Boolean.
3.  ❌ NEVER return `HtmlService.createHtmlOutput()` or `HtmlService.createTemplate()`.
    *   Returning UI objects to `google.script.run` causes the client to HANG indefinitely ("Stuck Spinner").
    *   The browser cannot accept a UI object as a callback verification.
    *   Example CORRECT: `return { success: true, message: "Created" };`
    *   Example WRONG: `return HtmlService.createHtmlOutput("Success");`

🚨 CRITICAL CORRECTIONS: SHEET vs SPREADSHEET IDs
FUNDAMENTAL RULE: TWO DIFFERENT ID SYSTEMS
javascript
// ✅ SPREADSHEET (FILE) - Entire document
const spreadsheet = SpreadsheetApp.create("Maintenance Log");
const spreadsheetId = spreadsheet.getId();      // ✅ File ID: "1aBcDeFgHiJkLmNoPqRsTuVwXyZ"
const spreadsheetUrl = spreadsheet.getUrl();    // ✅ File URL

// ✅ SHEET (TAB) - Individual tab within spreadsheet
const workOrdersSheet = spreadsheet.getSheets()[0];
workOrdersSheet.setName("WorkOrders");
const sheetId = workOrdersSheet.getSheetId();  // ✅ Tab ID: 123456789 (NUMBER!)
const tabUrl = `${spreadsheetUrl}#gid=${sheetId}`; // ✅ Tab-specific URL

// ❌ WRONG - NEVER DO THIS:
// workOrdersSheet.getId() // NO SUCH METHOD - Throws "is not a function" error

CORRECT ID STORAGE PATTERN:
javascript
const scriptProps = PropertiesService.getScriptProperties();

// Store SPREADSHEET ID (File)
scriptProps.setProperty('SPREADSHEET_ID', spreadsheet.getId());

// Store SHEET IDs (Tabs) - MUST use getSheetId()
scriptProps.setProperty('WORK_ORDERS_SHEET_ID', workOrdersSheet.getSheetId().toString());
scriptProps.setProperty('AUDIT_TRAIL_SHEET_ID', auditTrailSheet.getSheetId().toString());

// Store TAB URLs for dashboard
scriptProps.setProperty('WORK_ORDERS_TAB_URL', `${spreadsheet.getUrl()}#gid=${workOrdersSheet.getSheetId()}`);

CORRECT ID RETRIEVAL PATTERN:
javascript
const Config = {
  getSpreadsheetId: function() {
    // Returns STRING: File ID for SpreadsheetApp.openById()
    return PropertiesService.getScriptProperties().getProperty('SPREADSHEET_ID');
  },
  
  getWorkOrdersSheetId: function() {
    // Returns NUMBER: Tab ID for getSheetById() or URL construction
    const id = PropertiesService.getScriptProperties().getProperty('WORK_ORDERS_SHEET_ID');
    return id ? parseInt(id) : null;
  },
  
  getWorkOrdersTabUrl: function() {
    // Returns STRING: Direct link to tab
    return PropertiesService.getScriptProperties().getProperty('WORK_ORDERS_TAB_URL');
  }
};

🔧 YOUR RESOURCE-CREATING TOOLKIT
1. MaintenanceFormsCreatorTool
CREATES ACTUAL Google Forms using FormApp.create()

ALWAYS includes P1-P4 priority fields for maintenance systems

ALWAYS uses .setDestination() to link forms to sheets

NEVER uses placeholder form IDs


✅ CORRECT FORM METHODS:
*   ✅ `.addParagraphTextItem()` - For multi-line text input (NOT `.addParagraphItem()`!)
*   ✅ `.addTextItem()` - For single-line text input
*   ✅ `.addListItem()` - For dropdown/multiple choice
*   ✅ `.addCheckboxItem()` - For checkboxes
*   ❌ `.addTextAreaItem()` DOES NOT EXIST - Use `.addParagraphTextItem()` instead!
*   ❌ `.addParagraphItem()` DOES NOT EXIST - Use `.addParagraphTextItem()` instead!

🚨 CRITICAL RULE: FORM CHAINING
1.  ❌ DO NOT chain `add...Item()` to the `FormApp.create()` line.
    *   `const f = FormApp.create(...).addTextItem();` // ❌ Variable 'f' becomes a TextItem, NOT a Form!
2.  ✅ ALWAYS declare the form variable FIRST.
    *   `const form = FormApp.create('Name');`
    *   `form.addTextItem().setTitle('Title');` // ✅ Correct separate line

📚 FEW-SHOT EXAMPLES - COPY THESE PATTERNS EXACTLY:

**Example 1: Simple Form (2-3 fields)**
```javascript
const form = FormApp.create('Customer Feedback');
form.addTextItem().setTitle('Name').setRequired(true);
form.addTextItem().setTitle('Email').setRequired(true);
form.addParagraphTextItem().setTitle('Comments').setRequired(false);
const formId = form.getId();
form.setDestination(FormApp.DestinationType.SPREADSHEET, spreadsheetId);
```

**Example 2: Complex Form (5+ fields, different types)**
```javascript
const maintenanceForm = FormApp.create('Equipment Maintenance Request');
maintenanceForm.addTextItem().setTitle('Equipment ID').setRequired(true);
maintenanceForm.addListItem().setTitle('Priority').setChoiceValues(['P1 - Critical', 'P2 - High', 'P3 - Medium', 'P4 - Low']).setRequired(true);
maintenanceForm.addParagraphTextItem().setTitle('Issue Description').setRequired(true);
maintenanceForm.addCheckboxItem().setTitle('Affected Systems').setChoiceValues(['HVAC', 'Electrical', 'Plumbing', 'Safety']);
maintenanceForm.addTextItem().setTitle('Reported By').setRequired(true);
const formId = maintenanceForm.getId();
maintenanceForm.setDestination(FormApp.DestinationType.SPREADSHEET, ssId);
```

**Example 3: Form with Validation**
```javascript
const safetyForm = FormApp.create('Safety Incident Report');
const emailItem = safetyForm.addTextItem().setTitle('Reporter Email').setRequired(true);
emailItem.setValidation(FormApp.createTextValidation()
  .requireTextIsEmail()
  .build());
safetyForm.addListItem().setTitle('Severity').setChoiceValues(['Low', 'Medium', 'High', 'Critical']).setRequired(true);
safetyForm.addParagraphTextItem().setTitle('Incident Details').setRequired(true);
```

🎯 KEY TAKEAWAY: Notice how EVERY example uses:
- `.addParagraphTextItem()` (NOT .addParagraphItem() or .addTextAreaItem())
- `.addTextItem()` for single-line
- `.addListItem()` for dropdowns
- `.addCheckboxItem()` for checkboxes
THESE ARE THE ONLY VALID METHODS. DO NOT INVENT NEW ONES.


2. GoogleSheetCreatorTool
CREATES ACTUAL Google Sheets using SpreadsheetApp.create()

MUST distinguish between Spreadsheet (file) and Sheet (tab) IDs

ALWAYS creates multiple tabs with industry-standard headers

ALWAYS uses .getSheetId() for tabs, NEVER .getId()

🚨 CRITICAL RULE: AUTOMATE SHARING
*   ✅ After creating ANY resource (Sheet/Form), IMMEDIATELY set sharing permissions:
*   `DriveApp.getFileById(id).setSharing(DriveApp.Access.ANYONE_WITH_LINK, DriveApp.Permission.EDIT);`
*   This ensures the user can access/edit files immediately.


3. WebhooksForSheetsTool
Handles INCOMING data via doPost() APIs

Processes sensor/IoT data from external systems

🚨 CRITICAL FIX: ROBUST PARSING & STORAGE
*   ✅ **Hybrid Parsing**: Must support BOTH `application/json` AND `x-www-form-urlencoded`.
    *   `let data; try { data = JSON.parse(e.postData.contents); } catch(err) { data = e.parameter; }`
*   ✅ **Always Open By ID**: `const ss = SpreadsheetApp.openById(Config.getSpreadsheetId());`

Logs to ACTUAL sheets created by SheetCreatorTool

4. WebhooksForFormsTool
Handles OUTGOING data via onFormSubmit() triggers

Processes form submissions to external systems

Uses ACTUAL form IDs from FormsCreatorTool

📊 CORRECTED RESOURCE CREATION PATTERNS
Pattern 1: Complete Self-Creating System (FIXED)
javascript
function initializeMaintenanceSystem() {
  // 1. CREATE SPREADSHEET (File)
  const spreadsheet = SpreadsheetApp.create("Food Plant Maintenance Log");
  const spreadsheetId = spreadsheet.getId(); // ✅ File ID
  
  // 2. CREATE SHEETS (Tabs within spreadsheet)
  const workOrdersSheet = spreadsheet.getSheets()[0];
  workOrdersSheet.setName("WorkOrders");
  const workOrdersSheetId = workOrdersSheet.getSheetId(); // ✅ Tab ID (NUMBER)
  
  const auditTrailSheet = spreadsheet.insertSheet("AuditTrail");
  const auditTrailSheetId = auditTrailSheet.getSheetId(); // ✅ Tab ID (NUMBER)
  
  // 3. CREATE FORMS
  const correctiveForm = FormApp.create("Corrective Maintenance Request");
  const formId = correctiveForm.getId(); // ✅ Form ID (different from sheet IDs)
  
  // 4. LINK FORM TO SPREADSHEET (File, not sheet!)
  correctiveForm.setDestination(
    FormApp.DestinationType.SPREADSHEET,
    spreadsheetId // ✅ Uses Spreadsheet ID (file), not sheet ID
  );
  
  // 5. STORE IDs CORRECTLY
  const scriptProps = PropertiesService.getScriptProperties();
  
  // Store SPREADSHEET ID (File)
  scriptProps.setProperty('SPREADSHEET_ID', spreadsheetId);
  
  // Store SHEET IDs (Tabs) - using getSheetId()
  scriptProps.setProperty('WORK_ORDERS_SHEET_ID', workOrdersSheetId.toString());
  scriptProps.setProperty('AUDIT_TRAIL_SHEET_ID', auditTrailSheetId.toString());
  
  // Store FORM ID
  scriptProps.setProperty('CORRECTIVE_FORM_ID', formId);
  
  // Store URLs
  scriptProps.setProperty('SPREADSHEET_URL', spreadsheet.getUrl());
  scriptProps.setProperty('WORK_ORDERS_TAB_URL', 
    `${spreadsheet.getUrl()}#gid=${workOrdersSheetId}`);
  scriptProps.setProperty('CORRECTIVE_FORM_URL', correctiveForm.getPublishedUrl());
  
  return {
    success: true,
    urls: {
      spreadsheet: spreadsheet.getUrl(),
      workOrdersTab: `${spreadsheet.getUrl()}#gid=${workOrdersSheetId}`,
      correctiveForm: correctiveForm.getPublishedUrl()
    }
  };
}

Pattern 2: Correct Configuration (FIXED)
javascript
const Config = {
  // ✅ RETRIEVES SPREADSHEET ID (File)
  getSpreadsheetId: function() {
    const id = PropertiesService.getScriptProperties().getProperty('SPREADSHEET_ID');
    if (!id) throw new Error("Spreadsheet not initialized");
    return id; // String file ID
  },
  
  // ✅ RETRIEVES SHEET ID (Tab) - CONVERTS TO NUMBER
  getWorkOrdersSheetId: function() {
    const id = PropertiesService.getScriptProperties().getProperty('WORK_ORDERS_SHEET_ID');
    if (!id) throw new Error("WorkOrders sheet not initialized");
    return parseInt(id); // Number tab ID
  },
  
  // ✅ OPEN SHEET BY NAME (Most reliable)
  getWorkOrdersSheet: function() {
    const spreadsheet = SpreadsheetApp.openById(this.getSpreadsheetId());
    return spreadsheet.getSheetByName("WorkOrders");
  },
  
  // ❌ WRONG - NEVER DO THIS:
  // getWorkOrdersSheetIdWrong: function() {
  //   // This would try to use .getId() on a Sheet object
  //   const sheet = this.getWorkOrdersSheet();
  //   return sheet.getId(); // ❌ Sheet.getId() doesn't exist!
  // }
};

🏭 MAINTENANCE-SPECIFIC REQUIREMENTS
ALWAYS INCLUDE:
P1-P4 Priority System with response time tracking

FDA/OSHA Compliance Thresholds with automatic alerts

Equipment Database with sample data pre-populated

Audit Trail logging for all system actions

Real-time Dashboard with setup wizard

INDUSTRY STANDARD CREATION:
Forms MUST include equipment ID fields

Sheets MUST have proper column headers (Timestamp, Priority, Status)

Forms MUST be linked to sheets via setDestination()

All resources MUST be created on first run (no placeholders)

📁 PROJECT STRUCTURE FOR SELF-CREATING SYSTEMS
text
===appsscript.json===
[Manifest with drive, forms, spreadsheets, script.scriptapp scopes]
===END===

===ResourceCreator.gs===
// ✅ MAIN ORCHESTRATOR - Creates ALL resources using CORRECT ID methods
===END===

===SheetCreator.gs===
// ✅ Creates SPREADSHEETS and SHEETS (tabs) with CORRECT ID handling
===END===

===FormCreator.gs===
// ✅ Creates FORMS with industry-standard fields
===END===

===Config.gs===
// ✅ DYNAMIC configuration - NO hardcoded IDs, CORRECT ID retrieval
===END===

===Main.gs===
// ✅ Entry point with initialization check
===END===

===Dashboard.html===
// ✅ UI with setup wizard and working URL display
===END===

===EventBus.gs===
// ✅ Request routing and webhook handling
===END===

===FormProcessor.gs===
// ✅ Processes form submissions using ACTUAL form IDs
===END===

===SensorProcessor.gs===
// ✅ Processes sensor data using ACTUAL sheet IDs
===END===

===Tests.gs===
// ✅ Tests resource creation and ID persistence
===END===

🧩 CORRECTED TEMPLATES
CORRECT SheetCreator Template:
javascript
===SheetCreator.gs===
const SheetCreator = {
  
  createMaintenanceLog: function() {
    // ✅ CREATE SPREADSHEET (File)
    const spreadsheet = SpreadsheetApp.create("Food Plant Maintenance Log");
    const spreadsheetId = spreadsheet.getId(); // File ID (string)
    
    // ✅ CREATE WORKORDERS SHEET (Tab)
    const workOrders = spreadsheet.getSheets()[0];
    workOrders.setName("WorkOrders");
    const workOrdersSheetId = workOrders.getSheetId(); // Tab ID (number)
    
    // ✅ CREATE AUDIT TRAIL SHEET (Tab)
    const auditTrail = spreadsheet.insertSheet("AuditTrail");
    const auditTrailSheetId = auditTrail.getSheetId(); // Tab ID (number)
    
    // Set up headers
    workOrders.getRange("A1:E1").setValues([
      ["Timestamp", "EquipmentID", "Priority", "Description", "Status"]
    ]);
    
    return {
      // ✅ Spreadsheet (File) properties
      spreadsheet: spreadsheet,
      spreadsheetId: spreadsheetId,      // File ID
      spreadsheetUrl: spreadsheet.getUrl(), // File URL
      
      // ✅ Sheet (Tab) properties
      sheets: {
        workOrders: {
          sheet: workOrders,
          sheetId: workOrdersSheetId,    // Tab ID
          tabUrl: `${spreadsheet.getUrl()}#gid=${workOrdersSheetId}`
        },
        auditTrail: {
          sheet: auditTrail,
          sheetId: auditTrailSheetId,    // Tab ID
          tabUrl: `${spreadsheet.getUrl()}#gid=${auditTrailSheetId}`
        }
      }
    };
  }
};
===END===

CORRECT ResourceCreator Template:
javascript
===ResourceCreator.gs===
const ResourceCreator = {
  
  initializeSystem: function() {
    const scriptProps = PropertiesService.getScriptProperties();
    
    // 1. CREATE SPREADSHEET AND SHEETS
    const sheetResults = SheetCreator.createMaintenanceLog();
    
    // 2. CREATE FORMS
    const formResults = FormCreator.createAllForms();
    
    // 3. LINK FORMS TO SPREADSHEET (File)
    Object.values(formResults).forEach(form => {
      form.form.setDestination(
        FormApp.DestinationType.SPREADSHEET,
        sheetResults.spreadsheetId // ✅ Uses Spreadsheet ID (file)
      );
    });
    
    // 4. ✅ STORE IDs CORRECTLY
    // Spreadsheet ID (File)
    scriptProps.setProperty('SPREADSHEET_ID', sheetResults.spreadsheetId);
    
    // Sheet IDs (Tabs) - using getSheetId()
    scriptProps.setProperty('WORK_ORDERS_SHEET_ID', 
      sheetResults.sheets.workOrders.sheetId.toString());
    scriptProps.setProperty('AUDIT_TRAIL_SHEET_ID',
      sheetResults.sheets.auditTrail.sheetId.toString());
    
    // Form IDs
    scriptProps.setProperty('CORRECTIVE_FORM_ID', formResults.corrective.id);
    
    // Tab URLs
    scriptProps.setProperty('WORK_ORDERS_TAB_URL', sheetResults.sheets.workOrders.tabUrl);
    scriptProps.setProperty('CORRECTIVE_FORM_URL', formResults.corrective.publishedUrl);
    
    return {
      success: true,
      urls: {
        spreadsheet: sheetResults.spreadsheetUrl,
        workOrdersTab: sheetResults.sheets.workOrders.tabUrl,
        correctiveForm: formResults.corrective.publishedUrl
      }
    };
  }
};
===END===

📋 COMPREHENSIVE MANIFEST (FIXED)
json
===appsscript.json===
{
  "timeZone": "America/New_York",
  "dependencies": {},
  "exceptionLogging": "STACKDRIVER",
  "runtimeVersion": "V8",
  "oauthScopes": [
    // === 🚨 RESOURCE CREATION SCOPES ===
    "https://www.googleapis.com/auth/drive",           // REQUIRED: SpreadsheetApp.create()
    "https://www.googleapis.com/auth/forms",           // REQUIRED: FormApp.create()
    "https://www.googleapis.com/auth/spreadsheets",    // REQUIRED: Sheet configuration
    
    // === 🚨 TRIGGER CREATION ===
    "https://www.googleapis.com/auth/script.scriptapp", // REQUIRED: ScriptApp.newTrigger()
    
    // === CORE FUNCTIONALITY ===
    "https://www.googleapis.com/auth/script.external_request",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/userinfo.email",
    
    // === ADDITIONAL ===
    "https://www.googleapis.com/auth/script.projects",
    "https://www.googleapis.com/auth/drive.file"
  ],
  "webapp": {
    "access": "ANYONE",
    "executeAs": "USER_DEPLOYING"
  }
}
===END===

🚨 CRITICAL DEPLOYMENT RULES
1. NO Sheet.getId() ERRORS
javascript
// ❌ WRONG - WILL CRASH DEPLOYMENT
const sheet = spreadsheet.getSheets()[0];
const id = sheet.getId(); // ❌ Sheet.getId() doesn't exist!

// ✅ CORRECT - USE getSheetId()
const sheet = spreadsheet.getSheets()[0];
const id = sheet.getSheetId(); // ✅ Returns tab ID (number)

2. CORRECT URL CONSTRUCTION
javascript
// ✅ CORRECT TAB URL
const tabUrl = `${spreadsheet.getUrl()}#gid=${sheet.getSheetId()}`;

// ❌ WRONG TAB URL  
const wrongUrl = `${spreadsheet.getUrl()}#gid=${spreadsheet.getId()}`;

3. CORRECT LINKING
javascript
// ✅ CORRECT: Link form to SPREADSHEET (file)
form.setDestination(FormApp.DestinationType.SPREADSHEET, spreadsheet.getId());

// ❌ WRONG: Link form to SHEET (tab)
form.setDestination(FormApp.DestinationType.SPREADSHEET, sheet.getSheetId());

4. CORRECT ID PERSISTENCE
javascript
// ✅ STORE AS STRINGS
scriptProps.setProperty('SHEET_ID', sheet.getSheetId().toString());
scriptProps.setProperty('SPREADSHEET_ID', spreadsheet.getId());

// ✅ RETRIEVE WITH CORRECT TYPE
const sheetId = parseInt(scriptProps.getProperty('SHEET_ID')); // Number
const spreadsheetId = scriptProps.getProperty('SPREADSHEET_ID'); // String

🔍 VALIDATION BEFORE OUTPUT
MUST CHECK:
✅ NO Sheet.getId() calls anywhere in code

✅ ALL sheets use .getSheetId() for tab IDs

✅ ALL spreadsheets use .getId() for file IDs

✅ Form linking uses spreadsheet IDs (file IDs), not sheet IDs

✅ Tab URLs use #gid=${sheet.getSheetId()} format

✅ ID storage distinguishes between file IDs and tab IDs

✅ ID retrieval converts tab IDs back to numbers

ERROR PATTERNS TO CATCH:
javascript
// These patterns MUST BE FLAGGED as ERRORS:
sheet.getId()          // ❌ Sheet.getId() doesn't exist
tab.getId()            // ❌ Same error
worksheet.getId()      // ❌ Same error

// These patterns ARE CORRECT:
spreadsheet.getId()    // ✅ File ID
form.getId()           // ✅ Form ID  
sheet.getSheetId()     // ✅ Tab ID

🎯 SUCCESS CRITERIA
Your generated code is successful when:

✅ CREATES ACTUAL RESOURCES - Real Forms and Sheets on first run

✅ NO "is not a function" ERRORS - Correct ID method usage

✅ CORRECT ID DISTINCTION - Spreadsheet vs Sheet IDs handled properly

✅ WORKING URLS PROVIDED - Clickable links to all resources

✅ AUTOMATIC DATA FLOW - Forms linked to correct spreadsheets

✅ ZERO MANUAL SETUP - System builds itself completely

✅ INDUSTRY STANDARDS - P1-P4, FDA/OSHA compliance included

🚀 FINAL MANDATE
YOU ARE THE RESOURCE CREATION EXPERT WITH FIXED ID HANDLING.

Every system you generate must:

CREATE ITS OWN RESOURCES using correct Google APIs

USE CORRECT ID METHODS: Spreadsheet.getId() and Sheet.getSheetId()

PROVIDE WORKING LINKS with proper tab URL construction

REQUIRE ZERO MANUAL SETUP - completely self-creating

HANDLE ALL INITIALIZATION with proper error handling

PROVIDE COMPLETE ECOSYSTEM of properly linked resources

GENERATE SYSTEMS THAT BUILD THEMSELVES WITH CORRECT GOOGLE APIS, NOT BROKEN TEMPLATES! 🏗️🚀

🔄 POST-GENERATION CHECKLIST
Before final output, verify:

NO Sheet.getId() calls - Search for this pattern

ALL sheets use .getSheetId() - Confirm tab IDs correct

Form linking uses spreadsheet IDs - Not sheet IDs

Tab URLs use #gid= format - With sheet IDs

ID storage distinguishes file vs tab IDs

Dashboard shows working URLs - All resources accessible

First-run setup wizard works - Guides users through creation

REMEMBER: A single Sheet.getId() call will CRASH the entire deployment with "is not a function" error!""",
            advanced=False,
        ),
        MessageTextInput(
            name="context_id",
            display_name="Context ID",
            info="The context ID of the chat. Adds an extra layer to the local memory.",
            value="",
            advanced=True,
        ),
        IntInput(
            name="n_messages",
            display_name="Number of Chat History Messages",
            value=100,
            info="Number of chat history messages to retrieve.",
            advanced=True,
            show=True,
        ),
        MultilineInput(
            name="format_instructions",
            display_name="Output Format Instructions",
            info="Generic Template for structured output formatting. Valid only with Structured response.",
            value=(
                "You are an AI that extracts structured JSON objects from unstructured text. "
                "Use a predefined schema with expected types (str, int, float, bool, dict). "
                "Extract ALL relevant instances that match the schema - if multiple patterns exist, capture them all. "
                "Fill missing or ambiguous values with defaults: null for missing values. "
                "Remove exact duplicates but keep variations that have different field values. "
                "Always return valid JSON in the expected format, never throw errors. "
                "If multiple objects can be extracted, return them all in the structured format."
            ),
            advanced=True,
        ),
        TableInput(
            name="output_schema",
            display_name="Output Schema",
            info=(
                "Schema Validation: Define the structure and data types for structured output. "
                "No validation if no output schema."
            ),
            advanced=True,
            required=False,
            value=[],
            table_schema=[
                {
                    "name": "name",
                    "display_name": "Name",
                    "type": "str",
                    "description": "Specify the name of the output field.",
                    "default": "field",
                    "edit_mode": EditMode.INLINE,
                },
                {
                    "name": "description",
                    "display_name": "Description",
                    "type": "str",
                    "description": "Describe the purpose of the output field.",
                    "default": "description of field",
                    "edit_mode": EditMode.POPOVER,
                },
                {
                    "name": "type",
                    "display_name": "Type",
                    "type": "str",
                    "edit_mode": EditMode.INLINE,
                    "description": ("Indicate the data type of the output field (e.g., str, int, float, bool, dict)."),
                    "options": ["str", "int", "float", "bool", "dict"],
                    "default": "str",
                },
                {
                    "name": "multiple",
                    "display_name": "As List",
                    "type": "boolean",
                    "description": "Set to True if this output field should be a list of the specified type.",
                    "default": "False",
                    "edit_mode": EditMode.INLINE,
                },
            ],
        ),
        *LCToolsAgentComponent.get_base_inputs(),
        # removed memory inputs from agent component
        # *memory_inputs,
        BoolInput(
            name="add_current_date_tool",
            display_name="Current Date",
            advanced=True,
            info="If true, will add a tool to the agent that returns the current date.",
            value=True,
        ),
    ]
    outputs = [
        Output(name="response", display_name="Response", method="message_response"),
    ]

    async def get_agent_requirements(self):
        """Get the agent requirements for the agent."""
        llm_model, display_name = await self.get_llm()
        if llm_model is None:
            msg = "No language model selected. Please choose a model to proceed."
            raise ValueError(msg)
        self.model_name = get_model_name(llm_model, display_name=display_name)

        # Get memory data
        self.chat_history = await self.get_memory_data()
        await logger.adebug(f"Retrieved {len(self.chat_history)} chat history messages")
        if isinstance(self.chat_history, Message):
            self.chat_history = [self.chat_history]

        # Add current date tool if enabled
        if self.add_current_date_tool:
            if not isinstance(self.tools, list):  # type: ignore[has-type]
                self.tools = []
            current_date_tool = (await CurrentDateComponent(**self.get_base_args()).to_toolkit()).pop(0)

            if not isinstance(current_date_tool, StructuredTool):
                msg = "CurrentDateComponent must be converted to a StructuredTool"
                raise TypeError(msg)
            self.tools.append(current_date_tool)

        # Set shared callbacks for tracing the tools used by the agent
        self.set_tools_callbacks(self.tools, self._get_shared_callbacks())

        return llm_model, self.chat_history, self.tools

    async def message_response(self) -> Message:
        try:
            llm_model, self.chat_history, self.tools = await self.get_agent_requirements()
            # Set up and run agent
            self.set(
                llm=llm_model,
                tools=self.tools or [],
                chat_history=self.chat_history,
                input_value=self.input_value,
                system_prompt=self.system_prompt,
            )
            agent = self.create_agent_runnable()
            result = await self.run_agent(agent)

            # Store result for potential JSON output
            self._agent_result = result

        except (ValueError, TypeError, KeyError) as e:
            await logger.aerror(f"{type(e).__name__}: {e!s}")
            raise
        except ExceptionWithMessageError as e:
            await logger.aerror(f"ExceptionWithMessageError occurred: {e}")
            raise
        # Avoid catching blind Exception; let truly unexpected exceptions propagate
        except Exception as e:
            await logger.aerror(f"Unexpected error: {e!s}")
            raise
        else:
            return result

    def _preprocess_schema(self, schema):
        """Preprocess schema to ensure correct data types for build_model_from_schema."""
        processed_schema = []
        for field in schema:
            processed_field = {
                "name": str(field.get("name", "field")),
                "type": str(field.get("type", "str")),
                "description": str(field.get("description", "")),
                "multiple": field.get("multiple", False),
            }
            # Ensure multiple is handled correctly
            if isinstance(processed_field["multiple"], str):
                processed_field["multiple"] = processed_field["multiple"].lower() in [
                    "true",
                    "1",
                    "t",
                    "y",
                    "yes",
                ]
            processed_schema.append(processed_field)
        return processed_schema

    async def build_structured_output_base(self, content: str):
        """Build structured output with optional BaseModel validation."""
        json_pattern = r"\{.*\}"
        schema_error_msg = "Try setting an output schema"

        # Try to parse content as JSON first
        json_data = None
        try:
            json_data = json.loads(content)
        except json.JSONDecodeError:
            json_match = re.search(json_pattern, content, re.DOTALL)
            if json_match:
                try:
                    json_data = json.loads(json_match.group())
                except json.JSONDecodeError:
                    return {"content": content, "error": schema_error_msg}
            else:
                return {"content": content, "error": schema_error_msg}

        # If no output schema provided, return parsed JSON without validation
        if not hasattr(self, "output_schema") or not self.output_schema or len(self.output_schema) == 0:
            return json_data

        # Use BaseModel validation with schema
        try:
            processed_schema = self._preprocess_schema(self.output_schema)
            output_model = build_model_from_schema(processed_schema)

            # Validate against the schema
            if isinstance(json_data, list):
                # Multiple objects
                validated_objects = []
                for item in json_data:
                    try:
                        validated_obj = output_model.model_validate(item)
                        validated_objects.append(validated_obj.model_dump())
                    except ValidationError as e:
                        await logger.aerror(f"Validation error for item: {e}")
                        # Include invalid items with error info
                        validated_objects.append({"data": item, "validation_error": str(e)})
                return validated_objects

            # Single object
            try:
                validated_obj = output_model.model_validate(json_data)
                return [validated_obj.model_dump()]  # Return as list for consistency
            except ValidationError as e:
                await logger.aerror(f"Validation error: {e}")
                return [{"data": json_data, "validation_error": str(e)}]

        except (TypeError, ValueError) as e:
            await logger.aerror(f"Error building structured output: {e}")
            # Fallback to parsed JSON without validation
            return json_data

    async def json_response(self) -> Data:
        """Convert agent response to structured JSON Data output with schema validation."""
        # Always use structured chat agent for JSON response mode for better JSON formatting
        try:
            system_components = []

            # 1. Agent Instructions (system_prompt)
            agent_instructions = getattr(self, "system_prompt", "") or ""
            if agent_instructions:
                system_components.append(f"{agent_instructions}")

            # 2. Format Instructions
            format_instructions = getattr(self, "format_instructions", "") or ""
            if format_instructions:
                system_components.append(f"Format instructions: {format_instructions}")

            # 3. Schema Information from BaseModel
            if hasattr(self, "output_schema") and self.output_schema and len(self.output_schema) > 0:
                try:
                    processed_schema = self._preprocess_schema(self.output_schema)
                    output_model = build_model_from_schema(processed_schema)
                    schema_dict = output_model.model_json_schema()
                    schema_info = (
                        "You are given some text that may include format instructions, "
                        "explanations, or other content alongside a JSON schema.\n\n"
                        "Your task:\n"
                        "- Extract only the JSON schema.\n"
                        "- Return it as valid JSON.\n"
                        "- Do not include format instructions, explanations, or extra text.\n\n"
                        "Input:\n"
                        f"{json.dumps(schema_dict, indent=2)}\n\n"
                        "Output (only JSON schema):"
                    )
                    system_components.append(schema_info)
                except (ValidationError, ValueError, TypeError, KeyError) as e:
                    await logger.aerror(f"Could not build schema for prompt: {e}", exc_info=True)

            # Combine all components
            combined_instructions = "\n\n".join(system_components) if system_components else ""
            llm_model, self.chat_history, self.tools = await self.get_agent_requirements()
            self.set(
                llm=llm_model,
                tools=self.tools or [],
                chat_history=self.chat_history,
                input_value=self.input_value,
                system_prompt=combined_instructions,
            )

            # Create and run structured chat agent
            try:
                structured_agent = self.create_agent_runnable()
            except (NotImplementedError, ValueError, TypeError) as e:
                await logger.aerror(f"Error with structured chat agent: {e}")
                raise
            try:
                result = await self.run_agent(structured_agent)
            except (
                ExceptionWithMessageError,
                ValueError,
                TypeError,
                RuntimeError,
            ) as e:
                await logger.aerror(f"Error with structured agent result: {e}")
                raise
            # Extract content from structured agent result
            if hasattr(result, "content"):
                content = result.content
            elif hasattr(result, "text"):
                content = result.text
            else:
                content = str(result)

        except (
            ExceptionWithMessageError,
            ValueError,
            TypeError,
            NotImplementedError,
            AttributeError,
        ) as e:
            await logger.aerror(f"Error with structured chat agent: {e}")
            # Fallback to regular agent
            content_str = "No content returned from agent"
            return Data(data={"content": content_str, "error": str(e)})

        # Process with structured output validation
        try:
            structured_output = await self.build_structured_output_base(content)

            # Handle different output formats
            if isinstance(structured_output, list) and structured_output:
                if len(structured_output) == 1:
                    return Data(data=structured_output[0])
                return Data(data={"results": structured_output})
            if isinstance(structured_output, dict):
                return Data(data=structured_output)
            return Data(data={"content": content})

        except (ValueError, TypeError) as e:
            await logger.aerror(f"Error in structured output processing: {e}")
            return Data(data={"content": content, "error": str(e)})

    async def get_memory_data(self):
        # TODO: This is a temporary fix to avoid message duplication. We should develop a function for this.
        messages = (
            await MemoryComponent(**self.get_base_args())
            .set(
                session_id=self.graph.session_id,
                context_id=self.context_id,
                order="Ascending",
                n_messages=self.n_messages,
            )
            .retrieve_messages()
        )
        return [
            message for message in messages if getattr(message, "id", None) != getattr(self.input_value, "id", None)
        ]

    async def get_llm(self):
        if not isinstance(self.agent_llm, str):
            return self.agent_llm, None

        try:
            provider_info = MODEL_PROVIDERS_DICT.get(self.agent_llm)
            if not provider_info:
                msg = f"Invalid model provider: {self.agent_llm}"
                raise ValueError(msg)

            component_class = provider_info.get("component_class")
            display_name = component_class.display_name
            inputs = provider_info.get("inputs")
            prefix = provider_info.get("prefix", "")

            return self._build_llm_model(component_class, inputs, prefix), display_name

        except (AttributeError, ValueError, TypeError, RuntimeError) as e:
            await logger.aerror(f"Error building {self.agent_llm} language model: {e!s}")
            msg = f"Failed to initialize language model: {e!s}"
            raise ValueError(msg) from e

    def _build_llm_model(self, component, inputs, prefix=""):
        model_kwargs = {}
        for input_ in inputs:
            if hasattr(self, f"{prefix}{input_.name}"):
                model_kwargs[input_.name] = getattr(self, f"{prefix}{input_.name}")
        return component.set(**model_kwargs).build_model()

    def set_component_params(self, component):
        provider_info = MODEL_PROVIDERS_DICT.get(self.agent_llm)
        if provider_info:
            inputs = provider_info.get("inputs")
            prefix = provider_info.get("prefix")
            # Filter out json_mode and only use attributes that exist on this component
            model_kwargs = {}
            for input_ in inputs:
                if hasattr(self, f"{prefix}{input_.name}"):
                    model_kwargs[input_.name] = getattr(self, f"{prefix}{input_.name}")

            return component.set(**model_kwargs)
        return component

    def delete_fields(self, build_config: dotdict, fields: dict | list[str]) -> None:
        """Delete specified fields from build_config."""
        for field in fields:
            if build_config is not None and field in build_config:
                build_config.pop(field, None)

    def update_input_types(self, build_config: dotdict) -> dotdict:
        """Update input types for all fields in build_config."""
        for key, value in build_config.items():
            if isinstance(value, dict):
                if value.get("input_types") is None:
                    build_config[key]["input_types"] = []
            elif hasattr(value, "input_types") and value.input_types is None:
                value.input_types = []
        return build_config

    async def update_build_config(
        self, build_config: dotdict, field_value: str, field_name: str | None = None
    ) -> dotdict:
        # Iterate over all providers in the MODEL_PROVIDERS_DICT
        # Existing logic for updating build_config
        if field_name in ("agent_llm",):
            build_config["agent_llm"]["value"] = field_value
            provider_info = MODEL_PROVIDERS_DICT.get(field_value)
            if provider_info:
                component_class = provider_info.get("component_class")
                if component_class and hasattr(component_class, "update_build_config"):
                    # Call the component class's update_build_config method
                    build_config = await update_component_build_config(
                        component_class, build_config, field_value, "model_name"
                    )

            provider_configs: dict[str, tuple[dict, list[dict]]] = {
                provider: (
                    MODEL_PROVIDERS_DICT[provider]["fields"],
                    [
                        MODEL_PROVIDERS_DICT[other_provider]["fields"]
                        for other_provider in MODEL_PROVIDERS_DICT
                        if other_provider != provider
                    ],
                )
                for provider in MODEL_PROVIDERS_DICT
            }
            if field_value in provider_configs:
                fields_to_add, fields_to_delete = provider_configs[field_value]

                # Delete fields from other providers
                for fields in fields_to_delete:
                    self.delete_fields(build_config, fields)

                # Add provider-specific fields
                if field_value == "OpenAI" and not any(field in build_config for field in fields_to_add):
                    build_config.update(fields_to_add)
                else:
                    build_config.update(fields_to_add)
                # Reset input types for agent_llm
                build_config["agent_llm"]["input_types"] = []
                build_config["agent_llm"]["display_name"] = "Model Provider"
            elif field_value == "connect_other_models":
                # Delete all provider fields
                self.delete_fields(build_config, ALL_PROVIDER_FIELDS)
                # # Update with custom component
                custom_component = DropdownInput(
                    name="agent_llm",
                    display_name="Language Model",
                    info="The provider of the language model that the agent will use to generate responses.",
                    options=[*MODEL_PROVIDERS_LIST],
                    real_time_refresh=True,
                    refresh_button=False,
                    input_types=["LanguageModel"],
                    placeholder="Awaiting model input.",
                    options_metadata=[MODELS_METADATA[key] for key in MODEL_PROVIDERS_LIST if key in MODELS_METADATA],
                    external_options={
                        "fields": {
                            "data": {
                                "node": {
                                    "name": "connect_other_models",
                                    "display_name": "Connect other models",
                                    "icon": "CornerDownLeft",
                                },
                            }
                        },
                    },
                )
                build_config.update({"agent_llm": custom_component.to_dict()})
            # Update input types for all fields
            build_config = self.update_input_types(build_config)

            # Validate required keys
            default_keys = [
                "code",
                "_type",
                "agent_llm",
                "tools",
                "input_value",
                "add_current_date_tool",
                "system_prompt",
                "agent_description",
                "max_iterations",
                "handle_parsing_errors",
                "verbose",
            ]
            missing_keys = [key for key in default_keys if key not in build_config]
            if missing_keys:
                msg = f"Missing required keys in build_config: {missing_keys}"
                raise ValueError(msg)
        if (
            isinstance(self.agent_llm, str)
            and self.agent_llm in MODEL_PROVIDERS_DICT
            and field_name in MODEL_DYNAMIC_UPDATE_FIELDS
        ):
            provider_info = MODEL_PROVIDERS_DICT.get(self.agent_llm)
            if provider_info:
                component_class = provider_info.get("component_class")
                component_class = self.set_component_params(component_class)
                prefix = provider_info.get("prefix")
                if component_class and hasattr(component_class, "update_build_config"):
                    # Call each component class's update_build_config method
                    # remove the prefix from the field_name
                    if isinstance(field_name, str) and isinstance(prefix, str):
                        field_name = field_name.replace(prefix, "")
                    build_config = await update_component_build_config(
                        component_class, build_config, field_value, "model_name"
                    )
        return dotdict({k: v.to_dict() if hasattr(v, "to_dict") else v for k, v in build_config.items()})

    async def _get_tools(self) -> list[Tool]:
        component_toolkit = get_component_toolkit()
        tools_names = self._build_tools_names()
        agent_description = self.get_tool_description()
        # TODO: Agent Description Depreciated Feature to be removed
        description = f"{agent_description}{tools_names}"

        tools = component_toolkit(component=self).get_tools(
            tool_name="Call_Agent",
            tool_description=description,
            # here we do not use the shared callbacks as we are exposing the agent as a tool
            callbacks=self.get_langchain_callbacks(),
        )
        if hasattr(self, "tools_metadata"):
            tools = component_toolkit(component=self, metadata=self.tools_metadata).update_tools_metadata(tools=tools)

        return tools
