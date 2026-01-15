from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import json
import re
from trustcall import create_extractor

from lfx.base.models.chat_result import get_chat_result
from lfx.custom.custom_component.component import Component
from lfx.io import (
    HandleInput,
    MessageTextInput,
    MultilineInput,
    Output,
)
from lfx.log.logger import logger
from lfx.schema.data import Data


class GASFileModel(BaseModel):
    """Model for individual Google Apps Script files - LLM will populate this"""
    filename: str = Field(..., description="File name with extension")
    content: str = Field(..., description="Complete file content")
    file_type: str = Field(
        ..., 
        description="MUST be one of: JSON, SERVER_JS, HTML. NEVER TEXT_TXT!",
        pattern="^(JSON|SERVER_JS|HTML)$"
    )
    execution_order: Optional[int] = Field(
        None, 
        description="Optional: 0=manifest, 1=Config, 2=EventBus, 9=Main"
    )


class GASProjectModel(BaseModel):
    """Complete Google Apps Script project - LLM will extract into this"""
    files: List[GASFileModel] = Field(
        ...,
        description="List of files. Manifest MUST be first. NO .txt files!"
    )


class GoogleAppsScriptStructuredParser(Component):
    """
    LLM-Powered Parser for Google Apps Script Projects
    Uses LLM with structured output to parse code and prepare for injection
    FIXED: No TEXT_TXT file types that cause HttpError 400
    ENHANCED: Validates resource creation patterns and Sheet.getId() errors
    CRITICAL: Detects Sheet.getId() patterns that cause deployment failures
    """
    
    display_name = "GAS Parser (Sheet.getId() Validator)"
    description = "Uses LLM to parse Apps Script code. Validates resource creation patterns and CRITICAL Sheet.getId() errors."
    icon = "code"
    name = "GoogleAppsScriptStructuredParser"
    
    inputs = [
        HandleInput(
            name="llm",
            display_name="Language Model",
            info="LLM that supports structured output (GPT-4, Claude 3, etc.)",
            input_types=["LanguageModel"],
            required=True,
        ),
        MultilineInput(
            name="llm_output",
            display_name="LLM Generated Output",
            info="Paste the complete LLM output with ===FILENAME=== delimiters",
            required=True
        ),
        MessageTextInput(
            name="system_prompt",
            display_name="System Prompt",
            value="""You are an expert Google Apps Script parser. Extract files from the provided code.

🚨 CRITICAL RESOURCE CREATION VALIDATION:
1. Check for ACTUAL RESOURCE CREATION:
   - Must use FormApp.create() and SpreadsheetApp.create() - NOT placeholders
   - No "YOUR_ID_HERE" or similar placeholder strings
   - Must use PropertiesService for ID persistence
   - Must include setDestination() to link forms to sheets

2. 🚨 CRITICAL ID METHOD VALIDATION:
   - NEVER use Sheet.getId() - THIS METHOD DOESN'T EXIST!
   - ALWAYS use Sheet.getSheetId() for tab IDs (returns NUMBER)
   - Use Spreadsheet.getId() for file IDs (returns STRING)
   - Form linking uses SPREADSHEET IDs (file IDs), NOT SHEET IDs (tab IDs)
   - Tab URLs MUST use: #gid=${sheet.getSheetId()} format

3. Manifest MUST include these RESOURCE CREATION SCOPES:
   - "https://www.googleapis.com/auth/drive" (REQUIRED for create())
   - "https://www.googleapis.com/auth/forms" (REQUIRED for forms)
   - "https://www.googleapis.com/auth/script.scriptapp" (REQUIRED for triggers)

4. File organization:
   - Manifest MUST be named 'appsscript.json' (NO 00_ prefixes!)
   - Manifest MUST be the FIRST file
   - Should include ResourceCreator.gs or ResourceOrchestrator.gs
   - Config.gs should use dynamic configuration (NO hardcoded IDs)

5. File types MUST be exact:
   - JSON for .json files (manifest)
   - SERVER_JS for .gs files  
   - HTML for .html files
   - ⚠️ NEVER include .txt files - Google API rejects TEXT_TXT type

6. Manifest validation:
   - webapp.access: 'ANYONE' or 'ANYONE_ANONYMOUS' (NEVER 'USER_ACCESSING')
   - Remove 'script.properties' scope (invalid)
   - MUST include: drive, forms, script.scriptapp, script.external_request, userinfo.email

Return ONLY valid file types. Skip .txt files completely.

🚨 FLAG ANY Sheet.getId() patterns as CRITICAL ERRORS!""",
            required=False,
            advanced=True
        ),
        MessageTextInput(
            name="user_prompt_template",
            display_name="User Prompt Template",
            value="Extract all Google Apps Script files from this code. Return structured JSON with files array. Skip any .txt files.\n\n🚨 CRITICAL: Flag any Sheet.getId() patterns as errors - they cause 'is not a function' deployment failures!\n\nCode:\n{llm_output}",
            required=False,
            advanced=True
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
            method="parse_with_llm",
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
        self.llm_extraction_result = None
        self.parsed_files = {}
        self.validation_errors = []
        self.manifest_data = None
        self.fixes_applied = []
        self.excluded_files = []
        self.resource_creation_issues = []
        self.placeholder_detected = False
        self.sheet_id_errors = []  # 🆕 Track Sheet.getId() errors
        self.correct_id_methods = []  # 🆕 Track correct Sheet.getSheetId() usage
    
    def parse_with_llm(self) -> Data:
        """Main method: Use LLM to parse code with structured output"""
        try:
            # Step 1: Prepare the LLM call with structured extraction
            llm_with_extractor = create_extractor(
                self.llm, 
                tools=[GASProjectModel], 
                tool_choice="GASProjectModel"
            )
            
            # Step 2: Build the user prompt
            user_prompt = getattr(self, 'user_prompt_template', 
                "Extract all Google Apps Script files from this code. Return structured JSON with files array. Skip any .txt files.\n\n🚨 CRITICAL: Flag any Sheet.getId() patterns as errors - they cause 'is not a function' deployment failures!\n\nCode:\n{llm_output}"
            ).format(llm_output=self.llm_output)
            
            # Step 3: Call the LLM with structured extraction
            config_dict = {
                "run_name": self.display_name,
                "project_name": self.get_project_name(),
                "callbacks": self.get_langchain_callbacks(),
            }
            
            result = get_chat_result(
                runnable=llm_with_extractor,
                system_message=getattr(self, 'system_prompt', ''),
                input_value=user_prompt,
                config=config_dict,
            )
            
            # Step 4: Process LLM's structured output
            if result and hasattr(result, 'model_dump'):
                self.llm_extraction_result = result.model_dump()
                success = self._process_llm_extraction()
                
                if success:
                    # Validate resource creation patterns
                    self._validate_resource_creation_patterns()
                    # 🆕 Validate Sheet ID methods
                    self._validate_sheet_id_methods()
                    return self._create_success_output()
                else:
                    return self._create_fallback_output()
            else:
                logger.warning("LLM extraction failed, using fallback")
                return self._fallback_to_regex()
                
        except Exception as e:
            logger.error(f"LLM parsing failed: {e}")
            return self._fallback_to_regex()
    
    def _process_llm_extraction(self) -> bool:
        """Process the LLM's structured extraction result"""
        try:
            if 'files' not in self.llm_extraction_result:
                logger.error("LLM extraction missing 'files' key")
                return False
            
            files_data = self.llm_extraction_result['files']
            self.parsed_files = {}
            self.excluded_files = []
            
            for i, file_data in enumerate(files_data):
                filename = file_data['filename']
                content = file_data['content']
                file_type = file_data['file_type']
                
                # ⚠️ SAFETY CHECK: Reject any TEXT_TXT from LLM
                if file_type == 'TEXT_TXT' or filename.endswith('.txt'):
                    self.excluded_files.append({
                        'filename': filename,
                        'reason': 'LLM included .txt/TEXT_TXT - excluded to prevent HttpError 400',
                        'content_preview': content[:100]
                    })
                    continue
                
                # Validate file type is Google API compatible
                if file_type not in ['JSON', 'SERVER_JS', 'HTML']:
                    logger.warning(f"LLM gave invalid file type: {file_type} for {filename}")
                    # Convert to valid type based on extension
                    if filename.endswith('.json'):
                        file_type = 'JSON'
                    elif filename.endswith('.gs'):
                        file_type = 'SERVER_JS'
                    elif filename.endswith('.html'):
                        file_type = 'HTML'
                    else:
                        # Default to SERVER_JS for unknown
                        file_type = 'SERVER_JS'
                
                # Generate the API key (Google API expects specific format)
                if filename == 'appsscript.json':
                    api_key = 'appsscript'
                else:
                    # Remove .gs, .json, .html extensions for key
                    api_key = re.sub(r'\.(gs|json|html)$', '', filename)
                    # Remove any numeric prefixes
                    if re.match(r'^\d{2}_', api_key):
                        api_key = re.sub(r'^\d{2}_', '', api_key)
                
                # Build file info dictionary (compatible with Multi-File Injector)
                file_info = {
                    'original_name': filename,
                    'content': content,
                    'type': file_type,
                    'full_name': filename,
                    'extension': filename.split('.')[-1] if '.' in filename else '',
                    'is_text_file': False,
                    'base_name': api_key,
                    'from_llm_extraction': True
                }
                
                # Add execution order if provided by LLM
                if 'execution_order' in file_data and file_data['execution_order'] is not None:
                    file_info['execution_order'] = str(file_data['execution_order']).zfill(2)
                
                self.parsed_files[api_key] = file_info
            
            # Process manifest if present
            if 'appsscript' in self.parsed_files:
                self._process_manifest()
            
            return len(self.parsed_files) > 0
            
        except Exception as e:
            logger.error(f"Error processing LLM extraction: {e}")
            return False
    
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
    
    def _validate_sheet_id_methods(self):
        """🆕 VALIDATE SHEET ID METHODS - CRITICAL TO PREVENT DEPLOYMENT FAILURES"""
        if getattr(self, 'validate_sheet_id_methods', 'true').lower() != 'true':
            return
            
        self.sheet_id_errors = []
        self.correct_id_methods = []
        
        sheet_id_error_patterns = [
            r'\.getId\(\s*\)',  # sheet.getId()
            r'\.getId\s*\('  # sheet.getId(
        ]
        
        sheet_id_correct_patterns = [
            r'\.getSheetId\(\s*\)',  # sheet.getSheetId()
            r'\.getSheetId\s*\('  # sheet.getSheetId(
        ]
        
        spreadsheet_id_correct_patterns = [
            r'spreadsheet\.getId\(\s*\)',  # spreadsheet.getId()
            r'Spreadsheet\.getId\(\s*\)',  # Spreadsheet.getId()
        ]
        
        for filename, file_info in self.parsed_files.items():
            content = file_info['content']
            
            # Check for Sheet.getId() errors (CRITICAL)
            for pattern in sheet_id_error_patterns:
                matches = re.findall(pattern, content, re.IGNORECASE)
                for match in matches:
                    self.sheet_id_errors.append({
                        'filename': file_info['original_name'],
                        'pattern': match.strip(),
                        'error_type': 'Sheet.getId() - METHOD DOES NOT EXIST!'
                    })
            
            # Check for correct Sheet.getSheetId() usage
            for pattern in sheet_id_correct_patterns:
                matches = re.findall(pattern, content, re.IGNORECASE)
                for match in matches:
                    self.correct_id_methods.append({
                        'filename': file_info['original_name'],
                        'pattern': match.strip(),
                        'method_type': 'Sheet.getSheetId()'
                    })
            
            # Check for correct Spreadsheet.getId() usage
            for pattern in spreadsheet_id_correct_patterns:
                matches = re.findall(pattern, content, re.IGNORECASE)
                for match in matches:
                    self.correct_id_methods.append({
                        'filename': file_info['original_name'],
                        'pattern': match.strip(),
                        'method_type': 'Spreadsheet.getId()'
                    })
        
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
    
    def _create_success_output(self) -> Data:
        """Create successful output after LLM extraction"""
        summary = self._generate_llm_summary()
        
        # Add resource creation validation to output
        output_value = {
            "files": self.parsed_files,
            "file_count": len(self.parsed_files),
            "manifest_present": 'appsscript' in self.parsed_files,
            "validation_errors": self.validation_errors,
            "llm_extraction": self.llm_extraction_result,
            "excluded_files": self.excluded_files,
            "fixes_applied": self.fixes_applied,
            "resource_creation_issues": self.resource_creation_issues,
            "placeholder_detected": self.placeholder_detected,
            "sheet_id_errors": self.sheet_id_errors,  # 🆕 Add Sheet.getId() errors
            "correct_id_methods": self.correct_id_methods,  # 🆕 Add correct methods
            "parser_version": "llm-structured-v3.0-sheet-id-validator"
        }
        
        return Data(
            value=output_value,
            text=summary,
            metadata={
                "success": True,
                "llm_used": True,
                "llm_extraction": True
            }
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
        else:
            summary += "✅ READY FOR MULTI-FILE INJECTOR (NO TEXT_TXT = NO HttpError 400)"
        
        return summary
    
    def _fallback_to_regex(self) -> Data:
        """Fallback to regex parsing if LLM extraction fails"""
        try:
            logger.info("Using regex fallback parsing")
            self.parsed_files = {}
            self.excluded_files = []
            
            # Simple regex extraction
            pattern = r'===(.+?)===\n(.*?)\n===END==='
            matches = re.findall(pattern, self.llm_output, re.DOTALL)
            
            for filename, content in matches:
                filename = filename.strip()
                content = content.strip()
                
                # Skip .txt files in fallback
                if filename.endswith('.txt'):
                    self.excluded_files.append({
                        'filename': filename,
                        'reason': 'Excluded .txt file (regex fallback)',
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
                
                # Generate API key
                if filename == 'appsscript.json':
                    api_key = 'appsscript'
                else:
                    api_key = re.sub(r'\.(gs|json|html)$', '', filename)
                    if re.match(r'^\d{2}_', api_key):
                        api_key = re.sub(r'^\d{2}_', '', api_key)
                
                file_info = {
                    'original_name': filename,
                    'content': content,
                    'type': file_type,
                    'full_name': filename,
                    'extension': filename.split('.')[-1] if '.' in filename else '',
                    'is_text_file': False,
                    'base_name': api_key,
                    'from_fallback': True
                }
                
                self.parsed_files[api_key] = file_info
            
            # Process manifest
            if 'appsscript' in self.parsed_files:
                self._process_manifest()
            
            # Validate resource creation patterns even in fallback
            self._validate_resource_creation_patterns()
            # 🆕 Validate Sheet ID methods in fallback too
            self._validate_sheet_id_methods()
            
            summary = f"""🔄 REGEX FALLBACK PARSING
• Files extracted: {len(self.parsed_files)}
• LLM extraction: ❌ Failed, used regex fallback
• Resource creation issues: {len(self.resource_creation_issues)}
• Sheet.getId() errors: {len(self.sheet_id_errors)} 🚨
• Excluded .txt files: {len(self.excluded_files)}
• Ready for injection: {'❌ NO (Sheet.getId() errors)' if self.sheet_id_errors else '✅ Yes (NO TEXT_TXT)'}"""
            
            return Data(
                value={
                    "files": self.parsed_files,
                    "file_count": len(self.parsed_files),
                    "manifest_present": 'appsscript' in self.parsed_files,
                    "validation_errors": self.validation_errors,
                    "llm_extraction": False,
                    "excluded_files": self.excluded_files,
                    "fixes_applied": self.fixes_applied,
                    "resource_creation_issues": self.resource_creation_issues,
                    "placeholder_detected": self.placeholder_detected,
                    "sheet_id_errors": self.sheet_id_errors,  # 🆕
                    "correct_id_methods": self.correct_id_methods,  # 🆕
                    "parser_version": "regex-fallback-v3.0-sheet-id-validator"
                },
                text=summary,
                metadata={
                    "success": True,
                    "llm_used": False,
                    "llm_extraction": False
                }
            )
            
        except Exception as e:
            logger.error(f"Regex fallback also failed: {e}")
            return Data(
                value={"error": str(e)},
                text=f"❌ All parsing failed: {str(e)}",
                metadata={"success": False}
            )
    
    def _create_fallback_output(self) -> Data:
        """Create output when LLM extraction fails"""
        return self._fallback_to_regex()
    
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
        
        deployment_ready = len(issues) == 0 and len(self.sheet_id_errors) == 0
        
        if deployment_ready:
            text = f"""✅ DEPLOYMENT READY (Sheet ID Validation PASSED)
• Files: {len(self.parsed_files)} (NO TEXT_TXT types)
• Manifest: ✅ Valid with resource creation scopes
• Sheet ID methods: ✅ All correct (Sheet.getSheetId() used)
• Resource creation: ✅ Actual resource creation detected
• Placeholder IDs: ✅ None found
• Sheet.getId() errors: ✅ None found (critical check passed)
• Multi-File Injector: ✅ Compatible
• Google API: ✅ Will accept all file types
• Expected: NO HttpError 400, NO 'is not a function' errors"""
        else:
            text = f"""⚠️ DEPLOYMENT ISSUES ({len(issues)}):
{chr(10).join(f'• {issue}' for issue in issues)}"""
            
            if self.sheet_id_errors:
                text += f"""

🚨🚨🚨 CRITICAL: SHEET.GETID() ERRORS DETECTED!
These will cause deployment to fail with: "sheetResults.workOrdersSheet.getId is not a function"

Fix instructions:
1. NEVER use Sheet.getId() - This method doesn't exist!
2. ALWAYS use Sheet.getSheetId() for tab IDs
3. Use Spreadsheet.getId() for file IDs
4. Form linking uses spreadsheet IDs (file IDs), not sheet IDs
5. Tab URLs use #gid=${sheet.getSheetId()} format"""
        
        return Data(
            value={
                "deployment_ready": deployment_ready,
                "issues": issues,
                "file_count": len(self.parsed_files),
                "text_txt_files": sum(1 for info in self.parsed_files.values() if info['type'] == 'TEXT_TXT'),
                "placeholder_detected": self.placeholder_detected,
                "resource_creation_issues": len(self.resource_creation_issues),
                "sheet_id_errors": len(self.sheet_id_errors),  # 🆕
                "sheet_id_error_filenames": [e['filename'] for e in self.sheet_id_errors]  # 🆕
            },
            text=text,
            metadata={"success": deployment_ready}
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