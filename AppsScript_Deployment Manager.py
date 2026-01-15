import json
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
    DropdownInput,
    IntInput,
    DataInput
)
from lfx.schema.data import Data
from lfx.log.logger import logger

class DeploymentManager(Component):
    """
    Deployment Manager for Google Apps Script - Chain Compatible
    Accepts script_id from direct input OR injection data
    """
    
    display_name = "Apps Script: Deployment Manager"
    description = "Creates deployments - connects to MultiFileInjector"
    icon = "upload-cloud"
    name = "DeploymentManager"
    
    inputs = [
        # Option 1: Direct script_id input
        MessageTextInput(
            name="gs_script_id", 
            display_name="Script Project ID",
            info="Google Apps Script project ID (optional if connecting injection)",
            required=False
        ),
        
        # Option 2: Connect injection result from MultiFileInjector
        DataInput(
            name="injection_data", 
            display_name="Injection Result",
            info="Connect from MultiFileInjector.injection_result or script_id_output",
            required=False
        ),
        
        # Deployment settings
        DropdownInput(
            name="deploy_purpose", 
            display_name="Deployment Purpose",
            options=["API_EXECUTION", "WEB_ACCESS"], 
            value="API_EXECUTION", 
            required=True,
            info="How will this deployment be used?"
        ),
        
        MessageTextInput(
            name="deploy_description", 
            display_name="Deployment Description",
            value="Deployment via LangFlow", 
            required=True
        ),
        
        IntInput(
            name="version_number", 
            display_name="Version Number", 
            info="Set to 0 to create new version", 
            value=0, 
            advanced=True
        ),
        
        DropdownInput(
            name="deploy_operation", 
            display_name="Deployment Operation",
            options=["create", "list", "get", "delete", "update"], 
            value="create", 
            required=True
        ),
        
        MessageTextInput(
            name="target_deployment_id", 
            display_name="Target Deployment ID",
            required=False, 
            advanced=True,
            info="Existing deployment ID for get/delete/update"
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
        )
    ]
    
    outputs = [
        Output(display_name="Deployment Result", name="deployment_result", method="create_deployment"),
        Output(display_name="Script ID", name="extracted_script_id", method="extract_script_id"),
        Output(display_name="Usage Guide", name="usage_guide", method="get_usage_guide")
    ]
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.script_id = ""
        self.deployment_id = ""
        self.deployment_result_data = None
        self.deploy_purpose_value = "API_EXECUTION"
    
    def _extract_script_id_from_inputs(self) -> str:
        """Extract script_id from either direct input or injection data"""
        # Try direct input first
        script_id = getattr(self, 'gs_script_id', '')
        
        # If not provided, try to extract from injection_data
        if not script_id:
            injection_data = getattr(self, 'injection_data', None)
            
            if injection_data:
                logger.info("Extracting script_id from injection_data")
                
                # Method 1: From Data.value
                if hasattr(injection_data, 'value'):
                    if isinstance(injection_data.value, dict):
                        script_id = injection_data.value.get('script_id', '')
                    elif isinstance(injection_data.value, str) and injection_data.value.strip():
                        # Might be just the script_id as string
                        script_id = injection_data.value
                
                # Method 2: From Data.metadata
                if not script_id and hasattr(injection_data, 'metadata'):
                    script_id = injection_data.metadata.get('script_id', '')
                
                # Method 3: From Data.text (parse)
                if not script_id and hasattr(injection_data, 'text'):
                    text = injection_data.text
                    # Look for patterns like "Script ID: XXXXX"
                    import re
                    pattern = r"Script\s*ID[:\s]+([\w-]+)"
                    match = re.search(pattern, text, re.IGNORECASE)
                    if match:
                        script_id = match.group(1)
        
        return script_id.strip()
    
    def _get_authenticated_service(self):
        """Authenticate with Google Apps Script API."""
        try:
            creds = Credentials(
                token=None,
                refresh_token=self.oauth_refresh_token,
                client_id=self.oauth_client_id,
                client_secret=self.oauth_client_secret,
                token_uri="https://oauth2.googleapis.com/token",
                scopes=[
                    'https://www.googleapis.com/auth/script.projects',
                    'https://www.googleapis.com/auth/script.deployments'
                ]
            )
            creds.refresh(Request())
            logger.info("Authentication successful")
            return googleapiclient.discovery.build('script', 'v1', credentials=creds)
        except Exception as e:
            logger.error(f"OAuth2 authentication failed: {e}")
            raise
    
    def _create_new_version(self, service, script_id):
        """Create a new version from the current project head."""
        try:
            logger.info(f"Creating new version for script {script_id}")
            version = service.projects().versions().create(
                scriptId=script_id,
                body={}
            ).execute()
            version_number = version.get('versionNumber')
            logger.info(f"Created version {version_number}")
            return version_number
        except Exception as e:
            logger.error(f"Failed to create version: {e}")
            raise
    
    def create_deployment(self) -> Data:
        """Main method to create deployment - handles both input methods"""
        start_time = datetime.now()
        
        # Extract script_id from available inputs
        self.script_id = self._extract_script_id_from_inputs()
        
        if not self.script_id:
            return Data(
                value={"status": "error", "error_message": "Script ID is required"},
                text="❌ Script ID is required. Provide directly or connect injection data.",
                metadata={"success": False}
            )
        
        # Get other inputs
        self.deploy_purpose_value = getattr(self, 'deploy_purpose', 'API_EXECUTION')
        deploy_description = getattr(self, 'deploy_description', 'Deployment via LangFlow')
        version_number = getattr(self, 'version_number', 0)
        deploy_operation = getattr(self, 'deploy_operation', 'create')
        target_deployment_id = getattr(self, 'target_deployment_id', '')
        
        logger.info(f"Starting {deploy_operation} for script {self.script_id}")
        
        try:
            service = self._get_authenticated_service()
            result = None
            
            if deploy_operation == "create":
                # If version_number is 0, create a new version from head
                if version_number == 0:
                    version_number = self._create_new_version(service, self.script_id)
                
                full_description = f"[{self.deploy_purpose_value}] {deploy_description}"
                
                deployment_body = {
                    "versionNumber": version_number,
                    "description": full_description,
                    "manifestFileName": "appsscript"
                }
                
                logger.info(f"Creating Web App deployment: {full_description}")
                
                result = service.projects().deployments().create(
                    scriptId=self.script_id,
                    body=deployment_body
                ).execute()
                
                self.deployment_id = result.get("deploymentId")
                logger.info(f"✅ Created Web App deployment: {self.deployment_id}")
                
            elif deploy_operation == "list":
                deployments = service.projects().deployments().list(
                    scriptId=self.script_id
                ).execute().get("deployments", [])
                result = {"deployments": deployments}
                
            elif deploy_operation == "get":
                if not target_deployment_id:
                    return Data(
                        value={"status": "error", "error_message": "Deployment ID required for get"},
                        text="❌ Deployment ID required for get operation",
                        metadata={"success": False}
                    )
                result = service.projects().deployments().get(
                    scriptId=self.script_id,
                    deploymentId=target_deployment_id
                ).execute()
                
            elif deploy_operation == "delete":
                if not target_deployment_id:
                    return Data(
                        value={"status": "error", "error_message": "Deployment ID required for delete"},
                        text="❌ Deployment ID required for delete operation",
                        metadata={"success": False}
                    )
                service.projects().deployments().delete(
                    scriptId=self.script_id,
                    deploymentId=target_deployment_id
                ).execute()
                result = {"status": "deleted", "deployment_id": target_deployment_id}
                
            elif deploy_operation == "update":
                if not target_deployment_id:
                    return Data(
                        value={"status": "error", "error_message": "Deployment ID required for update"},
                        text="❌ Deployment ID required for update operation",
                        metadata={"success": False}
                    )
                if version_number == 0:
                    version_number = self._create_new_version(service, self.script_id)
                
                deployment_body = {
                    "deploymentConfig": {
                        "versionNumber": version_number,
                        "description": deploy_description,
                        "manifestFileName": "appsscript",
                        "scriptId": self.script_id
                    }
                }
                
                result = service.projects().deployments().update(
                    scriptId=self.script_id,
                    deploymentId=target_deployment_id,
                    body=deployment_body
                ).execute()
            
            processing_time = (datetime.now() - start_time).total_seconds()
            
            # Prepare result data
            result_data = {
                "status": "success",
                "operation": deploy_operation,
                "script_id": self.script_id,
                "deployment_id": self.deployment_id,
                "purpose": self.deploy_purpose_value,
                "deployment_type": "WEB_APP",
                "processing_time_seconds": processing_time,
                "timestamp": datetime.now().isoformat(),
                "component": "DeploymentManager"
            }
            
            # Add operation-specific data
            if deploy_operation == "create" and result:
                result_data.update({
                    "deployment_config": result.get('deploymentConfig', {}),
                    "description": result.get('deploymentConfig', {}).get('description', deploy_description),
                    "version_number": version_number
                })
            elif deploy_operation == "list" and result:
                result_data["deployments"] = result.get('deployments', [])
                result_data["deployments_count"] = len(result_data["deployments"])
            
            self.deployment_result_data = result_data
            
            # Generate success text
            if deploy_operation == "create":
                text = f"""✅ Created Web App Deployment

Deployment ID: {self.deployment_id}
Script ID: {self.script_id}
Purpose: {self.deploy_purpose_value}
Version: {version_number}
Time: {processing_time:.2f}s

📝 Note: All deployments via API are Web App deployments
"""
                
                if self.deploy_purpose_value == "WEB_ACCESS" and self.deployment_id:
                    web_url = f"https://script.google.com/macros/s/{self.deployment_id}/exec"
                    text += f"\n🌐 Web URL: {web_url}"
                
            elif deploy_operation == "list":
                count = result_data.get("deployments_count", 0)
                text = f"📋 Found {count} deployment(s) for {self.script_id}"
            else:
                text = f"✅ {deploy_operation.capitalize()} completed successfully"
            
            return Data(
                value=result_data,
                text=text,
                metadata={
                    "success": True,
                    "script_id": self.script_id,
                    "deployment_id": self.deployment_id,
                    "component": "DeploymentManager"
                }
            )
            
        except HttpError as e:
            error_content = e.content.decode('utf-8') if e.content else str(e)
            error_msg = "Google API Error"
            
            try:
                error_json = json.loads(error_content)
                if 'error' in error_json:
                    error_details = error_json.get('error', {})
                    error_msg = error_details.get('message', error_msg)
            except:
                error_msg = str(e)[:200]
            
            logger.error(f"HTTP Error: {error_msg}")
            
            return Data(
                value={
                    "status": "error",
                    "error_message": error_msg,
                    "script_id": self.script_id,
                    "operation": deploy_operation
                },
                text=f"❌ Error during {deploy_operation}: {error_msg}",
                metadata={"success": False}
            )
            
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Deployment error: {e}")
            
            return Data(
                value={
                    "status": "error",
                    "error_message": error_msg,
                    "script_id": self.script_id,
                    "operation": deploy_operation
                },
                text=f"❌ Error: {str(e)}",
                metadata={"success": False}
            )
    
    def extract_script_id(self) -> Data:
        """Output just the script_id for further chaining"""
        if not self.script_id:
            self.script_id = self._extract_script_id_from_inputs()
        
        if self.script_id:
            return Data(
                value=self.script_id,
                text=f"Extracted Script ID: {self.script_id}",
                metadata={
                    "success": bool(self.script_id),
                    "source": "DeploymentManager",
                    "component": "DeploymentManager"
                }
            )
        
        return Data(
            value="",
            text="No script ID available",
            metadata={"success": False}
        )
    
    def get_usage_guide(self) -> Data:
        """Get usage guide based on deployment purpose"""
        if not self.deployment_result_data:
            return Data(
                value={"message": "No deployment created yet"},
                text="Create a deployment first",
                metadata={"success": False}
            )
        
        purpose = self.deploy_purpose_value
        
        if purpose == "API_EXECUTION":
            guide = {
                "purpose": "API_EXECUTION",
                "script_id": self.script_id,
                "deployment_id": self.deployment_id,
                "usage": "Use with ScriptRunner (dev_mode=true)",
                "api_endpoint": f"https://script.googleapis.com/v1/scripts/{self.script_id}:run",
                "note": "Web App deployment used for API execution via dev mode"
            }
            
            text = f"""🚀 API EXECUTION GUIDE

Script ID: {self.script_id}
Deployment ID: {self.deployment_id}

HOW TO USE:
1. Use ScriptRunner with:
   • Script ID: {self.script_id}
   • Dev Mode: true

2. Direct API call:
   POST https://script.googleapis.com/v1/scripts/{self.script_id}:run
   Body: {{"function": "yourFunction", "devMode": true}}

⚠️ IMPORTANT:
• This is a Web App deployment used for API execution
• Manifest must have executionApi configuration
• Functions must be exported in code
"""
        
        elif purpose == "WEB_ACCESS":
            web_url = f"https://script.google.com/macros/s/{self.deployment_id}/exec" if self.deployment_id else "N/A"
            dev_url = f"https://script.google.com/macros/s/{self.script_id}/dev"
            
            guide = {
                "purpose": "WEB_ACCESS",
                "script_id": self.script_id,
                "deployment_id": self.deployment_id,
                "web_url": web_url,
                "dev_url": dev_url,
                "usage": "Access via web browser",
                "note": "Web App deployment for browser access"
            }
            
            text = f"""🌐 WEB ACCESS GUIDE

Script ID: {self.script_id}
Deployment ID: {self.deployment_id}

ACCESS URLs:
• Production: {web_url}
• Development: {dev_url}

REQUIREMENTS:
• Script must have doGet() or doPost() function
• Or manifest must have webapp configuration

⚠️ IMPORTANT:
• This deployment cannot be executed by ScriptRunner
• It's for web browser access only
"""
        
        else:
            guide = {"purpose": purpose, "script_id": self.script_id}
            text = f"Deployment purpose: {purpose}"
        
        return Data(
            value=guide,
            text=text,
            metadata={
                "success": True,
                "component": "DeploymentManager"
            }
        )