' Crea un acceso directo de ObraClara en el Escritorio, con su icono y SIN ventana negra de consola.
' Doble clic en este archivo (requiere Python instalado).
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
carpeta = fso.GetParentFolderName(WScript.ScriptFullName)

' Buscar pythonw.exe (Python sin consola)
pythonw = ""
Set exec = sh.Exec("cmd /c where pythonw")
Do While exec.Status = 0
    WScript.Sleep 50
Loop
linea = Trim(exec.StdOut.ReadLine())
If linea <> "" And fso.FileExists(linea) Then pythonw = linea
If pythonw = "" Then
    MsgBox "No se encontró Python. Instálalo desde python.org marcando 'Add Python to PATH'.", 48, "ObraClara"
    WScript.Quit
End If

Set lnk = sh.CreateShortcut(sh.SpecialFolders("Desktop") & "\ObraClara.lnk")
lnk.TargetPath = pythonw
lnk.Arguments = """" & carpeta & "\ObraClara.pyw"""
lnk.WorkingDirectory = carpeta
lnk.IconLocation = carpeta & "\assets\icono.ico"
lnk.Description = "ObraClara - Control de obra"
lnk.Save
MsgBox "Listo: ya tienes el acceso directo 'ObraClara' en tu Escritorio.", 64, "ObraClara"
