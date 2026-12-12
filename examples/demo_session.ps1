# DUP BlackBox demo (Windows) — observation only, never PASS.
$ErrorActionPreference = "Stop"
$Root = Join-Path $env:TEMP "dup-blackbox-demo"
if (Test-Path $Root) { Remove-Item -Recurse -Force $Root }
$init = blackbox --json init --dir $Root --label demo | ConvertFrom-Json
$Session = $init.session
blackbox tool --session $Session --phase call --name demo.echo --call-id c1 --arguments '{"msg":"hi"}'
blackbox tool --session $Session --phase result --name demo.echo --call-id c1 --result '{"ok":true}'
blackbox close --session $Session
blackbox seal --session $Session --reindex
blackbox verify --session $Session
blackbox index --session $Session
blackbox query --dir $Root --tool demo.echo
Write-Host "session=$Session ready=false"
