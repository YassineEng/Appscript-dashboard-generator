flowchart TD
    Start["🚀 User Clicks 'Create Resources'"] --> Init["ResourceCreator.initializeSystem()"]
    
    Init --> CreateSheet["📊 CREATE SPREADSHEET<br/>• SpreadsheetApp.create('Food Plant Log')<br/>• spreadsheet.getId() → File ID<br/>• spreadsheet.getUrl() → File URL"]
    
    CreateSheet --> CreateTabs["📑 CREATE SHEETS (Tabs)<br/>• sheet = spreadsheet.getSheets()[0]<br/>• sheet.setName('WorkOrders')<br/>• ✅ sheet.getSheetId() → Tab ID (NUMBER)<br/>• ❌ NEVER sheet.getId()"]
    
    CreateTabs --> CreateForms["📝 CREATE FORMS<br/>• FormApp.create('Maintenance Request')<br/>• form.getId() → Form ID<br/>• form.getPublishedUrl() → Form URL"]
    
    CreateForms --> LinkForms["🔗 LINK FORMS TO SPREADSHEET<br/>• form.setDestination(SPREADSHEET, spreadsheetId)<br/>• ✅ Links to FILE (spreadsheet)<br/>• ❌ NOT to TAB (sheet)"]
    
    LinkForms --> StoreIDs["💾 STORE IDs IN PROPERTIESSERVICE<br/>• scriptProps.setProperty('SPREADSHEET_ID', spreadsheetId)<br/>• scriptProps.setProperty('WORK_ORDERS_SHEET_ID', sheet.getSheetId().toString())<br/>• scriptProps.setProperty('FORM_ID', form.getId())"]
    
    StoreIDs --> CreateURLs["🔗 CREATE TAB URLs<br/>• tabUrl = `${spreadsheet.getUrl()}#gid=${sheet.getSheetId()}`<br/>• scriptProps.setProperty('WORK_ORDERS_TAB_URL', tabUrl)"]
    
    CreateURLs --> SetInitialized["✅ MARK AS INITIALIZED<br/>• Config.setInitialized(true)<br/>• System ready for normal operation"]
    
    SetInitialized --> ReturnSuccess["🎉 RETURN SUCCESS WITH URLs<br/>• Return {success: true, urls: {<br/>  spreadsheet: '...',<br/>  workOrdersTab: '...',<br/>  form: '...'}}"]
    
    ReturnSuccess --> ShowDashboard["📊 SHOW DASHBOARD<br/>• Hide setup wizard<br/>• Display resource URLs<br/>• Enable monitoring features"]
    
    ShowDashboard --> Operational["🏭 SYSTEM OPERATIONAL<br/>• Forms accept submissions<br/>• Sheets log data<br/>• Dashboard shows real-time info"]
    
    %% Error Handling Path
    Init -->|Error: Sheet.getId()| Error1["❌ CRITICAL ERROR<br/>Sheet.getId() is not a function<br/>Deployment will fail"]
    
    CreateSheet -->|Error: Missing drive scope| Error2["❌ PERMISSION ERROR<br/>Missing drive scope in manifest<br/>Can't create resources"]
    
    LinkForms -->|Error: Linking to sheet ID| Error3["❌ LINKING ERROR<br/>Forms linked to sheet ID instead of spreadsheet ID<br/>Data won't flow"]
    
    Error1 --> Reject["🔄 REJECT CODE<br/>Orchestrator must request<br/>regeneration with Sheet.getSheetId()"]
    
    Error2 --> FixManifest["🔧 FIX MANIFEST<br/>Add drive scope<br/>to appsscript.json"]
    
    Error3 --> Regenerate["🔄 REGENERATE CODE<br/>Code Expert must fix<br/>form linking logic"]