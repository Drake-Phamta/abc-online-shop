# Handler of the link type abcshop: used by the showcase pages when they are opened from this computer.
#   abcshop:start             run CHAY_DEMO.bat (the demo server) in its own window
#   abcshop:reveal?p=<path>   show a file or folder of this project in File Explorer
#   abcshop:open?p=<path>     open a Visual Paradigm project (.vpp) of this project
#   abcshop:db                build db/vp/vp_ddl.db from the DDL that VP generated and open it in DB Browser for SQLite
# <path> is relative to the project folder. Anything outside the project folder, or any other action, is refused.
# CHAY_DEMO.bat registers the handler for the current Windows user on every run (abcshop.ps1 -Register), so it always
# points to this copy of the project. To remove it: reg delete "HKCU\Software\Classes\abcshop" /f
# Keep this file ASCII only: Windows PowerShell 5.1 reads a script without BOM in the ANSI code page.
#   -DryRun prints what a link would do instead of doing it (used to check the handler).
param([string]$Url = "", [switch]$Register, [switch]$DryRun)

$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))

if ($Register) {
    $exe = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
    $command = '"' + $exe + '" -NoProfile -ExecutionPolicy RemoteSigned -WindowStyle Hidden -File "' + $PSCommandPath + '" "%1"'
    $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey("Software\Classes\abcshop")
    $key.SetValue("", "URL:ABC Online Shop showcase")
    $key.SetValue("URL Protocol", "")
    $cmd = $key.CreateSubKey("shell\open\command")
    $cmd.SetValue("", $command)
    $cmd.Close()
    $key.Close()
    exit 0
}

function Refuse($why) { if ($DryRun) { "refused: $why" }; exit 1 }
function Run($file, $arguments) {
    if ($DryRun) { "run: $file $arguments"; return }
    if ($arguments) { Start-Process -FilePath $file -ArgumentList $arguments } else { Start-Process -FilePath $file -WorkingDirectory $root }
}

if ($Url -notmatch '^abcshop:(?://)?(start|reveal|open|db)/?(?:\?p=([^&]*))?$') { Refuse "unknown link" }
$action = $Matches[1]
$rel = if ($Matches[2]) { [Uri]::UnescapeDataString($Matches[2]) } else { "" }

if ($action -eq "start") { Run (Join-Path $root "CHAY_DEMO.bat") $null; exit 0 }
if ($action -eq "db") {
    $py = Get-Command python -ErrorAction SilentlyContinue
    if (-not $py) { Refuse "python not found" }
    $script = Join-Path $root "db\vp\make_vp_db.py"
    if ($DryRun) { "run: $($py.Source) -P `"$script`" --open"; exit 0 }
    Start-Process -FilePath $py.Source -ArgumentList @("-P", "`"$script`"", "--open") -WorkingDirectory $root -WindowStyle Hidden
    exit 0
}

# reveal and open: the path must stay inside the project folder and exist
$rel = $rel.Replace("/", "\").TrimStart("\")
if ($rel -eq "" -or $rel -match ':') { Refuse "empty or absolute path" }
$full = [IO.Path]::GetFullPath((Join-Path $root $rel)).TrimEnd("\")
if (-not $full.StartsWith($root.TrimEnd("\") + "\", [StringComparison]::OrdinalIgnoreCase)) { Refuse "outside the project folder" }
if (-not (Test-Path -LiteralPath $full)) { Refuse "no such file" }

if ($action -eq "reveal") {
    if (Test-Path -LiteralPath $full -PathType Container) { Run "explorer.exe" ('"' + $full + '"') }
    else { Run "explorer.exe" ('/select,"' + $full + '"') }
} elseif ([IO.Path]::GetExtension($full) -ieq ".vpp") {
    # A second Visual Paradigm stops at "Workspace in use" while the first one holds the workspace. So when VP is
    # already open, the file is opened in it: the path goes to the clipboard, VP comes to the front, and a note says
    # Project > Open, Ctrl+V, Enter.
    $vp = Get-Process | Where-Object { $_.MainWindowHandle -ne 0 -and $_.Path -like "*\Visual Paradigm*" } | Select-Object -First 1
    if ($vp) {
        $name = [IO.Path]::GetFileName($full)
        if ($DryRun) { "VP is open (pid $($vp.Id)): copy the path of $name and say how to open it there"; exit 0 }
        Set-Clipboard -Value $full
        $shell = New-Object -ComObject WScript.Shell
        $shell.AppActivate($vp.Id) | Out-Null
        $note = "Visual Paradigm is already open, and a second copy would stop at 'Workspace in use'.`n`n" +
                "In Visual Paradigm: Project > Open, press Ctrl+V, then Enter. The path of $name is on the clipboard.`n`n" +
                "If VP asks whether to save the project that is open: Don't Save."
        $shell.Popup($note, 0, "ABC Online Shop", 0x40 + 0x40000) | Out-Null
        exit 0
    }
    Run $full $null
} else {
    Refuse "only a .vpp project can be opened"
}
exit 0
