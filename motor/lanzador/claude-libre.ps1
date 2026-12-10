# Atajo de PowerShell para claude-libre. Windows PowerShell 5.1 pasa mal las comillas dobles a programas como python
# (corta el texto en la primera comilla), asi que los argumentos viajan en JSON por una variable de entorno y no por la
# linea de ordenes. Asi una tarea de varias lineas y con comillas llega entera. Sin tildes a proposito: PowerShell 5.1
# lee como ANSI un .ps1 sin BOM.
$env:CLAUDE_LIBRE_ARGV = ConvertTo-Json -InputObject @($args) -Compress
& python "__MOTOR__\lanzador\claude_libre.py" --argv-en-entorno
$codigo = $LASTEXITCODE
Remove-Item Env:CLAUDE_LIBRE_ARGV -ErrorAction SilentlyContinue
exit $codigo
