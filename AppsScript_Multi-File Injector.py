import json
from typing import Dict, List
from datetime import datetime
import googleapiclient.discovery
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.errors import HttpError

from lfx.custom.custom_component.component import Component
from lfx.io import (
    MessageTextInput,
    SecretStrInput,
    Output,
    BoolInput,
    DropdownInput,
    DataInput
)
from lfx.schema.data import Data
from lfx.log.logger import logger

class MultiFileInjector(Component):
    """
    LangFlow Component: Apps Script Multi-File Injector
    Injects files and outputs script_id for chain connection
    """
    
    display_name = "Apps Script: Multi-File Injector"
    description = "Injects files into Apps Script project and outputs script_id for chain"
    icon = "upload"
    name = "MultiFileInjector"
    
    inputs = [
        MessageTextInput(
            name="script_id",
            display_name="Script Project ID",
            info="ID of the target Apps Script project",
            required=True
        ),
        
        DataInput(
            name="parsed_files",
            display_name="Parsed Files Data",
            info="Connect LLMOutputParser.parsed_files output here",
            required=True
        ),
        
        DropdownInput(
            name="injection_mode",
            display_name="Injection Mode",
            info="How to handle existing files",
            options=["replace_all", "merge_update", "replace_code_only"],
            value="merge_update",
            required=False
        ),
        
        BoolInput(
            name="backup_first",
            display_name="Backup First",
            info="Download current project as backup before injection",
            value=True,
            required=False,
            advanced=True
        ),
        
        SecretStrInput(
            name="client_id",
            display_name="OAuth Client ID",
            required=True
        ),
        
        SecretStrInput(
            name="client_secret",
            display_name="OAuth Client Secret",
            required=True
        ),
        
        SecretStrInput(
            name="refresh_token",
            display_name="Refresh Token",
            required=True
        )
    ]
    
    outputs = [
        # Primary output: Complete injection result (for chaining)
        Output(display_name="Injection Result", name="injection_result", method="get_injection_result"),
        # Secondary output: Just the script_id (for easy connection to DeploymentManager)
        Output(display_name="Script ID", name="script_id_output", method="get_script_id"),
        # Backup info (optional)
        Output(display_name="Backup Info", name="backup_info", method="get_backup_info")
    ]
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.last_injection_result = None
        self.backup_data = None
        self.file_status = {}
        self.project_script_id = ""
    
    def _get_authenticated_service(self):
        try:
            scopes_list = [
                'https://www.googleapis.com/auth/script.projects',
                'https://www.googleapis.com/auth/drive'
            ]
            
            creds = Credentials(
                token=None,
                refresh_token=self.refresh_token,
                client_id=self.client_id,
                client_secret=self.client_secret,
                token_uri="https://oauth2.googleapis.com/token",
                scopes=scopes_list
            )
            
            creds.refresh(Request())
            logger.info("Authenticated with Apps Script API")
            return googleapiclient.discovery.build('script', 'v1', credentials=creds)
            
        except Exception as e:
            logger.error(f"OAuth2 authentication failed: {e}")
            raise
    
    def _extract_files_from_data(self, data_input) -> Dict:
        """Extract files dictionary from Data input"""
        if isinstance(data_input, Data):
            if hasattr(data_input, 'value'):
                data_value = data_input.value
                if isinstance(data_value, dict) and 'files' in data_value:
                    return data_value['files']
                elif isinstance(data_value, dict):
                    return data_value
            
            if hasattr(data_input, 'text') and data_input.text:
                try:
                    parsed = json.loads(data_input.text)
                    if isinstance(parsed, dict):
                        return parsed.get('files', parsed)
                except:
                    pass
        elif isinstance(data_input, dict):
            return data_input.get('files', data_input)
        
        logger.warning(f"Could not extract files from input type: {type(data_input)}")
        return {}
    
    def _normalize_file_info(self, file_name: str, file_type: str) -> Dict:
        base_name = file_name
        if file_name.endswith('.gs'):
            base_name = file_name[:-3]
            api_type = 'SERVER_JS'
            full_name = file_name
        elif file_name.endswith('.js'):
            base_name = file_name[:-3]
            api_type = 'SERVER_JS'
            full_name = file_name.replace('.js', '.gs')
        elif file_name.endswith('.html'):
            base_name = file_name[:-5]
            api_type = 'HTML'
            full_name = file_name
        elif file_name.endswith('.json'):
            base_name = file_name[:-5]
            api_type = 'JSON'
            full_name = file_name
        else:
            api_type = file_type
            if api_type == 'SERVER_JS':
                full_name = f"{file_name}.gs"
            elif api_type == 'HTML':
                full_name = f"{file_name}.html"
            else:
                full_name = f"{file_name}.json"
        
        if base_name.lower() == 'appsscript':
            base_name = 'appsscript'
            api_type = 'JSON'
            full_name = 'appsscript.json'
        
        return {
            'normalized_name': base_name,
            'full_name': full_name,
            'api_type': api_type
        }
    
    def execute_injection(self) -> Dict:
        """Main injection logic - returns dict result"""
        start_time = datetime.now()
        
        script_id = getattr(self, 'script_id', '')
        parsed_files_input = getattr(self, 'parsed_files', None)
        injection_mode = getattr(self, 'injection_mode', 'merge_update')
        backup_first = getattr(self, 'backup_first', True)
        
        self.project_script_id = script_id  # Store for outputs
        
        if not script_id:
            return {
                "status": "error", 
                "error_message": "Script ID is required",
                "metadata": {"success": False}
            }
        
        if not parsed_files_input:
            return {
                "status": "error", 
                "error_message": "No parsed files input",
                "metadata": {"success": False}
            }
        
        try:
            # 🆕 SECURITY GATE: Check parser success metadata
            if isinstance(parsed_files_input, Data):
                parser_success = parsed_files_input.metadata.get('success', True)
                if not parser_success:
                    validation_summary = parsed_files_input.text if hasattr(parsed_files_input, 'text') else "Unknown validation error"
                    logger.error(f"Injection BLOCKED by parser: {validation_summary}")
                    return {
                        "status": "error",
                        "error_message": f"INJECTION BLOCKED: Parser detected critical errors or truncation. Fix the code before injecting.\n\nDetails:\n{validation_summary}",
                        "metadata": {"success": False}
                    }

            files_to_inject = self._extract_files_from_data(parsed_files_input)
            
            if not files_to_inject:
                return {
                    "status": "error", 
                    "error_message": "No files to inject",
                    "metadata": {"success": False}
                }
            
            logger.info(f"Preparing to inject {len(files_to_inject)} files into {script_id}")
            
            service = self._get_authenticated_service()
            
            if backup_first:
                try:
                    project = service.projects().get(scriptId=script_id).execute()
                    self.backup_data = {
                        'script_id': script_id,
                        'timestamp': datetime.now().isoformat(),
                        'files': project.get('files', []),
                        'total_files': len(project.get('files', []))
                    }
                    logger.info(f"Backup created with {self.backup_data['total_files']} files")
                except Exception as e:
                    logger.warning(f"Could not create backup: {e}")
                    self.backup_data = None
            
            project = service.projects().get(scriptId=script_id).execute()
            current_files = project.get('files', [])
            
            current_files_dict = {}
            for file in current_files:
                name = file.get('name', '')
                current_files_dict[name] = file
            
            updated_files = []
            injected_count = 0
            updated_count = 0
            self.file_status = {}
            
            for file_key, file_info in files_to_inject.items():
                if isinstance(file_info, str):
                    original_name = f"{file_key}.gs"
                    content = file_info
                    file_type = 'SERVER_JS'
                else:
                    original_name = file_info.get('original_name', file_key)
                    content = file_info.get('content', '')
                    file_type = file_info.get('type', 'SERVER_JS')
                
                if not content or not content.strip():
                    continue
                
                normalized = self._normalize_file_info(original_name, file_type)
                normalized_name = normalized['normalized_name']
                full_name = normalized['full_name']
                api_type = normalized['api_type']
                
                file_exists = normalized_name in current_files_dict
                action = "updated" if file_exists else "created"
                
                file_entry = {
                    'name': normalized_name,
                    'type': api_type,
                    'source': content.strip()
                }
                
                if injection_mode == 'replace_all':
                    updated_files.append(file_entry)
                elif injection_mode == 'merge_update':
                    if file_exists:
                        existing_file = current_files_dict[normalized_name]
                        existing_file['source'] = content.strip()
                        existing_file['type'] = api_type
                        updated_files.append(existing_file)
                    else:
                        updated_files.append(file_entry)
                elif injection_mode == 'replace_code_only':
                    if normalized_name == 'appsscript':
                        if normalized_name in current_files_dict:
                            updated_files.append(current_files_dict[normalized_name])
                        else:
                            updated_files.append(file_entry)
                    else:
                        updated_files.append(file_entry)
                
                self.file_status[normalized_name] = {
                    'action': action,
                    'original_name': original_name,
                    'full_name': full_name,
                    'type': api_type,
                    'content_length': len(content.strip())
                }
                
                if file_exists:
                    updated_count += 1
                else:
                    injected_count += 1
            
            if injection_mode != 'replace_all':
                for file_name, file_data in current_files_dict.items():
                    if file_name not in [f['name'] for f in updated_files]:
                        updated_files.append(file_data)
            
            manifest_present = any(f.get('name') == 'appsscript' for f in updated_files)
            if not manifest_present:
                logger.info("Adding default manifest file")
                default_manifest = {
                    "timeZone": "America/New_York",
                    "dependencies": {},
                    "exceptionLogging": "STACKDRIVER",
                    "runtimeVersion": "V8",
                    "oauthScopes": [
                        "https://www.googleapis.com/auth/script.external_request",
                        "https://www.googleapis.com/auth/userinfo.email"
                    ]
                }
                
                updated_files.append({
                    'name': 'appsscript',
                    'type': 'JSON',
                    'source': json.dumps(default_manifest, indent=2)
                })
                
                self.file_status['appsscript'] = {
                    'action': 'added_default',
                    'original_name': 'appsscript.json',
                    'full_name': 'appsscript.json',
                    'type': 'JSON'
                }
            
            logger.info(f"Updating project with {len(updated_files)} files")
            response = service.projects().updateContent(
                scriptId=script_id,
                body={"files": updated_files}
            ).execute()
            
            processing_time = (datetime.now() - start_time).total_seconds()
            
            result = {
                "status": "success",
                "script_id": script_id,
                "files_injected": injected_count,
                "files_updated": updated_count,
                "total_files": len(updated_files),
                "processing_time": processing_time,
                "injection_mode": injection_mode,
                "backup_created": self.backup_data is not None,
                "file_status": self.file_status,
                "timestamp": datetime.now().isoformat(),
                "component": "MultiFileInjector"
            }
            
            self.last_injection_result = result
            logger.info(f"Injection successful: {injected_count} new, {updated_count} updated")
            
            return result
            
        except HttpError as e:
            error_msg = str(e)
            logger.error(f"HTTP Error: {error_msg}")
            
            if "must include a manifest file" in error_msg:
                error_msg = "Missing or invalid appsscript.json manifest"
            
            return {
                "status": "error",
                "error_message": error_msg,
                "script_id": script_id,
                "backup_available": self.backup_data is not None,
                "metadata": {"success": False}
            }
            
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Error: {error_msg}")
            
            return {
                "status": "error",
                "error_message": error_msg,
                "script_id": script_id,
                "metadata": {"success": False}
            }
    
    def get_injection_result(self) -> Data:
        """Primary output: Complete injection result"""
        if self.last_injection_result is None:
            self.last_injection_result = self.execute_injection()
        
        result = self.last_injection_result
        
        if result.get("status") == "success":
            file_names = [info['full_name'] for info in result.get('file_status', {}).values()]
            text = f"""✅ Successfully injected files to: {result['script_id']}

• Created: {result['files_injected']} files
• Updated: {result['files_updated']} files
• Total: {result['total_files']} files
• Time: {result['processing_time']:.2f}s

Files: {', '.join(file_names[:5])}{'...' if len(file_names) > 5 else ''}"""
        else:
            text = f"❌ Injection failed: {result.get('error_message', 'Unknown error')}"
        
        return Data(
            value=result,
            text=text,
            metadata={
                "success": result.get("status") == "success",
                "script_id": result.get("script_id", ""),
                "component": "MultiFileInjector"
            }
        )
    
    def get_script_id(self) -> Data:
        """Secondary output: Just the script_id for easy chaining"""
        if self.last_injection_result is None:
            self.last_injection_result = self.execute_injection()
        
        script_id = self.last_injection_result.get("script_id", "")
        
        if script_id:
            return Data(
                value=script_id,
                text=f"Script ID: {script_id}",
                metadata={
                    "success": self.last_injection_result.get("status") == "success",
                    "source_component": "MultiFileInjector",
                    "extracted_from": "injection_result"
                }
            )
        
        return Data(
            value="",
            text="No script ID available",
            metadata={"success": False}
        )
    
    def get_backup_info(self) -> Data:
        """Optional output: Backup information"""
        if not self.backup_data:
            return Data(
                value={"backup": None},
                text="No backup created",
                metadata={"success": True}
            )
        
        text = f"""Backup Information:
• Script ID: {self.backup_data['script_id']}
• Timestamp: {self.backup_data['timestamp']}
• Files backed up: {self.backup_data['total_files']}"""
        
        return Data(
            value=self.backup_data,
            text=text,
            metadata={"success": True}
        )