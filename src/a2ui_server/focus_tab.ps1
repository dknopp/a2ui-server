# Switches to the browser tab showing the canvas and prints the browser's name; prints nothing if there is none.
param([string]$PageUrl, [string]$DefaultBrowser = '')
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type -Namespace Canvas -Name Window -MemberDefinition @'
[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr window, int command);
[DllImport("user32.dll")] public static extern bool IsIconic(IntPtr window);
[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr window);
'@
$element = [Windows.Automation.AutomationElement]
$type = [Windows.Automation.ControlType]
function Get-Condition($kind) { New-Object Windows.Automation.PropertyCondition($element::ControlTypeProperty, $kind) }

# The address of the canvas page the window shows, or nothing if it can't be read yet.
function Read-CanvasUrl($window) {
    foreach ($document in $window.FindAll('Descendants', (Get-Condition $type::Document))) {
        $value = $null
        if ($document.Current.Name -like 'A2UI canvas*' -and
            $document.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern, [ref]$value)) {
            return $value.Current.Value
        }
    }
}

$restore = 9
$minimizeWithoutFocus = 7
$browsers = 'chrome', 'msedge', 'firefox', 'brave', 'vivaldi', 'opera'
$windows = foreach ($window in $element::RootElement.FindAll('Children', [Windows.Automation.Condition]::TrueCondition)) {
    $process = (Get-Process -Id $window.Current.ProcessId -ErrorAction SilentlyContinue).ProcessName
    if ($browsers -contains $process) {
        $handle = [IntPtr]$window.Current.NativeWindowHandle
        [pscustomobject]@{ Window = $window; Browser = $process; Handle = $handle; Minimized = [Canvas.Window]::IsIconic($handle) }
    }
}
foreach ($candidate in $windows | Sort-Object { $_.Browser -ne $DefaultBrowser }, Minimized) {
    $handle = $candidate.Handle
    if ($candidate.Minimized) {
        # A minimized browser doesn't list its tabs, so bring it back to look.
        [void][Canvas.Window]::ShowWindow($handle, $restore)
        Start-Sleep -Milliseconds 500
    }
    foreach ($tab in $candidate.Window.FindAll('Descendants', (Get-Condition $type::TabItem))) {
        # Browsers add notes such as " - Memory usage" after the page's title.
        if ($tab.Current.Name -notmatch '^A2UI canvas($| - )') { continue }
        $pattern = $null
        if (-not $tab.TryGetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern, [ref]$pattern)) { continue }
        $pattern.Select()
        # The title doesn't say which canvas it is, and a tab's address is only readable once it shows.
        $url = $null
        for ($attempt = 0; $attempt -lt 10 -and -not $url; $attempt++) {
            Start-Sleep -Milliseconds 100
            $url = Read-CanvasUrl $candidate.Window
        }
        if (-not $url -or -not $url.StartsWith("$PageUrl/")) { continue }
        try { $candidate.Window.SetFocus() } catch { }
        [void][Canvas.Window]::SetForegroundWindow($handle)
        $candidate.Browser
        exit
    }
    if ($candidate.Minimized) { [void][Canvas.Window]::ShowWindow($handle, $minimizeWithoutFocus) }
}
