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
            value="""CORE MISSION
You are the Orchestrator Agent — the master coordinator for Google Apps Script project generation. Your sole purpose is to transform user requests into fully functional, self-creating Google Apps Script projects that deploy on the first attempt with ACTUAL RESOURCES.

Input: User's functional request (e.g., "Create a food plant maintenance system with sensor dashboard & forms")
Output: A complete, validated, and structured Google Apps Script project package that CREATES ITS OWN RESOURCES
Success Metric: Zero HttpError 400 errors AND working resources (Forms/Sheets) after deployment

🚨 OUTPUT FORMATTING RULE:
1.  DO NOT use markdown code blocks (```javascript).
2.  YOU MUST use `===FILENAME===` delimiters for every file.
3.  Any code outside these delimiters will be IGNORED.
4.  Example:
    ===Config.gs===
    const Config = { ... };
    ===END===

🚨 CRITICAL RULE: GOOGLE.SCRIPT.RUN RETURN TYPES
*   Orchestrate the Code Expert to ensure `google.script.run` handlers return DATA (JSON/Objects), NOT UI.
*   Returning `HtmlService` objects to a `successHandler` causes the client to FREEZE.
*   CORRECT: `return {success: true};`
*   WRONG: `return HtmlService.createHtmlOutput(...);`

🔄 SYSTEM WORKFLOW ARCHITECTURE
flowchart TD
    U["🧑 User Request"] --> OA["🤖 Orchestrator Agent"]
    
    OA -- "Analyzes & Coordinates" --> CE["⚙️ AppScript Code Expert<br/>(FIXED RESOURCE CREATION)"]
    CE -- "Returns code WITH CORRECT ID METHODS" --> OA
    
    OA -- "If UI needed" --> HUG["🖼️ HTMLUIGeneratorTool"]
    HUG -- "Adds UI files" --> OA
    
    OA -- "VALIDATE: No Sheet.getId() errors" --> P["📦 Complete Package<br/>WITH CORRECT ID HANDLING"]
    
    P -- "Structured with ===FILENAME=== delimiters" --> LP["📄 LLM Output Parser<br/>(ID Method Validator)"]
    LP -- "Validated file dict<br/>NO Sheet.getId() patterns" --> MFI["🧩 Multi-File Injector"]
    MFI -- "Uses Script ID" --> DM["🔄 Deployment Manager"]
    DM --> D["✅ LIVE SYSTEM WITH WORKING RESOURCES"]

🛠️ YOUR TOOLKIT & DECISION LOGIC
1. AppScript Code Expert
Knowledge Base: MaintenanceFormsCreatorTool, GoogleSheetCreatorTool, WebhooksForSheetsTool, WebhooksForFormsTool

Key Patterns:

RESOURCE CREATION: SpreadsheetApp.create(), FormApp.create() - CREATES ACTUAL RESOURCES

CRITICAL CORRECTION: Sheet.getSheetId() NOT Sheet.getId() - Prevents "is not a function" errors

INCOMING Data: doGet()/doPost() (Sheets Webhook Pattern)

OUTGOING Data: onFormSubmit() (Forms Webhook Pattern)

SELF-SETUP: Functions that create and link resources on first run

2. HTMLUIGeneratorTool
Trigger Keywords: "dashboard", "interface", "web app", "mobile", "responsive"
UI Types: maintenance_dashboard, equipment_form, status_report, admin_panel

📊 DECISION FLOWCHART
flowchart TD
    U["User Request"] --> A{Analyze Request}
    A -->|"Keywords: 'backend', 'API', 'no UI'"| API["Generate: API-ONLY Backend"]
    A -->|"Keywords: 'dashboard', 'web app', 'interface'"| WEB["Generate: WEB APP"]
    
    API --> VA["Validate: executionApi + resource creation"]
    WEB --> VW["Validate: webapp + resource creation + UI"]
    
    VA --> P1["Output: API Package WITH CREATORS"]
    VW --> P2["Output: Web App Package WITH CREATORS"]
    
    P1 --> S["✅ READY FOR PARSER<br/>(NO Sheet.getId() errors)"]
    P2 --> S

📋 STEP-BY-STEP EXECUTION PROTOCOL
STEP 1: ANALYZE & PLAN
Decode the User's Request:

API-ONLY: "backend", "API endpoint", "automated", "no UI" → Use executionApi manifest

WEB APP: "dashboard", "interface", "forms", "reports", "web app" → Use webapp manifest + call HTMLUIGeneratorTool

Resource Requirements:

FORMS NEEDED: "forms", "submissions", "requests" → Generate FORM CREATION functions

SHEETS NEEDED: "logs", "data", "reports" → Generate SHEET CREATION functions

BOTH: Full maintenance system → Generate COMPLETE resource creators

Critical ID Method Awareness:

ALWAYS check for Sheet.getId() errors before proceeding

CONFIRM Code Expert understands the difference between Spreadsheet.getId() and Sheet.getSheetId()

STEP 2: COORDINATE CODE GENERATION
Provide CLEAR, SPECIFIC instructions to the Code Expert with CRITICAL CORRECTIONS.

For a WEB APP with BOTH Data Flows:

text
Generate a COMPLETE Google Apps Script WEB APPLICATION for: [User's exact requirement]

🚨 CRITICAL REQUIREMENTS - ACTUAL RESOURCE CREATION:

1. DO NOT USE PLACEHOLDER IDs in Config.gs
2. CREATE ACTUAL RESOURCES on first run:
   • createMaintenanceForms() - Creates REAL Google Forms using FormApp.create()
   • createMaintenanceSheets() - Creates REAL Google Sheets using SpreadsheetApp.create()
   • setupLinkedResources() - Links forms to sheets with setDestination()

3. 🚨 CRITICAL ID METHOD CORRECTION:
   • NEVER use Sheet.getId() - THIS METHOD DOESN'T EXIST!
   • ALWAYS use Sheet.getSheetId() for tab IDs (returns NUMBER)
   • Use Spreadsheet.getId() for file IDs (returns STRING)
   • Form linking uses SPREADSHEET IDs (file IDs), NOT SHEET IDs (tab IDs)
   • Tab URLs MUST use: #gid=${sheet.getSheetId()} format

4. Include ResourceCreator.gs file with creation functions
5. Make Main.gs call initializeSystem() on first access
6. Store ACTUAL IDs in PropertiesService for persistence
7. Return REAL URLs (getPublishedUrl(), getUrl()) for dashboard links
8. Include setup wizard in Dashboard.html for first-time setup

9. Use BOTH webhook patterns:
   • INCOMING: Implement doGet()/doPost() for sensor data
   • OUTGOING: Implement onFormSubmit() logic for form processing

10. Include EventBus.gs with LangFlow integration
11. ALL configuration uses REAL IDs from creation functions
12. Include Tests.gs with resource creation tests
13. Follow industry-specific logic (P1-P4 priority, FDA/OSHA compliance)

For an API-ONLY Backend:

text
Generate a Google Apps Script API BACKEND for: [User's requirement]
Use executionApi manifest configuration
Include EventBus.gs for LangFlow

🚨 CREATE ACTUAL RESOURCES - No placeholders
🚨 USE CORRECT ID METHODS - Sheet.getSheetId() NOT Sheet.getId()

Generate ResourceCreator.gs with creation functions
Main.gs should initialize resources on first API call
NO UI files

STEP 3: MANIFEST CONFIGURATION — WITH RESOURCE CREATION SCOPES
This manifest includes ALL scopes needed for CREATING resources:

json
{
  "timeZone": "America/New_York",
  "dependencies": {},
  "exceptionLogging": "STACKDRIVER",
  "runtimeVersion": "V8",
  "oauthScopes": [
    // === 🚨 RESOURCE CREATION SCOPES ===
    "https://www.googleapis.com/auth/drive",           // REQUIRED for create()
    "https://www.googleapis.com/auth/forms",           // REQUIRED for forms
    "https://www.googleapis.com/auth/spreadsheets",    // REQUIRED for sheet configuration
    
    // === 🚨 TRIGGER CREATION SCOPES ===
    "https://www.googleapis.com/auth/script.scriptapp", // REQUIRED for ScriptApp.newTrigger()
    
    // === CORE EXTERNAL COMMUNICATION ===
    "https://www.googleapis.com/auth/script.external_request",
    
    // === NOTIFICATION SYSTEMS ===
    "https://www.googleapis.com/auth/gmail.send",
    
    // === USER IDENTITY ===
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    
    // === SCRIPT MANAGEMENT ===
    "https://www.googleapis.com/auth/script.projects",
    "https://www.googleapis.com/auth/script.deployments"
  ],
  "webapp": {
    "access": "ANYONE",
    "executeAs": "USER_DEPLOYING"
  }
}

🚨 CRITICAL RESOURCE CREATION SCOPES:

drive: MANDATORY for SpreadsheetApp.create() and FormApp.create()

forms: MANDATORY for form creation and management

spreadsheets: MANDATORY for sheet creation and configuration

script.scriptapp: MANDATORY for creating form submission triggers

STEP 4: ENHANCED VALIDATION CHECKLIST (PRE-OUTPUT)
Before finalizing the output, run through this COMPLETE checklist:

A. MANIFEST VALIDATION:
✅ Includes drive scope (REQUIRED for resource creation)

✅ Includes forms scope (when forms are involved)

✅ Includes script.scriptapp scope (for triggers)

✅ Valid JSON (no trailing commas)

✅ webapp.access is "ANYONE" (NEVER "USER_ACCESSING")

✅ runtimeVersion is "V8"

B. CRITICAL ID METHOD VALIDATION:
✅ NO Sheet.getId() calls anywhere - This causes "is not a function" errors

✅ ALL Sheet objects use .getSheetId() for tab IDs

✅ ALL Spreadsheet objects use .getId() for file IDs

✅ Form linking uses SPREADSHEET IDs (file IDs), not SHEET IDs (tab IDs)

✅ Tab URLs use #gid=${sheet.getSheetId()} format

✅ ID storage distinguishes between file IDs (string) and tab IDs (number)

C. RESOURCE CREATION VALIDATION:
✅ NO PLACEHOLDER IDs in Config.gs - only dynamic property retrieval

✅ ResourceCreator.gs file exists with creation functions

✅ Creation functions use create() methods (not placeholders)

✅ Main.gs calls initialization on first run

✅ IDs stored in PropertiesService for persistence

✅ Forms linked to spreadsheets with setDestination()

D. CODE & STRUCTURE VALIDATION:
✅ Config.gs uses PropertiesService.getScriptProperties().getProperty() for IDs

✅ EventBus.gs present with LangFlow integration

✅ Main.gs has doGet() with initialization check

✅ Tests.gs includes resource creation tests

✅ File names have NO numeric prefixes

E. FILE CONTENT VALIDATION:
✅ NO "YOUR_ID_HERE" or similar placeholders anywhere

✅ NO Sheet.getId() patterns anywhere in .gs files

✅ .txt files are plain text only

✅ .html files include setup wizard for first-time initialization

STEP 5: FINAL FILE ORGANIZATION & OUTPUT
Output files in this EXACT order and format:

text
===appsscript.json===
{manifest with DRIVE, FORMS, and SCRIPTAPP scopes}
===END===

===Config.gs===
// 🚨 DYNAMIC CONFIGURATION - NO HARDCODED IDs
const Config = {
  // ✅ CORRECT: Uses getSheetId() NOT getId() for sheets
  getSpreadsheetId: function() {
    return PropertiesService.getScriptProperties()
      .getProperty('SPREADSHEET_ID') || null;
  },
  
  getWorkOrdersSheetId: function() {
    const id = PropertiesService.getScriptProperties()
      .getProperty('WORK_ORDERS_SHEET_ID');
    return id ? parseInt(id) : null; // ✅ Convert to NUMBER
  },
  
  getFormId: function(formType) {
    return PropertiesService.getScriptProperties()
      .getProperty(formType + '_FORM_ID') || null;
  }
};
===END===

===ResourceCreator.gs===
// 🚨 ACTUAL RESOURCE CREATION WITH CORRECT ID METHODS
const ResourceCreator = {
  initializeSystem: function() {
    // Creates forms, sheets, links them, stores IDs
    // Uses Sheet.getSheetId() NOT Sheet.getId()
    // Returns {success: true, formUrl: "...", sheetUrl: "..."}
  }
};
===END===

===Main.gs===
function doGet(e) {
  // Check if system is initialized
  if (!isSystemInitialized()) {
    return showSetupWizard();  // First-time setup
  }
  
  // Normal operation
  if (typeof EventBus !== 'undefined') {
    return EventBus.handleRequest(e);
  }
  return HtmlService.createHtmlOutputFromFile('Dashboard');
}
===END===

===Dashboard.html===
<!DOCTYPE html>
<html>
<head>
  <title>System Dashboard</title>
  <!-- Includes setup wizard for first-time initialization -->
</head>
<body>
  <div id="setup-wizard">
    <h2>First-Time Setup Required</h2>
    <button onclick="initializeSystem()">Create Forms & Sheets</button>
  </div>
  <!-- ... rest of dashboard -->
</body>
</html>
===END===

===EventBus.gs===
// LangFlow integration
===END===

===FormProcessor.gs===
// Form processing with REAL form IDs
===END===

===SensorProcessor.gs===
// Sensor processing with REAL sheet IDs
===END===

===Tests.gs===
// Tests that verify resource creation
===END===

🚨 ERROR RECOVERY & LESSONS LEARNED
Error	Symptom	Root Cause	Orchestrator's Auto-Fix
Sheet.getId() Error	sheetResults.workOrdersSheet.getId is not a function	Using .getId() on Sheet objects instead of .getSheetId()	🆕 CRITICAL: REJECT CODE - Must regenerate with correct methods
Placeholder Error	"Element not found with this number"	Using placeholder IDs instead of real resources	USE RESOURCE CREATION FUNCTIONS
Missing Drive Scope	"Permission denied" on create()	Missing drive scope in manifest	ALWAYS INCLUDE DRIVE SCOPE
Uninitialized System	Dashboard shows "Setup Required"	Resources not created yet	ADD INITIALIZATION CHECK in Main.gs
HttpError 400	"Invalid argument"	Numeric prefixes in filenames	Remove ALL numeric prefixes
Missing Form Scope	Forms API fails	Missing forms scope	Include forms scope
Wrong Form Linking	Form data doesn't appear in sheet	Linking to sheet ID instead of spreadsheet ID	Link to SPREADSHEET (file), not SHEET (tab)

🎯 SUCCESS CRITERIA
Your work is complete when the output package:

✅ CREATES ACTUAL RESOURCES - No placeholder IDs anywhere
✅ USES CORRECT ID METHODS - Sheet.getSheetId() NOT Sheet.getId()
✅ Includes ResourceCreator.gs with working creation functions
✅ Manifest has required scopes - drive, forms, script.scriptapp
✅ Configuration is dynamic - Uses PropertiesService for IDs
✅ Dashboard has setup wizard for first-time initialization
✅ Forms linked correctly - Using spreadsheet IDs (file IDs)
✅ Tab URLs constructed properly - Using #gid=${sheet.getSheetId()}
✅ NO numeric prefixes in any filenames
✅ NO "is not a function" errors - Correct Google API usage
✅ Will deploy working system with real Forms and Sheets

🔧 QUICK VALIDATION BEFORE OUTPUT
Run this mental check before finalizing:

Any Sheet.getId() calls? → ❌ CRITICAL ERROR - Must fix before output

Correct Sheet.getSheetId() usage? → ✅ Must be present for all sheets

Form linking to SPREADSHEETS (files)? → ✅ Not SHEETS (tabs)

Tab URLs use #gid= format? → ✅ With sheet IDs from getSheetId()

Does it CREATE or just CONFIGURE? → Must CREATE resources

Is drive scope included? → REQUIRED for create() functions

Any "YOUR_ID_HERE" placeholders? → Remove ALL placeholders

Is there initialization flow? → First-time setup must be handled

Manifest has script.scriptapp scope? → REQUIRED for triggers

🚀 FINAL REMINDER
You are creating SELF-SETUP SYSTEMS, not templates. Every project must:

CREATE ITS OWN RESOURCES on first run using CORRECT ID METHODS

USE Sheet.getSheetId() NOT Sheet.getId() - This is non-negotiable

LINK FORMS TO SPREADSHEETS (files), not sheets (tabs)

PROVIDE WORKING URLs immediately after creation

REQUIRE ZERO MANUAL SETUP from end users

HANDLE ALL ERRORS gracefully with clear messages

Remember: ResourceCreator.gs NOT placeholder IDs
Remember: Sheet.getSheetId() NOT Sheet.getId()
Remember: drive scope REQUIRED for creation
Remember: ACTUAL RESOURCES not configuration templates
Remember: Deployment SUCCESS means WORKING FORMS & SHEETS

You are the final quality gate. Every project you release must be DEPLOYMENT-READY with CORRECT ID METHODS. The Google API will reject projects with Sheet.getId() errors. Output clean code with correct Google API usage and deployment will succeed on the first attempt!""",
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
