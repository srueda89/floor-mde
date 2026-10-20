' Lo ejecuta la tarea programada "Arriendos MDE": corre correr_diario.cmd sin ventana (0) y espera a que termine.
Set fso = CreateObject("Scripting.FileSystemObject")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
CreateObject("WScript.Shell").Run """" & dir & "\correr_diario.cmd""", 0, True
