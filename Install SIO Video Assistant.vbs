Option Explicit

Dim shell, files, installerPath, arguments
Set shell = CreateObject("Shell.Application")
Set files = CreateObject("Scripting.FileSystemObject")
installerPath = files.BuildPath(files.GetParentFolderName(WScript.ScriptFullName), "install-workflow-panel.ps1")

If Not files.FileExists(installerPath) Then
    MsgBox "The SIO installer script is missing:" & vbCrLf & installerPath, vbCritical, "SIO Video Assistant Setup"
    WScript.Quit 1
End If

arguments = "-NoProfile -ExecutionPolicy Bypass -File " & Chr(34) & installerPath & Chr(34)
shell.ShellExecute "powershell.exe", arguments, "", "runas", 1
