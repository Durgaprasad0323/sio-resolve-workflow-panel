$ErrorActionPreference = 'Stop'

try {
    $sourceScript = Join-Path $PSScriptRoot 'SIO Video Assistant.py'
    $sourceSetupHelper = Join-Path $PSScriptRoot 'open-ai-assistant-setup.ps1'
    $pluginRoot = Join-Path $env:ProgramData 'Blackmagic Design\DaVinci Resolve\Support\Workflow Integration Plugins'
    $destinationScript = Join-Path $pluginRoot 'SIO Video Assistant.py'
    $destinationSetupHelper = Join-Path $pluginRoot 'open-ai-assistant-setup.ps1'

    if (-not (Test-Path -LiteralPath $sourceScript -PathType Leaf)) {
        throw "SIO Workflow Integration script was not found: $sourceScript"
    }
    if (-not (Test-Path -LiteralPath $sourceSetupHelper -PathType Leaf)) {
        throw "SIO AI Assistant setup helper was not found: $sourceSetupHelper"
    }

    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Windows administrator access is required to install the Resolve panel.'
    }

    New-Item -ItemType Directory -Path $pluginRoot -Force | Out-Null
    Copy-Item -LiteralPath $sourceScript -Destination $destinationScript -Force
    Copy-Item -LiteralPath $sourceSetupHelper -Destination $destinationSetupHelper -Force
    Write-Host "SIO Video Assistant installed to:`n$destinationScript`n$destinationSetupHelper" -ForegroundColor Green
    Write-Host 'Restart DaVinci Resolve. Then open Workspace > Workflow Integrations > SIO Video Assistant.' -ForegroundColor Cyan
}
catch {
    Write-Host "SIO installation did not finish:`n$($_.Exception.Message)" -ForegroundColor Red
}

Read-Host 'Press Enter to close this installer'
