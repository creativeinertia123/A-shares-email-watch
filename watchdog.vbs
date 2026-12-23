Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
rc = sh.Run("cmd /c curl -s -m 20 -o NUL http://127.0.0.1:8770/health", 0, True)
If rc <> 0 Then
  py = "pythonw.exe"
  pathsFile = fso.BuildPath(dir, "paths.txt")
  If fso.FileExists(pathsFile) Then
    py = Trim(fso.OpenTextFile(pathsFile, 1).ReadLine)
  End If
  sh.CurrentDirectory = dir
  sh.Run """" & py & """ """ & fso.BuildPath(dir, "service.py") & """", 0, False
End If
