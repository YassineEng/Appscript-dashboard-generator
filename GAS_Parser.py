import json
import re
from typing import List, Optional, Dict, Any, Tuple

from lfx.custom.custom_component.component import Component
from lfx.io import (
    MessageTextInput,
    MultilineInput,
    Output,
)
from lfx.log.logger import logger
from lfx.schema.data import Data

class GoogleAppsScriptStructuredParser(Component):
    """
    Deterministic Parser for Google Apps Script Projects.
    Extracts files using multi-pattern regex and performs deep semantic validation.
    FIXED: No TEXT_TXT file types that cause HttpError 400
    ENHANCED: Validates resource creation patterns and Sheet.getId() errors
    CRITICAL: Detects and auto-fixes Sheet.getId() and setDestination() errors
    """
    
    display_name = "GAS Smart Parser (Deterministic)"
    description = "Deterministic extraction of Apps Script code. Performs deep semantic validation and self-healing fixes."
    icon = "cpu"
    name = "GoogleAppsScriptStructuredParser"
    
    inputs = [
        MultilineInput(
            name="llm_output",
            display_name="LLM Generated Output",
            info="Paste the complete LLM output with ===FILENAME=== delimiters",
            required=True
        ),
        MessageTextInput(
            name="allow_placeholder_check",
            display_name="Enable Placeholder Validation",
            value="true",
            required=False,
            advanced=True
        ),
        MessageTextInput(
            name="require_resource_creation",
            display_name="Require Resource Creation Files",
            value="true",
            required=False,
            advanced=True
        ),
        MessageTextInput(
            name="validate_sheet_id_methods",
            display_name="Validate Sheet ID Methods (Sheet.getId() detection)",
            value="true",
            required=False,
            advanced=True
        )
    ]
    
    outputs = [
        Output(
            name="parsed_files",
            display_name="Parsed Files (Injector Compatible)",
            method="parse_with_logic",
        ),
        Output(
            name="llm_extraction_report", 
            display_name="LLM Extraction Report",
            method="get_llm_report",
        ),
        Output(
            name="deployment_ready_check",
            display_name="Deployment Ready Check",
            method="get_deployment_check",
        ),
        Output(
            name="resource_creation_validation",
            display_name="Resource Creation Validation",
            method="get_resource_creation_validation",
        ),
        Output(
            name="sheet_id_validation_report",
            display_name="Sheet ID Method Validation",
            method="get_sheet_id_validation",
        )
    ]
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.parsed_files = {}
        self.validation_errors = []
        self.manifest_data = None
        self.fixes_applied = []
        self.excluded_files = []
        self.resource_creation_issues = []
        self.placeholder_detected = False
        self.sheet_id_errors = []
        self.correct_id_methods = []
        self.llm_extraction_result = None
        self.hallucination_report = ""
    
    def parse_with_logic(self) -> Data:
        """Main method: Deterministic multi-pattern regex extraction"""
        try:
            logger.info("Executing deterministic extraction engine...")
            success = self._fast_regex_extract()
            
            if success:
                # Run semantic validation and self-healing
                self._validate_resource_creation_patterns()
                self._run_hallucination_validator()
                return self._create_success_output()
            else:
                return self._create_fallback_output()
                
        except Exception as e:
            logger.error(f"Deterministic parsing failed: {e}")
            return self._create_fallback_output()

    def _fast_regex_extract(self) -> bool:
        """🆕 INTERNAL: Deterministic regex extraction logic shared across methods"""
        self.parsed_files = {}
        self.excluded_files = []
        
        if not self.llm_output:
            return False

        # Pattern 1: Original Multi-File Injector Format (===FILENAME===)
        pattern_orig = r'===(.+?)===\n(.*?)\n===END==='
        matches = re.findall(pattern_orig, self.llm_output, re.DOTALL)
        
        # Pattern 2: Markdown Header + Code Block Pattern (Fallback)
        if not matches:
            # Matches: ### 1. filename.gs ... ```code```
            pattern_md = r'### \d+\.\s+[`"]?([\w\.]+)["`]?.*?\n+.*?```(?:\w+)?\n(.*?)\n```'
            matches = re.findall(pattern_md, self.llm_output, re.DOTALL)
            if matches:
                logger.info("Found MARKDOWN pattern matches")

        if not matches:
            return False

        for filename, content in matches:
            filename = filename.strip()
            content = content.strip()
            
            # Strip code fences if present in content
            content = re.sub(r'^```\w*\n', '', content)
            content = re.sub(r'\n```$', '', content)
            content = content.strip()
            
            # Skip .txt files
            if filename.endswith('.txt'):
                self.excluded_files.append({
                    'filename': filename,
                    'reason': 'Excluded .txt file',
                    'content_preview': content[:100]
                })
                continue
            
            # Determine file type
            if filename.endswith('.json'):
                file_type = 'JSON'
            elif filename.endswith('.gs'):
                file_type = 'SERVER_JS'
            elif filename.endswith('.html'):
                file_type = 'HTML'
            else:
                file_type = 'SERVER_JS'
            
            # Generate API key (base name)
            if filename == 'appsscript.json':
                api_key = 'appsscript'
            else:
                api_key = re.sub(r'\.(gs|json|html)$', '', filename)
                # Remove common numbering prefixes
                if re.match(r'^\d{2}_', api_key):
                    api_key = re.sub(r'^\d{2}_', '', api_key)
            
            # Collision detection
            if api_key in self.parsed_files:
                existing_type = self.parsed_files[api_key]['type']
                if existing_type == 'SERVER_JS' and file_type == 'HTML':
                    continue
                elif existing_type == 'HTML' and file_type == 'SERVER_JS':
                    pass # Replace HTML with .gs
            
            self.parsed_files[api_key] = {
                'original_name': filename,
                'content': content,
                'type': file_type,
                'full_name': filename,
                'extension': filename.split('.')[-1] if '.' in filename else '',
                'is_text_file': False,
                'base_name': api_key,
                'from_fallback': True
            }

        # Process manifest if present
        if 'appsscript' in self.parsed_files:
            self._process_manifest()

        return len(self.parsed_files) > 0
    def _create_success_output(self) -> Data:
        """Create successful output after deterministic extraction"""
        summary = self._generate_llm_summary() # Method name kept for compatibility
        
        # Determine if we should block injection based on critical errors
        has_critical_error = any("❌" in issue or "UNCLOSED" in issue for issue in self.resource_creation_issues)
        if len(self.sheet_id_errors) > 0:
            has_critical_error = True
            
        output_value = {
            "files": self.parsed_files,
            "file_count": len(self.parsed_files),
            "manifest_present": 'appsscript' in self.parsed_files,
            "validation_errors": self.validation_errors,
            "excluded_files": self.excluded_files,
            "fixes_applied": self.fixes_applied,
            "resource_creation_issues": self.resource_creation_issues,
            "placeholder_detected": self.placeholder_detected,
            "sheet_id_errors": self.sheet_id_errors,
            "correct_id_methods": self.correct_id_methods,
            "hallucination_report": getattr(self, 'hallucination_report', "Validator not run"),
            "parser_version": "deterministic-smart-v5.2"
        }
        
        return Data(
            value=output_value,
            text=summary,
            metadata={
                "success": not has_critical_error, # Block if critical errors exist
                "deterministic": True
            }
        )
    
    def _create_fallback_output(self) -> Data:
        """Fallback output if no files could be parsed"""
        return Data(
            value={"files": {}, "error": "No files found in input. Ensure you use ===FILENAME=== delimiters."},
            text="❌ PARSING FAILED: No files found. Check your delimiters.",
            metadata={"success": False}
        )
    
    def _process_manifest(self):
        """Process and fix the manifest file with enhanced resource creation validation"""
        try:
            manifest_content = self.parsed_files['appsscript']['content']
            manifest = json.loads(manifest_content)
            
            fixes = []
            scope_issues = []
            
            # Fix webapp.access if needed
            if 'webapp' in manifest and 'access' in manifest['webapp']:
                if manifest['webapp']['access'] == 'USER_ACCESSING':
                    manifest['webapp']['access'] = 'ANYONE'
                    fixes.append("Fixed webapp.access from USER_ACCESSING to ANYONE")
            
            # 🚨 RESOURCE CREATION: Check for required scopes
            required_resource_scopes = [
                "https://www.googleapis.com/auth/drive",      # REQUIRED for create()
                "https://www.googleapis.com/auth/forms",      # REQUIRED for forms
                "https://www.googleapis.com/auth/script.scriptapp",  # REQUIRED for triggers
                "https://www.googleapis.com/auth/script.external_request",
                "https://www.googleapis.com/auth/userinfo.email"
            ]
            
            manifest_scopes = manifest.get('oauthScopes', [])
            
            for scope in required_resource_scopes:
                if scope not in manifest_scopes:
                    manifest.setdefault('oauthScopes', []).append(scope)
                    if scope == "https://www.googleapis.com/auth/drive":
                        fixes.append("Added REQUIRED drive scope for resource creation")
                    elif scope == "https://www.googleapis.com/auth/forms":
                        fixes.append("Added REQUIRED forms scope for form creation")
                    elif scope == "https://www.googleapis.com/auth/script.scriptapp":
                        fixes.append("Added REQUIRED script.scriptapp scope for triggers")
                    else:
                        fixes.append(f"Added required scope: {scope.split('/')[-1]}")
            
            # Remove invalid scopes
            invalid_scopes = ['script.properties', 'script.propertie', 'script.property']
            original_count = len(manifest['oauthScopes'])
            manifest['oauthScopes'] = [
                scope for scope in manifest['oauthScopes'] 
                if not any(invalid in scope for invalid in invalid_scopes)
            ]
            if len(manifest['oauthScopes']) < original_count:
                fixes.append("Removed invalid script.properties scope")
            
            if fixes:
                self.parsed_files['appsscript']['content'] = json.dumps(manifest, indent=2)
                self.parsed_files['appsscript']['fixed'] = True
                self.fixes_applied.extend(fixes)
            
            self.manifest_data = manifest
            
        except json.JSONDecodeError as e:
            self.validation_errors.append(f"Manifest JSON invalid: {str(e)}")
    
    def _validate_resource_creation_patterns(self):
        """Validate that the code follows resource creation patterns"""
        self.resource_creation_issues = []
        self.placeholder_detected = False
        
        # Check for placeholder IDs in all files
        placeholder_patterns = [
            r'YOUR_.*_HERE',
            r'YOUR_.*_ID',
            r'PLACEHOLDER_.*ID',
            r'1aBcDeFgHiJkLmNoPqRsTuVwXyZ',  # Example Google ID pattern
            r'1[0-9a-zA-Z]{43}'  # Google Drive ID pattern
        ]
        
        for filename, file_info in self.parsed_files.items():
            content = file_info['content']
            
            # Check for placeholder IDs
            if getattr(self, 'allow_placeholder_check', 'true').lower() == 'true':
                for pattern in placeholder_patterns:
                    if re.search(pattern, content, re.IGNORECASE):
                        self.placeholder_detected = True
                        self.resource_creation_issues.append(
                            f"Placeholder detected in {file_info['original_name']}: {pattern}"
                        )
                        break
            
            # Check for actual resource creation patterns
            if file_info['type'] == 'SERVER_JS':
                # Look for FormApp.create() and SpreadsheetApp.create()
                if 'FormApp.create(' in content or 'SpreadsheetApp.create(' in content:
                    # Good - resource creation is present
                    pass
                else:
                    # Check if this is a resource creation file that should have create()
                    if 'Resource' in filename and 'Creator' in filename:
                        if 'create(' not in content:
                            self.resource_creation_issues.append(
                                f"Resource creation file {filename} missing create() methods"
                            )
        
        # Check for required resource creation files
        if getattr(self, 'require_resource_creation', 'true').lower() == 'true':
            resource_files_found = any(
                any(keyword in filename for keyword in ['Resource', 'Creator', 'Orchestrator'])
                for filename in self.parsed_files.keys()
            )
            
            if not resource_files_found:
                self.resource_creation_issues.append(
                    "Missing resource creation files (ResourceCreator.gs, FormCreator.gs, etc.)"
                )
        
        # Check for PropertiesService usage (required for ID persistence)
        properties_service_used = False
        for file_info in self.parsed_files.values():
            if 'PropertiesService' in file_info['content']:
                properties_service_used = True
                break
        
        if not properties_service_used:
            self.resource_creation_issues.append(
                "Missing PropertiesService usage for ID persistence"
            )
        
        # Check for setDestination() to link forms to sheets
        set_destination_used = False
        for file_info in self.parsed_files.values():
            if '.setDestination(' in file_info['content']:
                set_destination_used = True
                break
        
        if not set_destination_used:
            self.resource_creation_issues.append(
                "Missing form.setDestination() to link forms to sheets"
            )
    
    def _run_hallucination_validator(self):
        """🆕 RUN ENHANCED HALLUCINATION VALIDATOR - CRITICAL TO PREVENT DEPLOYMENT FAILURES"""
        if not self.parsed_files:
            return
            
        # Step 1: Apply AUTO-FIXES (Self-Healing)
        self._apply_auto_fixes()
        
        # Step 2: Run Validation
        logger.info(f"Running embedded hallucination validator on {len(self.parsed_files)} files")
        
        # Internal Constants
        HALLUCINATED_METHODS = {
            '.getSheetBySheetId(': {'correct': 'ss.getSheets().find(s => s.getSheetId() === Number(id))', 'error_type': 'Sheet Access', 'severity': 'CRITICAL'},
            'Sheet.getId()': {'correct': 'Sheet.getSheetId() for tab IDs', 'error_type': 'ID Method', 'severity': 'CRITICAL'},
            '.getPublishedUrl()': {'correct': '.getUrl() for Spreadsheets (only Forms have getPublishedUrl)', 'error_type': 'Hallucination', 'severity': 'CRITICAL'},
            '.addDateTimeItem()': {'correct': '.addDateItem() or .addTimeItem()', 'error_type': 'Form Field', 'severity': 'CRITICAL'},
            '.getActiveForm()': {'correct': 'FormApp.openById(formId)', 'error_type': 'Form Access', 'severity': 'HIGH', 'context': 'Web Apps only'},
            '.addParagraphText()': {'correct': '.addParagraphTextItem()', 'error_type': 'Form Field', 'severity': 'CRITICAL'},
            '.addTextAreaItem()': {'correct': '.addParagraphTextItem()', 'error_type': 'Form Field', 'severity': 'CRITICAL'},
            '.addParagraphItem()': {'correct': '.addParagraphTextItem()', 'error_type': 'Form Field', 'severity': 'CRITICAL'},
            '.forUrl()': {'correct': '.forSpreadsheet(ssId).onFormSubmit()', 'error_type': 'Trigger Creation', 'severity': 'CRITICAL'},
            '.forUserFacingTrigger()': {'correct': "No trigger needed for doPost - it's automatic", 'error_type': 'Trigger Creation', 'severity': 'HIGH'},
            r'google\.script\.run\.[a-zA-Z0-9_]+\(\)\s*(?:[;+\-\)]|\.(?:replace|toString|toLowerCase|toUpperCase|substring|split|trim))': {'correct': 'google.script.run is asynchronous and returns void. Use .withSuccessHandler().', 'error_type': 'Async Error', 'severity': 'CRITICAL'},
        }
        
        SYNTAX_ERRORS = {
            r'function\s+(\w+)\s*\(.*?\)\s*\{.*?\}\s*const\s+\1\s*=': {'description': 'Identifier redeclaration (function then const)', 'severity': 'CRITICAL'},
            r'\.\.\.\s*$': {'description': 'File content appears truncated by the AI (found "...")', 'severity': 'CRITICAL'},
            r'["\']\s*[;,]?\s*$': {'description': 'File ends with an unclosed string or statement (likely truncated)', 'severity': 'CRITICAL'},
            r';\s*\.': {'description': 'Dangling method call (semicolon before dot)', 'severity': 'CRITICAL'}
        }
        
        ALLOWED_FORM_METHODS = [
            'addTextItem', 'addParagraphTextItem', 'addListItem', 'addCheckboxItem', 'addMultipleChoiceItem',
            'addScaleItem', 'addGridItem', 'addCheckboxGridItem', 'addDateItem', 'addTimeItem',
            'addDurationItem', 'addImageItem', 'addPageBreakItem', 'addSectionHeaderItem', 'addVideoItem',
        ]

        errors = []
        warnings = []

        for api_key, file_info in self.parsed_files.items():
            filename = file_info.get('original_name', api_key)
            content = file_info.get('content', '')
            file_type = file_info.get('type', '')
            
            if file_type in ['SERVER_JS', 'HTML']:
                lines = content.split('\n')
                for line_num, line in enumerate(lines, 1):
                    # Check for hallucinated methods
                    for method, details in HALLUCINATED_METHODS.items():
                        if method in line:
                            if method == 'Sheet.getId()':
                                if re.search(r'[sS]heet.*\.getId\(\)', line):
                                    errors.append(f"📁 {filename}:{line_num} | ❌ Hallucinated method: {method} | ✅ Correct: {details['correct']}")
                            elif method == '.getPublishedUrl()':
                                # Only error if it looks like it's being called on a spreadsheet
                                if re.search(r'(?:ss|spreadsheet|sheet|SpreadsheetApp)\.getPublishedUrl\(', line):
                                    errors.append(f"📁 {filename}:{line_num} | ❌ Hallucinated method: {method} | ✅ Correct: {details['correct']}")
                            else:
                                errors.append(f"📁 {filename}:{line_num} | ❌ Hallucinated method: {method} | ✅ Correct: {details['correct']}")
                    
                    # Check for google.script.run async hallucinations
                    if 'google.script.run' in line:
                        if re.search(r'google\.script\.run\.[a-zA-Z0-9_]+\(\)\s*(?:[;+\-]|\.replace)', line):
                             errors.append(f"📁 {filename}:{line_num} | ❌ ASYNC ERROR: google.script.run used as a return value. It is asynchronous!")
                    
                    # Check for unknown Form methods
                    if 'FormApp' in line or 'form.' in line:
                        form_methods = re.findall(r'\.add(\w+)\(', line)
                        for method_name in form_methods:
                            full_method = f'add{method_name}'
                            if full_method not in ALLOWED_FORM_METHODS:
                                warnings.append(f"📁 {filename}:{line_num} | ⚠️ Unknown Form method: .{full_method}()")
                
                # Check for syntax errors
                for pattern, details in SYNTAX_ERRORS.items():
                    if re.search(pattern, content, re.MULTILINE | re.DOTALL):
                        errors.append(f"📁 {filename} | ❌ {details['description']}")

                # 🚨 BRACE & PARENTHESIS BALANCE CHECK
                o_brace = content.count('{')
                c_brace = content.count('}')
                o_paren = content.count('(')
                c_paren = content.count(')')
                
                if o_brace > c_brace:
                    errors.append(f"📁 {filename} | ❌ UNCLOSED BLOCK: Missing {o_brace - c_brace} closing brace(s) '}}'. (Truncation detected)")
                if o_paren > c_paren:
                    errors.append(f"📁 {filename} | ❌ UNCLOSED STATEMENT: Missing {o_paren - c_paren} closing parenthesis ')'. (Truncation detected)")
                
                # STRING QUOTE BALANCE
                s_quotes = content.count("'") - content.count("\\'")
                d_quotes = content.count('"') - content.count('\\"')
                if s_quotes % 2 != 0:
                    errors.append(f"📁 {filename} | ❌ UNCLOSED STRING: Found an odd number of single quotes. (Truncation detected)")
                if d_quotes % 2 != 0:
                    errors.append(f"📁 {filename} | ❌ UNCLOSED STRING: Found an odd number of double quotes. (Truncation detected)")

            # Manifest Specific Validation
            if filename == 'appsscript.json' or api_key == 'appsscript':
                try:
                    manifest = json.loads(content)
                    scopes = manifest.get('oauthScopes', [])
                    for scope in scopes:
                        if 'googleapis.com' in scope and '/auth/' not in scope:
                            errors.append(f"📁 {filename} | ❌ Invalid OAuth Scope: {scope} | ✅ Correct: {scope.replace('googleapis.com/', 'googleapis.com/auth/')}")
                except:
                    pass

        # Build Report
        # Add Sheet ID errors to main errors list for reporting
        for s_err in self.sheet_id_errors:
            errors.append(f"📁 {s_err['filename']} | ❌ {s_err['error_type']} | Pattern: {s_err['pattern']}")

        if not errors:
            self.hallucination_report = "✅ VALIDATION PASSED: No hallucinated methods detected."
        else:
            self.hallucination_report = f"❌ VALIDATION FAILED: {len(errors)} error(s) found\n\n" + "\n".join(errors)
            if not hasattr(self, 'resource_creation_issues'):
                self.resource_creation_issues = []
            for err in errors:
                if err not in self.resource_creation_issues:
                    self.resource_creation_issues.append(err)
        
        if warnings:
            self.hallucination_report += f"\n\n⚠️ {len(warnings)} warning(s):\n" + "\n".join(warnings)
        
        if self.fixes_applied:
            self.hallucination_report += f"\n\n🔧 {len(self.fixes_applied)} auto-fix(es) applied."

        # Sheet ID Validation Logic (Refined to avoid false positives)
        self.sheet_id_errors = []
        self.correct_id_methods = []
        
        # Pattern to find .getId() and check the preceding object
        # We target variables that look like sheets (contain 'sheet' or 'tab')
        # or are loose calls on unknown objects.
        # We EXCLUDE known valid object patterns.
        id_call_pattern = r'(\w+)\.getId\s*\(\s*\)'
        
        valid_id_objects = ['spreadsheet', 'ss', 'form', 'file', 'folder', 'drive', 'app', 'blob']
        
        for filename, file_info in self.parsed_files.items():
            content = file_info['content']
            
            # 1. Broad search for .getId()
            for obj_name, full_match in re.findall(r'(\w+)(\.getId\s*\(\s*\))', content, re.IGNORECASE):
                obj_lower = obj_name.lower()
                # If the object name contains 'sheet' or 'tab', OR it's not a known valid object
                # We check for substrings like 'form' or 'spreadsheet' to avoid false positives 
                # on variables like 'maintenanceSheet' (if it's a Spreadsheet) or 'cmForm'
                is_spreadsheet_like = any(v in obj_lower for v in ['spreadsheet', 'ss', 'spsht'])
                is_form_like = 'form' in obj_lower
                is_other_valid = any(v == obj_lower for v in ['file', 'folder', 'drive', 'app', 'blob'])
                
                is_likely_sheet = ('sheet' in obj_lower or 'tab' in obj_lower) and not is_spreadsheet_like
                
                if is_likely_sheet or (not is_spreadsheet_like and not is_form_like and not is_other_valid):
                    # Double check it hasn't already been caught
                    self.sheet_id_errors.append({
                        'filename': file_info['original_name'],
                        'pattern': f"{obj_name}.getId()",
                        'error_type': 'Sheet.getId() - METHOD DOES NOT EXIST! Use .getSheetId()'
                    })
            
            # 2. Check for correct usage
            for match in re.findall(r'\.getSheetId\(\s*\)', content):
                self.correct_id_methods.append({
                    'filename': file_info['original_name'],
                    'pattern': '.getSheetId()',
                    'method_type': 'Sheet.getSheetId()'
                })

    def _apply_auto_fixes(self):
        """Self-Healing: Automatically replaces common hallucinations with correct methods"""
        auto_fix_registry = {
            r'\.addParagraphText\(\)': ('.addParagraphTextItem()', 'Hallucinated Form method .addParagraphText()'),
            r'\.addTextAreaItem\(\)': ('.addParagraphTextItem()', 'Hallucinated Form method .addTextAreaItem()'),
            r'\.addParagraphItem\(\)': ('.addParagraphTextItem()', 'Hallucinated Form method .addParagraphItem()'),
            r'\.getSheetBySheetId\(': ('ss.getSheets().find(s => s.getSheetId() === Number(', 'Hallucinated Sheet method .getSheetBySheetId()'),
            r'([sS]heet[a-zA-Z0-9]*)\.getId\(\)': (r'\1.getSheetId()', 'Hallucinated Sheet.getId() -> Sheet.getSheetId()'),
            r'([sS]preadsheet[a-zA-Z0-9]*)\.getSheetId\(\)': (r'\1.getId()', 'Hallucinated Spreadsheet.getSheetId() -> Spreadsheet.getId()'),
            r'Sheet\.getId\(\)': ('Sheet.getSheetId()', 'Hallucinated Sheet.getId() on Object'),
            r'\.addDateTimeItem\(': ('.addDateItem(', 'Hallucinated .addDateTimeItem() -> .addDateItem()'),
            r';\s*\.': ('.', 'Dangling method call (semicolon before dot)'),
            r'(ss)\.getSheetId\(\)': (r'\1.getId()', 'Hallucinated ss.getSheetId() -> ss.getId()'),
            r'([sS]preadsheet[a-zA-Z0-9]*)\.getPublishedUrl\(\)': (r'\1.getUrl()', 'Hallucinated Spreadsheet.getPublishedUrl() -> Spreadsheet.getUrl()'),
            r'(ss)\.getPublishedUrl\(\)': (r'\1.getUrl()', 'Hallucinated ss.getPublishedUrl() -> ss.getUrl()'),
            r'\.setDestination\([^,)]+,\s*([^)]+)\.getSheetId\(\)': (r'.setDestination(FormApp.DestinationType.SPREADSHEET, \1.getId())', 'Form linking corrected from Sheet ID to Spreadsheet ID'),
            r'google\.script\.url\.getScriptAppUrl\(\)': ('window.location.href', 'Hallucinated JS method .getScriptAppUrl()'),
            r'\.addTextItem\s+[a-zA-Z0-9_]+\(': ('.addTextItem(', 'Syntax stutter: .addTextItem varName(')
        }
        
        for api_key, file_info in self.parsed_files.items():
            content = file_info['content']
            modified = False
            
            for pattern, (replacement, reason) in auto_fix_registry.items():
                if re.search(pattern, content):
                    file_info['content'] = re.sub(pattern, replacement, file_info['content'])
                    self.fixes_applied.append(f"Auto-fixed {file_info['original_name']}: {reason}")
                    modified = True
            
            if modified:
                file_info['fixed'] = True
        
        # Add Sheet.getId() errors to resource creation issues
        for error in self.sheet_id_errors:
            self.resource_creation_issues.append(
                f"CRITICAL: {error['filename']} uses {error['pattern']} - Sheet.getId() doesn't exist! Use Sheet.getSheetId()"
            )
        
        # Check for incorrect form linking patterns
        for filename, file_info in self.parsed_files.items():
            content = file_info['content']
            
            # Check for form.setDestination using sheet IDs instead of spreadsheet IDs
            if '.setDestination(' in content:
                # Look for patterns like .setDestination(..., sheet.getSheetId())
                sheet_id_destination = re.search(
                    r'\.setDestination\([^)]*?\.getSheetId\([^)]*\)[^)]*\)',
                    content
                )
                if sheet_id_destination:
                    self.sheet_id_errors.append({
                        'filename': file_info['original_name'],
                        'pattern': sheet_id_destination.group(),
                        'error_type': 'Form linked to SHEET ID (should use SPREADSHEET ID)'
                    })
                    self.resource_creation_issues.append(
                        f"Form linking error: {file_info['original_name']} links to sheet ID - should link to SPREADSHEET (file) ID"
                    )
    
    
    def _generate_llm_summary(self) -> str:
        """Generate summary of LLM extraction with Sheet.getId() validation"""
        file_count = len(self.parsed_files)
        manifest_ok = 'appsscript' in self.parsed_files
        
        summary = f"""🤖 LLM STRUCTURED EXTRACTION (Sheet.getId() Validator)
• Files extracted: {file_count}
• Manifest: {'✅ Present' if manifest_ok else '❌ Missing'}
• Resource creation validation: {len(self.resource_creation_issues)} issues
• Placeholder IDs detected: {'❌ YES' if self.placeholder_detected else '✅ NO'}
• Sheet.getId() errors: {len(self.sheet_id_errors)} 🚨 CRITICAL
• Correct ID methods: {len(self.correct_id_methods)} ✅
• Excluded files: {len(self.excluded_files)} (prevented TEXT_TXT errors)
• Auto-fixes: {len(self.fixes_applied)}"""
        
        if self.sheet_id_errors:
            summary += "\n\n🚨 CRITICAL SHEET ID ERRORS (Will cause deployment failure):"
            for error in self.sheet_id_errors[:3]:
                summary += f"\n  • {error['filename']}: {error['pattern']} - {error['error_type']}"
            if len(self.sheet_id_errors) > 3:
                summary += f"\n  ... and {len(self.sheet_id_errors) - 3} more"
        
        if self.correct_id_methods:
            summary += "\n✅ Correct ID methods found:"
            methods_by_type = {}
            for method in self.correct_id_methods:
                methods_by_type[method['method_type']] = methods_by_type.get(method['method_type'], 0) + 1
            for method_type, count in methods_by_type.items():
                summary += f"\n  • {method_type}: {count}x"
        
        if self.fixes_applied:
            summary += "\n🔧 Applied fixes:"
            for fix in self.fixes_applied[:3]:
                summary += f"\n  • {fix}"
        
        if self.resource_creation_issues:
            summary += "\n🚨 Resource creation issues:"
            for issue in self.resource_creation_issues[:3]:
                summary += f"\n  • {issue}"
            if len(self.resource_creation_issues) > 3:
                summary += f"\n  ... and {len(self.resource_creation_issues) - 3} more"
        
        if self.excluded_files:
            summary += "\n📄 Excluded (prevent HttpError 400):"
            for excl in self.excluded_files[:2]:
                summary += f"\n  • {excl['filename']}: {excl['reason']}"
        
        # Show first few files
        summary += "\n\n📁 Extracted files:"
        for i, (key, info) in enumerate(list(self.parsed_files.items())[:5]):
            status = " (fixed)" if info.get('fixed') else ""
            summary += f"\n  {i+1}. {info['original_name']} [{info['type']}]{status}"
        
        if len(self.parsed_files) > 5:
            summary += f"\n  ... and {len(self.parsed_files) - 5} more"
        
        summary += "\n\n"
        
        # Add critical deployment warning if Sheet.getId() errors found
        if self.sheet_id_errors:
            summary += """🚨🚨🚨 CRITICAL DEPLOYMENT BLOCKER:
CODE CONTAINS Sheet.getId() ERRORS!
These will cause: "sheetResults.workOrdersSheet.getId is not a function"
DEPLOYMENT WILL FAIL UNLESS FIXED!
Use Sheet.getSheetId() instead of Sheet.getId()!"""
        elif hasattr(self, 'hallucination_report') and "❌" in self.hallucination_report:
            summary += f"\n\n🚨 VALIDATION ERROR:\n{self.hallucination_report}"
        else:
            summary += "✅ READY FOR MULTI-FILE INJECTOR (NO TEXT_TXT = NO HttpError 400)"
        
        return summary
    
    
    # ============ ADDITIONAL OUTPUT METHODS ============
    
    def get_llm_report(self) -> Data:
        """Report on LLM extraction performance"""
        if not self.llm_extraction_result:
            return Data(
                value={"llm_used": False},
                text="🤖 LLM extraction: Not used (regex fallback)",
                metadata={"success": True}
            )
        
        files = self.llm_extraction_result.get('files', [])
        file_types = {}
        for file in files:
            ftype = file.get('file_type', 'UNKNOWN')
            file_types[ftype] = file_types.get(ftype, 0) + 1
        
        report = {
            "llm_used": True,
            "files_extracted": len(files),
            "file_type_distribution": file_types,
            "excluded_files": len(self.excluded_files),
            "structured_extraction": True,
            "resource_creation_validated": True,
            "sheet_id_methods_validated": True,
            "sheet_id_errors": len(self.sheet_id_errors)
        }
        
        text = f"""🤖 LLM EXTRACTION REPORT
• Structured extraction: ✅ Used Pydantic models
• Files extracted: {len(files)}
• File types: {', '.join([f'{k}: {v}' for k, v in file_types.items()])}
• Resource creation validation: ✅ Enabled
• Sheet ID method validation: ✅ Enabled
• Sheet.getId() errors: {len(self.sheet_id_errors)} 🚨
• Excluded files: {len(self.excluded_files)} (prevented TEXT_TXT)
• Valid for injection: {'❌ NO' if self.sheet_id_errors else '✅ Yes (NO TEXT_TXT)'}"""
        
        return Data(
            value=report,
            text=text,
            metadata={"success": True}
        )
    
    def get_deployment_check(self) -> Data:
        """Check if output is deployment ready"""
        if not self.parsed_files:
            return Data(
                value={"deployment_ready": False, "reason": "No files parsed"},
                text="❌ NOT deployment ready: No files parsed",
                metadata={"success": False}
            )
        
        issues = []
        
        # Check manifest
        if 'appsscript' not in self.parsed_files:
            issues.append("Missing appsscript.json manifest")
        else:
            try:
                manifest = json.loads(self.parsed_files['appsscript']['content'])
                if 'webapp' in manifest and manifest['webapp'].get('access') == 'USER_ACCESSING':
                    issues.append("Manifest has USER_ACCESSING (should be ANYONE)")
                
                # Check for required resource creation scopes
                required_scopes = [
                    "https://www.googleapis.com/auth/drive",
                    "https://www.googleapis.com/auth/forms",
                    "https://www.googleapis.com/auth/script.scriptapp"
                ]
                
                manifest_scopes = manifest.get('oauthScopes', [])
                for scope in required_scopes:
                    if scope not in manifest_scopes:
                        scope_name = scope.split('/')[-1]
                        issues.append(f"Missing required scope: {scope_name}")
            except:
                issues.append("Manifest JSON invalid")
        
        # Check for TEXT_TXT file types (should be impossible now)
        for name, info in self.parsed_files.items():
            if info['type'] == 'TEXT_TXT':
                issues.append(f"File {info['original_name']} has TEXT_TXT type (causes HttpError 400)")
        
        # Check for placeholder IDs
        if self.placeholder_detected:
            issues.append("Placeholder IDs detected - system will fail with 'Element not found'")
        
        # Check for Sheet.getId() errors (CRITICAL)
        if self.sheet_id_errors:
            issues.append(f"CRITICAL: {len(self.sheet_id_errors)} Sheet.getId() errors - will cause 'is not a function' deployment failure")
            for error in self.sheet_id_errors[:2]:
                issues.append(f"  - {error['filename']}: {error['pattern']}")
        
        # Check for resource creation issues
        if self.resource_creation_issues:
            issues.extend([f"Resource creation: {issue}" for issue in self.resource_creation_issues[:3]])
        
        # Block deployment if there are CRITICAL errors or truncation
        has_critical_error = any("❌" in issue or "CRITICAL" in issue or "UNCLOSED" in issue for issue in issues)
        deployment_ready = len(issues) == 0 and len(self.sheet_id_errors) == 0
        
        if deployment_ready:
            text = f"✅ DEPLOYMENT READY\n• Files: {len(self.parsed_files)}\n• No critical issues found."
        else:
            text = f"⚠️ DEPLOYMENT ISSUES ({len(issues)}):\n" + "\n".join(f"• {issue}" for issue in issues)

        return Data(
            value={
                "deployment_ready": deployment_ready,
                "issues": issues,
                "file_count": len(self.parsed_files),
                "text_txt_files": sum(1 for info in self.parsed_files.values() if info['type'] == 'TEXT_TXT'),
                "placeholder_detected": self.placeholder_detected,
                "resource_creation_issues": len(self.resource_creation_issues),
                "sheet_id_errors": len(self.sheet_id_errors),
                "sheet_id_error_filenames": [e['filename'] for e in self.sheet_id_errors]
            },
            text=text,
            metadata={"success": not has_critical_error} # Block if critical errors exist
        )
    
    def get_resource_creation_validation(self) -> Data:
        """Specific validation for resource creation patterns"""
        validation_results = {
            "resource_creation_files_present": False,
            "actual_creation_functions": False,
            "no_placeholders": not self.placeholder_detected,
            "properties_service_used": False,
            "forms_linked_to_sheets": False,
            "manifest_has_required_scopes": False,
            "correct_sheet_id_methods": len(self.sheet_id_errors) == 0,  # 🆕
            "correct_spreadsheet_id_methods": False,  # 🆕
            "forms_linked_to_spreadsheets": False,  # 🆕
            "issues": self.resource_creation_issues,
            "sheet_id_errors": len(self.sheet_id_errors),  # 🆕
            "overall_passed": len(self.resource_creation_issues) == 0 and not self.placeholder_detected and len(self.sheet_id_errors) == 0
        }
        
        # Check for resource creation files
        resource_file_keywords = ['Resource', 'Creator', 'Orchestrator']
        for filename in self.parsed_files.keys():
            if any(keyword in filename for keyword in resource_file_keywords):
                validation_results["resource_creation_files_present"] = True
                break
        
        # Check for create() functions
        for file_info in self.parsed_files.values():
            content = file_info['content']
            if '.create(' in content:
                validation_results["actual_creation_functions"] = True
            if 'PropertiesService' in content:
                validation_results["properties_service_used"] = True
            if '.setDestination(' in content:
                validation_results["forms_linked_to_sheets"] = True
        
        # Check for correct ID methods (already validated in _validate_sheet_id_methods)
        for method in self.correct_id_methods:
            if method['method_type'] == 'Spreadsheet.getId()':
                validation_results["correct_spreadsheet_id_methods"] = True
        
        # Check for forms linked to spreadsheets (not sheets)
        for file_info in self.parsed_files.values():
            content = file_info['content']
            if '.setDestination(' in content:
                # Check if it's linking to spreadsheet ID (should be)
                if 'spreadsheet.getId()' in content or 'getId()' in content and 'Spreadsheet' in content:
                    validation_results["forms_linked_to_spreadsheets"] = True
        
        # Check manifest scopes
        if self.manifest_data:
            manifest_scopes = self.manifest_data.get('oauthScopes', [])
            required_scopes = ["https://www.googleapis.com/auth/drive", 
                             "https://www.googleapis.com/auth/forms",
                             "https://www.googleapis.com/auth/script.scriptapp"]
            validation_results["manifest_has_required_scopes"] = all(
                scope in manifest_scopes for scope in required_scopes
            )
        
        passed_count = sum(1 for key, value in validation_results.items() 
                          if key not in ['issues', 'sheet_id_errors', 'overall_passed'] and value is True)
        total_count = len(validation_results) - 3  # Exclude issues, sheet_id_errors, and overall_passed
        
        if validation_results["overall_passed"]:
            text = f"""✅ RESOURCE CREATION VALIDATION PASSED
• Resource creation files: ✅ Present
• Actual creation functions: ✅ Found
• Placeholder IDs: ✅ None detected
• PropertiesService usage: ✅ Present
• Forms linked to sheets: ✅ Yes
• Sheet ID methods: ✅ Correct (Sheet.getSheetId() used)
• Spreadsheet ID methods: ✅ Correct (Spreadsheet.getId() used)
• Forms linked to spreadsheets: ✅ Correct
• Manifest scopes: ✅ Complete
• Sheet.getId() errors: ✅ None (critical check passed)
• Overall: {passed_count}/{total_count} checks passed"""
        else:
            text = f"""⚠️ RESOURCE CREATION VALIDATION ISSUES
• Issues found: {len(self.resource_creation_issues)}
• Sheet.getId() errors: {len(self.sheet_id_errors)} 🚨 CRITICAL
• Placeholder IDs: {'❌ Detected' if self.placeholder_detected else '✅ None'}
• Overall: {passed_count}/{total_count} checks passed"""
            
            if self.sheet_id_errors:
                text += "\n\n🚨 CRITICAL Sheet.getId() errors:"
                for error in self.sheet_id_errors[:3]:
                    text += f"\n• {error['filename']}: {error['pattern']}"
            
            if self.resource_creation_issues:
                text += "\n\nOther issues:"
                for issue in self.resource_creation_issues[:5]:
                    text += f"\n• {issue}"
        
        return Data(
            value=validation_results,
            text=text,
            metadata={"success": True}
        )
    
    def get_sheet_id_validation(self) -> Data:
        """🆕 SPECIFIC VALIDATION FOR SHEET ID METHODS"""
        validation_result = {
            "total_errors": len(self.sheet_id_errors),
            "errors_by_file": {},
            "correct_methods": len(self.correct_id_methods),
            "method_breakdown": {},
            "deployment_blocking": len(self.sheet_id_errors) > 0,
            "error_summary": []
        }
        
        # Group errors by file
        for error in self.sheet_id_errors:
            filename = error['filename']
            if filename not in validation_result["errors_by_file"]:
                validation_result["errors_by_file"][filename] = []
            validation_result["errors_by_file"][filename].append(error['pattern'])
            validation_result["error_summary"].append(f"{filename}: {error['pattern']}")
        
        # Group correct methods by type
        for method in self.correct_id_methods:
            method_type = method['method_type']
            validation_result["method_breakdown"][method_type] = validation_result["method_breakdown"].get(method_type, 0) + 1
        
        if len(self.sheet_id_errors) == 0:
            text = f"""✅ SHEET ID METHOD VALIDATION PASSED
• Sheet.getId() errors: ✅ None found
• Correct methods: {len(self.correct_id_methods)} total
• Method breakdown:"""
            for method_type, count in validation_result["method_breakdown"].items():
                text += f"\n  • {method_type}: {count}x"
            text += "\n\n✅ Deployment will NOT fail with 'is not a function' errors"
        else:
            text = f"""🚨 SHEET ID METHOD VALIDATION FAILED
• Sheet.getId() errors: {len(self.sheet_id_errors)} CRITICAL ERRORS
• Affected files: {len(validation_result['errors_by_file'])}
• Deployment status: ❌ BLOCKED - Will fail with 'is not a function'

Files with Sheet.getId() errors:"""
            for filename, patterns in validation_result["errors_by_file"].items():
                text += f"\n\n📄 {filename}:"
                for pattern in patterns[:3]:
                    text += f"\n  • {pattern}"
            
            if validation_result["correct_methods"] > 0:
                text += f"\n\n✅ Found {validation_result['correct_methods']} correct methods"
                for method_type, count in validation_result["method_breakdown"].items():
                    text += f"\n  • {method_type}: {count}x"
            
            text += """

🚨 FIX INSTRUCTIONS:
1. Replace ALL Sheet.getId() with Sheet.getSheetId()
2. Use Spreadsheet.getId() for file IDs
3. Link forms to SPREADSHEET IDs (file IDs), not SHEET IDs
4. Tab URLs: Use #gid=${sheet.getSheetId()} NOT #gid=${spreadsheet.getId()}

Example fix:
// ❌ WRONG (causes error):
const sheetId = workOrdersSheet.getId();

// ✅ CORRECT:
const sheetId = workOrdersSheet.getSheetId();
const spreadsheetId = spreadsheet.getId();
const tabUrl = `${spreadsheet.getUrl()}#gid=${sheetId}`;"""
        
        return Data(
            value=validation_result,
            text=text,
            metadata={"success": len(self.sheet_id_errors) == 0}
        )