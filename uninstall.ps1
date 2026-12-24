# Removes the voice agent. In PowerShell:
#   irm https://raw.githubusercontent.com/rishu-tgbmrk11-boop/noca-voice/main/uninstall.ps1 | iex
# It shows what it is going to delete and asks first. Files it saved for you, for example on the Desktop, stay.
& {
    param($from)
    $ErrorActionPreference = 'Stop'
    $folder = @($from, "$HOME\noca-voice", "$env:SystemDrive\noca-voice") | Where-Object { $_ -and (Test-Path "$_\app.py") -and (Test-Path "$_\hands.py") -and (Test-Path "$_\setup.ps1") } | Select-Object -First 1
    if (-not $folder) { Write-Host 'The voice agent is not in its usual place. If you put it somewhere else, run uninstall.ps1 in that folder.' -ForegroundColor Yellow; return }
    $folder = (Resolve-Path $folder).ProviderPath.TrimEnd('\')

    # Your own files in there are not ours to delete. Without git nobody can tell them apart, so then it only says so.
    $yours = @()
    if ((Test-Path "$folder\.git") -and (Get-Command git -ErrorAction SilentlyContinue)) { $yours = @(git -C $folder -c core.quotepath=false ls-files --others --exclude-standard) }
    if ($yours) {
        Write-Host "These files in $folder do not belong to the app. Move them somewhere else first, then run this again:" -ForegroundColor Yellow
        $yours | Select-Object -First 20 | ForEach-Object { Write-Host "  $_" }
        return
    }

    # only links that open the app in this folder: there may be a second one
    $shell = New-Object -ComObject WScript.Shell
    $links = @('Desktop', 'Startup' | ForEach-Object { "$([Environment]::GetFolderPath($_))\Voice Agent.lnk" } | Where-Object { (Test-Path $_) -and $shell.CreateShortcut($_).Arguments -like "*$([WildcardPattern]::Escape($folder))\app.vbs*" })
    $cache = if ($env:HF_HUB_CACHE) { $env:HF_HUB_CACHE } elseif ($env:HF_HOME) { "$env:HF_HOME\hub" } else { "$HOME\.cache\huggingface\hub" }
    $models = @('models--Systran--faster-whisper-base.en', 'models--Systran--faster-whisper-small', 'models--mobiuslabsgmbh--faster-whisper-large-v3-turbo', 'models--Wespeaker--wespeaker-voxceleb-resnet34-LM' |
        ForEach-Object { "$cache\$_" } | Where-Object { Test-Path $_ })

    Write-Host "`nThis will:" -ForegroundColor Cyan
    Write-Host '  - stop the voice agent'
    Write-Host "  - delete $folder, with everything it remembers: settings, saved tasks, reminders, logs, your AI key, and the sign-ins in its own browser"
    foreach ($l in $links) { Write-Host "  - delete the link $l" }
    if (-not (Test-Path "$folder\.git")) { Write-Host '  - Anything else that you put into that folder is deleted, too.' -ForegroundColor Yellow }
    Write-Host 'This cannot be undone.'
    if ((Read-Host "`nGo on? (y/n)") -notmatch '^\s*y') { Write-Host 'Nothing was changed.'; return }
    $also = $models -and (Read-Host "`nAlso delete its speech models, in ${cache}? Say n if another program uses Whisper. (y/n)") -match '^\s*y'

    $ErrorActionPreference = 'Continue'
    Set-Location $HOME
    Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe' OR Name='wscript.exe' OR Name='adb.exe'" | Where-Object { "$($_.CommandLine) $($_.ExecutablePath)" -like "*$([WildcardPattern]::Escape($folder))\*" } |
        ForEach-Object { taskkill /T /F /PID $_.ProcessId *> $null }
    Start-Sleep 2
    foreach ($l in $links) { Remove-Item -LiteralPath $l -Force }
    foreach ($f in @($folder) + @(if ($also) { $models })) {
        # rd takes only the link when it meets one to another folder, and \\?\ lets it reach very long paths
        foreach ($try in 1..3) { if (Test-Path -LiteralPath $f) { cmd /c rd /s /q "\\?\$f" 2> $null; if (Test-Path -LiteralPath $f) { Start-Sleep 2 } } }
        if (Test-Path -LiteralPath $f) { Write-Host "Not everything in $f could be deleted, because a program still uses it. Restart the laptop, then delete that folder." -ForegroundColor Yellow }
    }
    if (-not (Test-Path -LiteralPath $folder)) { Write-Host "`nThe voice agent is gone." -ForegroundColor Green }
    Write-Host 'Git, uv and Claude Code are still there, because other programs may use them. Settings, Apps removes them.'
    Write-Host 'If you connected a phone: switch off USB debugging in its developer options.'
} $PSScriptRoot
