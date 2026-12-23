# Installs or updates the voice agent. In PowerShell:
#   irm https://raw.githubusercontent.com/rishu-tgbmrk11-boop/noca-voice/main/install.ps1 | iex
# It shows what it is going to do and asks first. Missing tools come from winget, Microsoft's own package manager. No administrator rights.
& {
    $ErrorActionPreference = 'Stop'
    $repo = 'https://github.com/rishu-tgbmrk11-boop/noca-voice.git'
    $folder = "$HOME\noca-voice"
    if ($folder.Length -gt 60) { $folder = "$env:SystemDrive\noca-voice" }      # Windows cannot load some files from very long paths
    $tools = @(
        @{ name = 'Git';         command = 'git';    id = 'Git.Git';              more = @('--scope', 'user') },
        @{ name = 'uv (Python)'; command = 'uv';     id = 'astral-sh.uv';         more = @() },
        @{ name = 'Claude Code'; command = 'claude'; id = 'Anthropic.ClaudeCode'; more = @() }
    )
    function Test-Tool($command) { [bool](Get-Command $command -ErrorAction SilentlyContinue) }
    function Update-Path { $env:Path = (@($env:Path) + [Environment]::GetEnvironmentVariable('Path', 'User') + [Environment]::GetEnvironmentVariable('Path', 'Machine')) -join ';' }

    if ([Environment]::OSVersion.Version.Build -lt 22000) { Write-Host 'This needs Windows 11.' -ForegroundColor Yellow; return }
    $missing = @($tools | Where-Object { -not (Test-Tool $_.command) })
    if ($missing -and -not (Test-Tool 'winget')) { Write-Host 'winget is missing. Install "App Installer" from the Microsoft Store, then run this line again.' -ForegroundColor Yellow; return }
    $there = Test-Path "$folder\.git"
    if ((Test-Path $folder) -and -not $there -and (Get-ChildItem $folder -Force)) { Write-Host "The folder $folder already holds something else. Move or rename it, then run this line again." -ForegroundColor Yellow; return }
    $size = if (Test-Tool 'nvidia-smi') { 'about 5 GB with the parts for your NVIDIA graphics card' } else { 'about 1.5 GB' }

    Write-Host "`nThe voice agent lets you control this laptop by talking to it.`n" -ForegroundColor Cyan
    Write-Host 'This will:'
    if ($missing) { Write-Host "  - install $(($missing | ForEach-Object { $_.name }) -join ', ') with winget, and accept their licenses for you" }
    Write-Host "  - $(if ($there) { 'update' } else { 'put' }) the app in $folder$(if (-not $there) { " ($size, downloaded once)" })"
    Write-Host '  - add a Desktop icon, and start it with Windows'
    Write-Host "`nWhile it runs, it listens for its name with your microphone. After that, pictures of your screen go to Claude, with your own account."
    Write-Host 'It can click and type for you. Read https://github.com/rishu-tgbmrk11-boop/noca-voice#read-this-first'
    if ((Read-Host "`nGo on? (y/n)") -notmatch '^\s*y') { Write-Host 'Nothing was changed.'; return }

    foreach ($t in $missing) {
        Write-Host "`n== Installing $($t.name)" -ForegroundColor Cyan
        $more = $t.more
        winget install --id $t.id --exact --source winget --accept-source-agreements --accept-package-agreements @more
        Update-Path
        if (-not (Test-Tool $t.command)) { Write-Host "`n$($t.name) is not ready yet. Close this window, open PowerShell again, and run the same line once more. It goes on where it stopped." -ForegroundColor Yellow; return }
    }

    Write-Host "`n== $(if ($there) { 'Updating' } else { 'Downloading' }) the app" -ForegroundColor Cyan
    $ErrorActionPreference = 'Continue'         # git writes its progress where Windows PowerShell expects errors
    if ($there) { git -C $folder pull -q --ff-only } else { git clone -q --depth 1 $repo $folder }
    if ($LASTEXITCODE -ne 0) { Write-Host 'That did not work. Check your internet connection, then run this line again.' -ForegroundColor Yellow; return }
    # an older version that is still running would go on running
    Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object { $_.CommandLine -like "*$folder\app.py*" } | ForEach-Object { taskkill /T /F /PID $_.ProcessId *> $null }
    powershell -NoProfile -ExecutionPolicy Bypass -File "$folder\setup.ps1" -DesktopIcon
    if ($LASTEXITCODE -ne 0) { Write-Host "`nThe setup stopped. What went wrong is written above. Run this line again to go on where it stopped." -ForegroundColor Yellow; return }

    claude auth status *> $null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "`n== Now sign in to Claude, in the browser window that opens" -ForegroundColor Cyan
        claude auth login
    }
    Start-Process wscript.exe "`"$folder\app.vbs`""
    Write-Host "`nIt is starting. Wait until it says `"Jarvis is ready`", then say: Jarvis, wake up." -ForegroundColor Green
    Write-Host 'If something does not work, say "check yourself".'
}
