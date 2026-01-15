flowchart TD
    Start["🧪 Test Deployment Request"] --> OA["🤖 Orchestrator Agent"]
    
    OA -->|"Correct instructions<br/>with Sheet.getSheetId()"| CE["⚙️ Code Expert<br/>(Generates CORRECT code)"]
    
    CE -->|"Code with Sheet.getSheetId()<br/>NO Sheet.getId()"| OA2["🤖 Orchestrator (Validation)"]
    
    OA2 -->|"Validates: PASS<br/>NO Sheet.getId() found"| Parser["📄 LLM Output Parser"]
    
    Parser -->|"Validation: PASS<br/>Correct ID methods detected"| MFI["🧩 Multi-File Injector"]
    
    MFI -->|"Files injected successfully<br/>NO HttpError 400"| DM["🔄 Deployment Manager"]
    
    DM -->|"Web app deployed<br/>Deployment ID created"| Live["🌐 LIVE WEB APP<br/>https://script.google.com/macros/s/..."]
    
    Live --> UserAccess["🧑 User Accesses URL"]
    
    UserAccess -->|"First visit"| SetupWizard["🛠️ Setup Wizard Appears<br/>'Create Resources' button"]
    
    SetupWizard -->|"User clicks button"| Initialize["⚡ initializeSystem() runs"]
    
    Initialize --> CreateResources["🏗️ Resources Created<br/>• Spreadsheet: Food Plant Log<br/>• Forms: Maintenance, Safety, Sanitation<br/>• Automatic linking"]
    
    CreateResources --> SuccessPage["✅ Success Page<br/>Shows ACTUAL URLs:<br/>• Spreadsheet: docs.google.com/...<br/>• Forms: docs.google.com/forms/...<br/>• Dashboard: script.google.com/..."]
    
    SuccessPage --> Operational["🏭 SYSTEM OPERATIONAL<br/>• Forms accept submissions<br/>• Sheets log data<br/>• Dashboard monitors"]
    
    Operational --> Complete["🎉 TEST SUCCESS<br/>• ACTUAL resources created<br/>• NO 'Element not found' errors<br/>• NO 'is not a function' errors<br/>• Zero manual setup required"]