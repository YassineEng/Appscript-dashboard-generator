flowchart TD
    U["User Request"] --> A{"Analyze Keywords<br/>& Requirements"}
    
    A -->|Contains: 'forms', 'submissions',<br/>'technician input', 'requests'| FORM["📝 FORM-BASED SYSTEM<br/>Primary Tool: MaintenanceFormsCreatorTool"]
    
    A -->|Contains: 'sensor', 'IoT', 'API',<br/>'external data', 'real-time'| SHEET["📊 SHEET-BASED SYSTEM<br/>Primary Tool: GoogleSheetCreatorTool"]
    
    A -->|Contains: 'dashboard', 'web app',<br/>'interface', 'monitoring'| UI["🖼️ UI REQUIRED<br/>Call: HTMLUIGeneratorTool"]
    
    A -->|Contains: 'complete', 'maintenance',<br/>'bidirectional', 'full system'| FULL["🏭 COMPLETE SYSTEM<br/>Use ALL 4 Tools<br/>Full resource creation"]
    
    FORM --> FV["Validate:<br/>• FormApp.create() used<br/>• setDestination() linking<br/>• NO Sheet.getId() errors"]
    
    SHEET --> SV["Validate:<br/>• SpreadsheetApp.create() used<br/>• Sheet.getSheetId() used<br/>• Tab URLs correct"]
    
    UI --> UV["Validate:<br/>• Dashboard.html included<br/>• Setup wizard present<br/>• Resource URLs displayed"]
    
    FULL --> FV2["Validate:<br/>• BOTH form & sheet creation<br/>• Correct ID methods<br/>• Complete ecosystem"]
    
    FV --> OF["Output: Form-Based Package<br/>• Creates actual Forms<br/>• Links to sheets<br/>• Processes submissions"]
    
    SV --> OS["Output: Sheet-Based Package<br/>• Creates actual Sheets<br/>• Handles sensor data<br/>• Real-time monitoring"]
    
    UV --> OU["Output: UI Components<br/>• Dashboard interface<br/>• Setup flow<br/>• URL display"]
    
    FV2 --> OC["Output: Complete Package<br/>• ALL resources created<br/>• Bidirectional data flow<br/>• Working dashboard"]
    
    OF --> S["✅ READY FOR PARSER<br/>(Validate NO Sheet.getId())"]
    OS --> S
    OU --> S
    OC --> S