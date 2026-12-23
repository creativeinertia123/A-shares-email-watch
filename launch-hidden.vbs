Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
py = "pythonw.exe"
pathsFile = fso.BuildPath(dir, "paths.txt")
If fso.FileExists(pathsFile) Then
  py = Trim(fso.OpenTextFile(pathsFile, 1).ReadLine)
End If
sh.CurrentDirectory = dir
sh.Run """" & py & """ """ & fso.BuildPath(dir, "service.py") & """", 0, False
