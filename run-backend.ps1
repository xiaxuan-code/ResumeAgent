$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location (Join-Path $projectRoot 'backend')
try {
    uvicorn app.main:app --reload
}
finally {
    Pop-Location
}
