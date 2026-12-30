' RAN Foresight 4D — double-clic : aucune fenêtre de terminal.
' Created By Sabir MGALLES
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
dir = fso.GetParentFolderName(WScript.ScriptFullName)

' Raccourci avec icône sur le Bureau (créé une seule fois)
lnk = sh.SpecialFolders("Desktop") & "\RAN Foresight 4D.lnk"
If Not fso.FileExists(lnk) Then
  Set s = sh.CreateShortcut(lnk)
  s.TargetPath = "wscript.exe"
  s.Arguments = """" & WScript.ScriptFullName & """"
  s.WorkingDirectory = dir
  s.IconLocation = dir & "\assets\icon.ico"
  s.Description = "RAN Foresight 4D - Created By Sabir MGALLES"
  s.Save
End If

sh.CurrentDirectory = dir
On Error Resume Next
sh.Run "pythonw """ & dir & "\launcher.py""", 0, False
If Err.Number <> 0 Then
  Err.Clear
  sh.Run "pyw """ & dir & "\launcher.py""", 0, False
  If Err.Number <> 0 Then
    MsgBox "Python 3.10 ou plus récent est nécessaire (une seule fois)." & vbCrLf & _
           "Installez-le depuis python.org en cochant ""Add python.exe to PATH"", puis relancez.", 48, "RAN Foresight 4D"
  End If
End If
