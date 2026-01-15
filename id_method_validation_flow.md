flowchart TD
    Code["Generated Code"] --> Parser["📄 LLM Output Parser"]
    
    Parser --> Check1["🔍 Scan for Sheet.getId()<br/>pattern detection"]
    
    Check1 -->|Found Sheet.getId()| Fail1["❌ CRITICAL FAILURE<br/>Reject entire code package<br/>Sheet.getId() doesn't exist"]
    
    Check1 -->|NO Sheet.getId()| Check2["✅ Check for Sheet.getSheetId()<br/>Required for tab IDs"]
    
    Check2 -->|Found Sheet.getSheetId()| Check3["✅ Check form linking<br/>Must use spreadsheet.getId()"]
    
    Check2 -->|NO Sheet.getSheetId()| Fail2["❌ MISSING REQUIRED METHOD<br/>Sheet.getSheetId() not found<br/>Tab IDs can't be retrieved"]
    
    Check3 -->|Form links to spreadsheet| Check4["✅ Check tab URL format<br/>Must use #gid=${sheet.getSheetId()}"]
    
    Check3 -->|Form links to sheet| Fail3["❌ WRONG LINKING<br/>Forms linked to sheet (tab)<br/>instead of spreadsheet (file)"]
    
    Check4 -->|Correct URL format| Success["✅ VALIDATION PASSED<br/>• NO Sheet.getId() errors<br/>• Correct Sheet.getSheetId() usage<br/>• Proper form linking<br/>• Correct tab URLs"]
    
    Check4 -->|Wrong URL format| Fail4["❌ URL FORMAT ERROR<br/>Tab URLs don't use #gid=<br/>or use wrong ID"]
    
    Success --> PassToInjector["🧩 Pass to Multi-File Injector<br/>Ready for deployment"]
    
    Fail1 --> RequestRegeneration["🔄 Request Code Regeneration<br/>With correct ID methods"]
    
    Fail2 --> RequestRegeneration
    
    Fail3 --> RequestRegeneration
    
    Fail4 --> RequestRegeneration