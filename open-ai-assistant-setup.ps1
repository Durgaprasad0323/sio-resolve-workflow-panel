$ErrorActionPreference = 'Stop'
$logPath = Join-Path $env:TEMP 'sio-ai-assistant-setup.log'
Set-Content -LiteralPath $logPath -Value ('Started ' + (Get-Date -Format o)) -Encoding UTF8

try {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName UIAutomationClient
    Add-Type -AssemblyName UIAutomationTypes
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class SioKeyboard {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern IntPtr SetActiveWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern IntPtr SetFocus(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint processId);
    [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint idAttach, uint idAttachTo, bool fAttach);
    [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
}
'@

    function Get-WindowProcessId([IntPtr] $windowHandle) {
        $processId = [uint32]0
        [void][SioKeyboard]::GetWindowThreadProcessId($windowHandle, [ref]$processId)
        return [int]$processId
    }

    function Find-ResolveElement([string] $name, [int] $processId) {
        $nameCondition = [System.Windows.Automation.PropertyCondition]::new(
            [System.Windows.Automation.AutomationElement]::NameProperty,
            $name
        )
        $processCondition = [System.Windows.Automation.PropertyCondition]::new(
            [System.Windows.Automation.AutomationElement]::ProcessIdProperty,
            $processId
        )
        $conditions = [System.Windows.Automation.Condition[]]@($nameCondition, $processCondition)
        $condition = [System.Windows.Automation.AndCondition]::new($conditions)
        $root = [System.Windows.Automation.AutomationElement]::RootElement
        return $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $condition)
    }

    function Wait-ForResolveElement([string] $name, [int] $processId, [int] $timeoutMs) {
        $deadline = [DateTime]::UtcNow.AddMilliseconds($timeoutMs)
        while ([DateTime]::UtcNow -lt $deadline) {
            try {
                $element = Find-ResolveElement $name $processId
                if ($element -and -not $element.Current.IsOffscreen) { return $element }
            }
            catch {
                Add-Content -LiteralPath $logPath -Value ('UI Automation lookup retry: ' + $_.Exception.Message) -Encoding UTF8
            }
            Start-Sleep -Milliseconds 200
        }
        return $null
    }

    $resolveProcess = Get-Process -Name Resolve -ErrorAction SilentlyContinue |
        Where-Object { $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle -match 'DaVinci Resolve' } |
        Select-Object -First 1
    if (-not $resolveProcess) {
        throw 'DaVinci Resolve main window was not found. Keep Resolve open and try Integrate again.'
    }

    $alreadyOpen = Wait-ForResolveElement 'AI Assistants Configured' $resolveProcess.Id 300
    if ($alreadyOpen) {
        Add-Content -LiteralPath $logPath -Value 'The AI Assistants Configured dialog was already visible; no menu keys were sent.' -Encoding UTF8
        exit 0
    }

    $targetHwnd = [IntPtr]$resolveProcess.MainWindowHandle
    [void][SioKeyboard]::ShowWindow($targetHwnd, 9)
    $targetPid = [uint32]0
    $targetThread = [SioKeyboard]::GetWindowThreadProcessId($targetHwnd, [ref]$targetPid)
    $currentThread = [SioKeyboard]::GetCurrentThreadId()
    [void][SioKeyboard]::AttachThreadInput($currentThread, $targetThread, $true)
    [void][SioKeyboard]::BringWindowToTop($targetHwnd)
    [void][SioKeyboard]::SetForegroundWindow($targetHwnd)
    [void][SioKeyboard]::SetActiveWindow($targetHwnd)
    [void][SioKeyboard]::SetFocus($targetHwnd)
    [void][SioKeyboard]::AttachThreadInput($currentThread, $targetThread, $false)

    $resolveHasFocus = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        Start-Sleep -Milliseconds 100
        if ((Get-WindowProcessId ([SioKeyboard]::GetForegroundWindow())) -eq $resolveProcess.Id) {
            $resolveHasFocus = $true
            break
        }
    }
    if (-not $resolveHasFocus) {
        throw 'Windows did not give Resolve keyboard focus. No menu keys were sent; keep Resolve in the foreground and retry.'
    }
    Add-Content -LiteralPath $logPath -Value 'Resolve received foreground focus.' -Encoding UTF8

    # Open Resolve's File menu. Prefer invoking its exact accessible menu item;
    # only use the known menu-key sequence if UI Automation cannot expose it.
    [System.Windows.Forms.SendKeys]::SendWait('%f')
    $menuItem = Wait-ForResolveElement 'Setup AI Assistants' $resolveProcess.Id 2500
    $invokedByAutomation = $false
    if ($menuItem) {
        try {
            $invoke = $menuItem.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
            $invoke.Invoke()
            $invokedByAutomation = $true
            Add-Content -LiteralPath $logPath -Value 'Invoked the exact Setup AI Assistants menu item through UI Automation.' -Encoding UTF8
        }
        catch {
            Add-Content -LiteralPath $logPath -Value ('Exact menu item was found but could not be invoked: ' + $_.Exception.Message) -Encoding UTF8
        }
    }

    if (-not $invokedByAutomation) {
        Add-Content -LiteralPath $logPath -Value 'UI Automation did not invoke the exact menu item; using the Resolve 21 File-menu keyboard fallback.' -Encoding UTF8
        [System.Windows.Forms.SendKeys]::SendWait('{END}')
        Start-Sleep -Milliseconds 150
        1..3 | ForEach-Object {
            [System.Windows.Forms.SendKeys]::SendWait('{UP}')
            Start-Sleep -Milliseconds 150
        }
        [System.Windows.Forms.SendKeys]::SendWait('{ENTER}')
    }

    # Do not call this a success merely because the helper ran. Confirm the
    # specific Resolve dialog the user asked for is visible in Resolve's UI.
    $dialog = Wait-ForResolveElement 'AI Assistants Configured' $resolveProcess.Id 10000
    if (-not $dialog) {
        throw "Resolve did not show the 'AI Assistants Configured' dialog. The setup helper log is at $logPath. The SIO panel has been left open."
    }

    Add-Content -LiteralPath $logPath -Value 'Confirmed the visible AI Assistants Configured dialog in Resolve.' -Encoding UTF8
    exit 0
}
catch {
    Add-Content -LiteralPath $logPath -Value ('FAILED: ' + $_.Exception.Message) -Encoding UTF8
    try {
        [void][System.Windows.Forms.MessageBox]::Show(
            $_.Exception.Message,
            'SIO Assistant Setup',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Warning
        )
    }
    catch { }
    exit 1
}
