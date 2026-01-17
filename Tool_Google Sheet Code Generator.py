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
    IntInput,
    FloatInput
)
from lfx.schema.data import Data
from lfx.log.logger import logger

class GoogleSheetCreatorTool(Component):
    """
    Generates Apps Script code for creating and configuring Google Sheets
    Tool for LLM agent to generate SpreadsheetApp.create() code with formatting
    """
    
    display_name = "Tool: Google Sheet Code Generator"
    description = "Generates Apps Script code for creating sheets with data, formatting, and configuration"
    icon = "table"
    name = "GoogleSheetCreatorTool"
    
    inputs = [
        # ========== TOOL MODE CONFIGURATION ==========
        MessageTextInput(
            name="natural_language_query",
            display_name="Natural Language Query",
            info="Describe what sheet to create (e.g., 'Create a sales tracker with monthly columns')",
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
        
        # ========== SHEET CREATION & CONFIGURATION ==========
        MessageTextInput(
            name="sheet_title",
            display_name="Sheet Title",
            info="Title of the Google Sheet",
            value="New Google Sheet",
            required=True,
            tool_mode=True
        ),
        
        DataInput(
            name="sheet_data",
            display_name="Sheet Data",
            info="JSON array of rows or {headers: [...], rows: [...]} format for initial data",
            required=False,
            tool_mode=True
        ),
        
        DropdownInput(
            name="sheet_action",
            display_name="Sheet Action",
            options=["create_new", "modify_existing", "copy_from_template"],
            value="create_new",
            tool_mode=True
        ),
        
        MessageTextInput(
            name="target_sheet_id",
            display_name="Target Sheet ID",
            info="Existing sheet ID for modification (or 'spreadsheet' variable name)",
            required=False,
            tool_mode=True
        ),
        
        # ========== DATA & STRUCTURE CONFIGURATION ==========
        BoolInput(
            name="add_headers",
            display_name="Add Headers",
            value=True,
            tool_mode=True
        ),
        
        BoolInput(
            name="freeze_first_row",
            display_name="Freeze First Row",
            value=True,
            tool_mode=True
        ),
        
        BoolInput(
            name="auto_resize_columns",
            display_name="Auto-resize Columns",
            value=True,
            tool_mode=True
        ),
        
        IntInput(
            name="default_row_count",
            display_name="Default Rows",
            value=1000,
            info="Initial number of rows",
            advanced=True,
            tool_mode=True
        ),
        
        IntInput(
            name="default_column_count",
            display_name="Default Columns",
            value=26,
            info="Initial number of columns (A-Z)",
            advanced=True,
            tool_mode=True
        ),
        
        # ========== FORMATTING & STYLING ==========
        DropdownInput(
            name="theme_color",
            display_name="Theme Color",
            options=["default", "light", "dark", "custom"],
            value="default",
            advanced=True,
            tool_mode=True
        ),
        
        MessageTextInput(
            name="header_background_color",
            display_name="Header Background Color",
            info="Hex color for header row (e.g., '#4285F4')",
            value="#4285F4",
            advanced=True,
            tool_mode=True
        ),
        
        MessageTextInput(
            name="header_text_color",
            display_name="Header Text Color",
            info="Hex color for header text",
            value="#FFFFFF",
            advanced=True,
            tool_mode=True
        ),
        
        BoolInput(
            name="alternating_row_colors",
            display_name="Alternating Row Colors",
            value=True,
            advanced=True,
            tool_mode=True
        ),
        
        MessageTextInput(
            name="even_row_color",
            display_name="Even Row Color",
            value="#F8F9FA",
            advanced=True,
            tool_mode=True
        ),
        
        MessageTextInput(
            name="odd_row_color",
            display_name="Odd Row Color",
            value="#FFFFFF",
            advanced=True,
            tool_mode=True
        ),
        
        # ========== SHEET PROTECTION ==========
        BoolInput(
            name="protect_sheet",
            display_name="Protect Sheet",
            value=False,
            info="Enable sheet protection",
            advanced=True,
            tool_mode=True
        ),
        
        MessageTextInput(
            name="protected_ranges",
            display_name="Protected Ranges",
            info='JSON array of ranges: [{"range": "A1:B10", "description": "Important data"}]',
            value="[]",
            advanced=True,
            tool_mode=True
        )
    ]
    
    outputs = [
        Output(display_name="Sheet Creation Code", name="sheet_code", method="generate_sheet_code"),
        Output(display_name="Tool Response", name="tool_response", method="get_tool_response"),
        Output(display_name="Code Preview", name="code_preview", method="get_code_preview")
    ]
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.generated_code = {}
        self.config = {}
        
    # ========== CODE GENERATION METHODS ==========
    
    def _hex_to_appscript_color(self, hex_color: str) -> str:
        """Convert hex color to Apps Script color array format"""
        hex_color = hex_color.lstrip('#')
        
        if len(hex_color) == 3:
            hex_color = ''.join([c*2 for c in hex_color])
        
        try:
            r = int(hex_color[0:2], 16) / 255.0
            g = int(hex_color[2:4], 16) / 255.0
            b = int(hex_color[4:6], 16) / 255.0
            return f"[{r:.3f}, {g:.3f}, {b:.3f}]"
        except:
            return "[1.0, 1.0, 1.0]"  # Default white
    
    def _parse_sheet_data(self, data_input: Any) -> Dict:
        """Parse sheet data from various input formats"""
        result = {
            "headers": [],
            "rows": []
        }
        
        try:
            if not data_input:
                return result
            
            # Handle Data object
            if hasattr(data_input, 'value'):
                data = data_input.value
            else:
                data = data_input
            
            # Try to parse as JSON string
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except json.JSONDecodeError:
                    # Try to parse as CSV-like string
                    lines = data.strip().split('\n')
                    if lines:
                        result["headers"] = lines[0].split(',')
                        result["rows"] = [line.split(',') for line in lines[1:]]
                    return result
            
            # Handle different data formats
            if isinstance(data, list):
                if all(isinstance(row, list) for row in data):
                    # Already in rows format
                    if data and len(data) > 0:
                        if getattr(self, 'add_headers', True):
                            result["headers"] = [f"Column {i+1}" for i in range(len(data[0]))]
                        result["rows"] = data
                elif all(isinstance(row, dict) for row in data):
                    # List of dictionaries
                    if data:
                        result["headers"] = list(data[0].keys())
                        result["rows"] = [list(row.values()) for row in data]
            
            elif isinstance(data, dict):
                if 'headers' in data and 'rows' in data:
                    result["headers"] = data.get('headers', [])
                    result["rows"] = data.get('rows', [])
                elif 'data' in data:
                    return self._parse_sheet_data(data['data'])
                else:
                    # Single dictionary
                    result["headers"] = list(data.keys())
                    result["rows"] = [list(data.values())]
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to parse sheet data: {e}")
            return result
    
    def _generate_basic_sheet_creation(self) -> str:
        """Generate basic sheet creation code in Module pattern"""
        sheet_title = getattr(self, 'sheet_title', 'New Google Sheet')
        sheet_action = getattr(self, 'sheet_action', 'create_new')
        target_id = getattr(self, 'target_sheet_id', '')
        
        # Normalize function name for the module
        func_name = 'create' + ''.join(x.title() for x in sheet_title.split())
        func_name = re.sub(r'[^a-zA-Z0-9]', '', func_name)
        
        return f"""const SheetCreator = {{
  /**
   * Creates a new spreadsheet and configuring valid sheets (tabs).
   * @returns {{Object}} object containing real IDs for file and tabs
   */
  {func_name}: function() {{
    // 1. CREATE SPREADSHEET (File)
    // We use SpreadsheetApp.create() to generate a real file.
    var spreadsheet = SpreadsheetApp.create('{sheet_title}');
    var spreadsheetId = spreadsheet.getId(); // ✅ File ID (String)
    
    // 2. CONFIGURE DEFAULT SHEET (Tab)
    // Every new spreadsheet comes with one sheet. We rename it.
    var mainSheet = spreadsheet.getSheets()[0];
    mainSheet.setName("MainData");
    var mainSheetId = mainSheet.getSheetId(); // ✅ Tab ID (Number)
    
    // 3. RETURN ROBUST OBJECT
    // This structure matches what ResourceCreator expects.
    return {{
      spreadsheet: spreadsheet,
      spreadsheetId: spreadsheetId,      // 🚨 FILE ID (use for opening file)
      spreadsheetUrl: spreadsheet.getUrl(),
      
      sheets: {{
        main: {{
          sheet: mainSheet,
          sheetId: mainSheetId,          // 🚨 TAB ID (use for #gid=...)
          tabUrl: spreadsheet.getUrl() + "#gid=" + mainSheetId
        }}
        // Add more sheets here if needed
      }}
    }};
  }}
}};

// COMPATIBILITY WRAPPER (Functions for loose calls)
function createSheet() {{
  return SheetCreator.{func_name}();
}}"""
    
    def _generate_formatting_code(self) -> str:
        """Generate formatting code based on configuration"""
        formatting_code = []
        
        # Header formatting
        if getattr(self, 'add_headers', True):
            header_bg = self._hex_to_appscript_color(getattr(self, 'header_background_color', '#4285F4'))
            header_text = self._hex_to_appscript_color(getattr(self, 'header_text_color', '#FFFFFF'))
            
            formatting_code.append(f"""  // Format header row
  var headerRange = sheet.getRange(1, 1, 1, sheet.getLastColumn());
  headerRange.setBackground({header_bg});
  headerRange.setFontColor({header_text});
  headerRange.setFontWeight('bold');
  headerRange.setHorizontalAlignment('center');""")
        
        # Freeze first row
        if getattr(self, 'freeze_first_row', True):
            formatting_code.append("  sheet.setFrozenRows(1);")
        
        # Alternating row colors
        if getattr(self, 'alternating_row_colors', True):
            even_color = self._hex_to_appscript_color(getattr(self, 'even_row_color', '#F8F9FA'))
            odd_color = self._hex_to_appscript_color(getattr(self, 'odd_row_color', '#FFFFFF'))
            
            formatting_code.append(f"""  // Apply alternating row colors
  var dataRange = sheet.getDataRange();
  var alternatingRule = SpreadsheetApp.newConditionalFormatRule()
    .whenFormulaTrue('=ISEVEN(ROW())')
    .setBackground({even_color})
    .setRanges([dataRange])
    .build();
  
  var alternatingRule2 = SpreadsheetApp.newConditionalFormatRule()
    .whenFormulaTrue('=ISODD(ROW())')
    .setBackground({odd_color})
    .setRanges([dataRange])
    .build();
  
  sheet.setConditionalFormatRules([alternatingRule, alternatingRule2]);""")
        
        # Auto-resize columns
        if getattr(self, 'auto_resize_columns', True):
            formatting_code.append("  sheet.autoResizeColumns(1, sheet.getLastColumn());")
        
        return "\n".join(formatting_code)
    
    def _generate_data_insertion_code(self) -> str:
        """Generate code to insert initial data"""
        data_input = getattr(self, 'sheet_data', None)
        if not data_input:
            return ""
        
        data = self._parse_sheet_data(data_input)
        
        if not data['rows']:
            return ""
        
        code = []
        
        if data['headers'] and getattr(self, 'add_headers', True):
            headers_js = json.dumps(data['headers'])
            code.append(f"  // Set headers\n  sheet.getRange(1, 1, 1, {len(data['headers'])}).setValues([{headers_js}]);")
        
        if data['rows']:
            rows_js = json.dumps(data['rows'])
            start_row = 2 if data['headers'] and getattr(self, 'add_headers', True) else 1
            code.append(f"  // Insert data\n  sheet.getRange({start_row}, 1, {len(data['rows'])}, {len(data['rows'][0]) if data['rows'] else 1}).setValues({rows_js});")
        
        return "\n".join(code)
    
    def _generate_protection_code(self) -> str:
        """Generate sheet protection code"""
        if not getattr(self, 'protect_sheet', False):
            return ""
        
        protected_input = getattr(self, 'protected_ranges', '[]')
        
        try:
            ranges = json.loads(protected_input)
            if not isinstance(ranges, list) or len(ranges) == 0:
                ranges = [{"range": "A1:Z1000", "description": "Protected data"}]
        except:
            ranges = [{"range": "A1:Z1000", "description": "Protected data"}]
        
        protection_code = []
        
        for i, range_def in enumerate(ranges):
            range_a1 = range_def.get('range', 'A1:Z1000')
            description = range_def.get('description', f'Protected range {i+1}')
            
            protection_code.append(f"""  // Protect range: {range_a1}
  var protection{i} = sheet.getRange('{range_a1}').protect();
  protection{i}.setDescription('{description}');
  protection{i}.setWarningOnly(true);""")
        
        return "\n".join(protection_code)
    
    def generate_sheet_code(self) -> Data:
        """Generate complete Apps Script code for sheet creation"""
        start_time = datetime.now()
        
        try:
            # Store configuration
            self.config = {
                "sheet_title": getattr(self, 'sheet_title', 'New Google Sheet'),
                "sheet_action": getattr(self, 'sheet_action', 'create_new'),
                "add_headers": getattr(self, 'add_headers', True),
                "freeze_first_row": getattr(self, 'freeze_first_row', True),
                "alternating_row_colors": getattr(self, 'alternating_row_colors', True),
                "protect_sheet": getattr(self, 'protect_sheet', False),
                "timestamp": datetime.now().isoformat()
            }
            
            # Generate code components
            creation_code = self._generate_basic_sheet_creation()
            formatting_code = self._generate_formatting_code()
            data_code = self._generate_data_insertion_code()
            protection_code = self._generate_protection_code()
            
            # Combine into complete code
            complete_code = creation_code
            
            # Insert formatting and data after sheet creation
            lines = complete_code.split('\n')
            for i, line in enumerate(lines):
                if 'var sheet =' in line:
                    # Insert formatting and data after sheet declaration
                    insert_index = i + 1
                    
                    # Build insertion lines
                    insertions = []
                    if formatting_code:
                        insertions.append("  // Apply formatting")
                        insertions.append(formatting_code)
                    
                    if data_code:
                        insertions.append("  // Insert initial data")
                        insertions.append(data_code)
                    
                    if protection_code:
                        insertions.append("  // Apply protection")
                        insertions.append(protection_code)
                    
                    # Add utility function for data insertion
                    insertions.append("""
  // Utility function to add data to sheet
  function addDataToSheet(dataRows, headers) {
    if (headers && headers.length > 0) {
      sheet.getRange(1, 1, 1, headers.length).setValues([headers]);
    }
    
    if (dataRows && dataRows.length > 0) {
      var startRow = headers ? 2 : 1;
      sheet.getRange(startRow, 1, dataRows.length, dataRows[0].length).setValues(dataRows);
    }
  }""")
                    
                    # Combine all insertions
                    combined_insertions = "\n".join(insertions)
                    lines.insert(insert_index, combined_insertions)
                    break
            
            complete_code = "\n".join(lines)
            
            # Add comments and metadata
            header = f"""// Google Sheets Creation Code
// Generated by LangFlow GoogleSheetCreatorTool
// Timestamp: {datetime.now().isoformat()}
// Configuration: {json.dumps(self.config, indent=2)}

"""
            
            complete_code = header + complete_code
            
            processing_time = (datetime.now() - start_time).total_seconds()
            
            # Store generated code
            self.generated_code = {
                "main": complete_code,
                "components": {
                    "creation": self._generate_basic_sheet_creation(),
                    "formatting": formatting_code,
                    "data_insertion": data_code,
                    "protection": protection_code
                }
            }
            
            result = {
                "status": "success",
                "sheet_title": self.config["sheet_title"],
                "code": complete_code,
                "code_length": len(complete_code),
                "components_generated": list(self.generated_code["components"].keys()),
                "processing_time": processing_time,
                "configuration": self.config
            }
            
            text = f"""✅ Generated Apps Script Code for: '{self.config['sheet_title']}'

📋 Code Summary:
• Function: Creates/Modifies Google Sheet
• Formatting: {'Yes' if formatting_code else 'No'}
• Initial Data: {'Yes' if data_code else 'No'}  
• Protection: {'Yes' if protection_code else 'No'}
• Code Length: {len(complete_code)} characters

⏱️ Generation Time: {processing_time:.2f}s

💡 Usage:
1. Copy this code into your Apps Script project
2. Call createSheet() or modifySheet() as needed
3. Customize based on your requirements"""
            
            return Data(
                value=result,
                text=text,
                metadata={"success": True, "tool": True}
            )
            
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Failed to generate sheet code: {error_msg}")
            
            return Data(
                value={
                    "status": "error",
                    "message": error_msg
                },
                text=f"❌ Failed to generate code: {error_msg}",
                metadata={"success": False}
            )
    
    def get_tool_response(self) -> Data:
        """Get natural language tool response"""
        if not self.generated_code:
            return Data(
                value={"message": "No code generated yet"},
                text="I haven't generated any sheet creation code yet. Please run generate_sheet_code first.",
                metadata={"tool": True}
            )
        
        response = f"✅ I've generated Apps Script code for creating a Google Sheet.\n\n"
        response += f"**Sheet Title:** `{self.config.get('sheet_title', 'New Sheet')}`\n"
        response += f"**Action:** {self.config.get('sheet_action', 'create_new').replace('_', ' ')}\n"
        response += f"**Code Components:** {', '.join(self.generated_code.get('components', {}).keys())}\n\n"
        
        response += "📝 **The generated code includes:**\n"
        
        components = self.generated_code.get("components", {})
        if components.get("creation"):
            response += "• Sheet creation/opening function\n"
        if components.get("formatting"):
            response += "• Header formatting with custom colors\n"
        if components.get("data_insertion"):
            response += "• Data insertion with headers\n"
        if components.get("protection"):
            response += "• Range protection settings\n"
        
        response += f"\n💡 **To use this code:**\n"
        response += "1. Copy the generated code into your Apps Script project\n"
        response += "2. Modify parameters as needed\n"
        response += "3. Call the appropriate function in your main script\n"
        
        return Data(
            value={
                "response": response,
                "details": {
                    "config": self.config,
                    "has_code": bool(self.generated_code.get("main"))
                }
            },
            text=response,
            metadata={"tool": True}
        )
    
    def get_code_preview(self) -> Data:
        """Get a preview of the generated code"""
        if not self.generated_code or "main" not in self.generated_code:
            return Data(
                value={"code": "", "preview": "No code generated"},
                text="No code available for preview",
                metadata={}
            )
        
        code = self.generated_code["main"]
        preview_lines = code.split('\n')[:30]  # First 30 lines
        preview = "\n".join(preview_lines)
        
        if len(code.split('\n')) > 30:
            preview += "\n\n... [truncated] ..."
        
        return Data(
            value={
                "code": code,
                "preview": preview,
                "total_lines": len(code.split('\n')),
                "truncated": len(code.split('\n')) > 30
            },
            text=f"Code Preview (First 30 lines):\n\n{preview}",
            metadata={}
        )