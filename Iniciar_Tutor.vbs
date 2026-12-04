' Abre o Professor de Exatas numa janela nativa, sem nenhuma janela de terminal.
' pythonw = Python sem console; o 0 no final esconde qualquer janela auxiliar.
Set shell = CreateObject("WScript.Shell")
pasta = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = pasta
shell.Run "pythonw """ & pasta & "\janela.py""", 0, False
Set shell = Nothing
