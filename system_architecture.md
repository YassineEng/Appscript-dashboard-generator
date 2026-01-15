flowchart TD
    U["🧑 User Request<br/>'Create food plant maintenance system<br/>with dashboard & forms'"] --> OA["🤖 Orchestrator Agent"]
    
    OA -- "1. Analyzes Request<br/>• Identifies WEB APP pattern<br/>• Notes 'dashboard' keyword<br/>• Detects Forms + Sheets needed" --> CE["⚙️ AppScript Code Expert<br/>(FIXED RESOURCE CREATION)"]
    
    subgraph CE["Code Expert - 4 Tools"]
        direction LR
        MFC["📝 MaintenanceFormsCreatorTool<br/>• FormApp.create()<br/>• P1-P4 priority fields<br/>• setDestination() linking"]
        GSC["📊 GoogleSheetCreatorTool<br/>• SpreadsheetApp.create()<br/>• Sheet.getSheetId() ✅<br/>• Multi-tab structure"]
        WFS["🌐 WebhooksForSheetsTool<br/>• doGet()/doPost() API<br/>• INCOMING sensor data<br/>• External integration"]
        WFF["📨 WebhooksForFormsTool<br/>• onFormSubmit() triggers<br/>• OUTGOING form data<br/>• External webhooks"]
    end
    
    CE -- "2. Returns Code WITH<br/>• ResourceCreator.gs (orchestrator)<br/>• Sheet.getSheetId() NOT Sheet.getId()<br/>• Correct form linking" --> OA
    
    OA -- "3. 'dashboard' keyword detected" --> HUG["🖼️ HTMLUIGeneratorTool<br/>• Maintenance dashboard UI<br/>• Setup wizard for first run<br/>• Resource URL display"]
    HUG -- "Adds Dashboard.html with<br/>setup wizard" --> OA
    
    OA -- "4. Validates: NO Sheet.getId()<br/>NO placeholders<br/>Correct linking" --> P["📦 Complete Package<br/>• Self-creating system<br/>• Correct ID methods<br/>• Ready for deployment"]
    
    P -- "5. Structured output with<br/>===FILENAME=== format" --> LP["📄 LLM Output Parser<br/>(ID Method Validator)"]
    
    subgraph LP["Parser Validation"]
        V1["✅ Check: NO Sheet.getId()"]
        V2["✅ Check: Sheet.getSheetId() present"]
        V3["✅ Check: Form linking to spreadsheets"]
        V4["✅ Check: Tab URLs use #gid="]
    end
    
    LP -- "6. Clean, validated file dict<br/>• NO Sheet.getId() errors<br/>• Correct Google API usage<br/>• Ready for injection" --> MFI["🧩 Multi-File Injector<br/>(Script ID: 1g69wrbL...)"]
    
    MFI -- "7. Injects files to<br/>Google Apps Script project" --> DM["🔄 Deployment Manager"]
    
    DM -- "8. Creates Web App Deployment" --> D
    
    subgraph D["✅ LIVE DEPLOYED SYSTEM"]
        S1["🌐 Web App URL<br/>https://script.google.com/macros/s/..."]
        S2["📊 Actual Google Sheets Created<br/>• Food Plant Maintenance Log<br/>• Multiple tabs with headers"]
        S3["📝 Actual Google Forms Created<br/>• Corrective Maintenance Request<br/>• Safety Incident Report<br/>• Sanitation Compliance Check"]
        S4["🔄 Automatic Linking<br/>• Forms → Sheets connected<br/>• Triggers created<br/>• Data flow established"]
    end
    
    D --> U2["🧑 User Accesses Web App<br/>Sees Setup Wizard → Creates Resources<br/>Gets Working URLs Immediately"]