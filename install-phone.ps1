# Puts the noca-voice app on an Android phone that is connected with a cable. In PowerShell on any Windows laptop:
#   irm https://raw.githubusercontent.com/rishu-tgbmrk11-boop/noca-voice/main/install-phone.ps1 | iex
# It shows what it is going to do and asks first. Nothing stays on the laptop.
& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072
    $app = 'io.github.rishu_tgbmrk11_boop.nocavoice'
    $only = $env:NOCA_VOICE_PHONE                       # for tests: this phone and no other
    $new = Invoke-RestMethod 'https://rishu-tgbmrk11-boop.github.io/noca-voice/phone.json' -UseBasicParsing
    if (-not "$($new.url)".StartsWith('https://github.com/rishu-tgbmrk11-boop/noca-voice/releases/download/')) { throw 'The address of the app is not the expected one.' }

    Write-Host "`nThis puts noca-voice $($new.name) on your Android phone, with a cable.`n" -ForegroundColor Cyan
    Write-Host 'It will:'
    Write-Host "  - download Google's program for connecting phones (adb, 8 MB; its terms: https://developer.android.com/studio/releases/platform-tools)"
    Write-Host '  - download the app from GitHub, and check that it is the right file'
    Write-Host '  - install the app on the phone, and delete both downloads from this laptop'
    Write-Host 'Do this only with your own phone, or when its owner is with you and agrees.'
    Write-Host 'The app reads the screen and taps for you. Know this first: https://rishu-tgbmrk11-boop.github.io/noca-voice/#questions'
    if ((Read-Host "`nGo on? (y/n)") -notmatch '^\s*y') { Write-Host 'Nothing was changed.'; return }

    $folder = Join-Path ([IO.Path]::GetTempPath()) "noca-phone-$([guid]::NewGuid().ToString('N').Substring(0, 8))"
    New-Item -ItemType Directory $folder | Out-Null
    $adb = "$folder\platform-tools\adb.exe"
    try {
        Write-Host "`nDownloading..."
        Invoke-WebRequest 'https://dl.google.com/android/repository/platform-tools-latest-windows.zip' -OutFile "$folder\adb.zip" -UseBasicParsing
        Expand-Archive "$folder\adb.zip" $folder
        if ((Get-AuthenticodeSignature $adb).Status -ne 'Valid') { throw 'The program from Google is damaged. Please try again.' }
        Invoke-WebRequest $new.url -OutFile "$folder\noca-voice.apk" -UseBasicParsing
        if ((Get-FileHash "$folder\noca-voice.apk" -Algorithm SHA256).Hash -ne $new.sha256) { throw 'The app is damaged. Please try again.' }

        Write-Host "`nNow the phone:" -ForegroundColor Cyan
        Write-Host "  1. Settings, About phone: tap 'Build number' seven times (Xiaomi, Redmi and Poco: 'OS version')."
        Write-Host "  2. Open the developer options (often under System or Additional settings) and switch on 'USB debugging'."
        Write-Host "     On Xiaomi, Redmi and Poco also 'Install via USB'."
        Write-Host '  3. Plug in the cable, unlock the phone, and tap Allow when it asks.'
        Write-Host "`nWaiting for the phone (5 minutes at most)..."
        $ErrorActionPreference = 'Continue'
        $told = ''
        $phone = $null
        foreach ($i in 1..150) {
            $lines = @(& $adb devices 2>$null | Where-Object { $_ -match "`t" -and (-not $only -or $_ -like "$only*") })
            $ready = @($lines | Where-Object { $_ -match "`tdevice$" } | ForEach-Object { ($_ -split "`t")[0] })
            if ($ready.Count -eq 1) { $phone = $ready[0]; break }
            $say = if ($ready.Count -gt 1) { 'More than one phone is connected. Please leave only one.' } elseif ("$lines" -match 'unauthorized') { "The phone asks 'Allow USB debugging?'. Please tap Allow." } else { '' }
            if ($say -and $say -ne $told) { Write-Host $say -ForegroundColor Yellow; $told = $say }
            Start-Sleep 2
        }
        if (-not $phone) { Write-Host 'No phone was found. Try another cable: many can only charge. Then run the line again.' -ForegroundColor Yellow; return }
        if ([int](& $adb -s $phone shell getprop ro.build.version.sdk) -lt 28) { Write-Host 'This phone is too old: the app needs Android 9 or newer.' -ForegroundColor Yellow; return }
        Write-Host "Found: $(& $adb -s $phone shell getprop ro.product.model). Installing..."
        $said = & $adb -s $phone install -r "$folder\noca-voice.apk" 2>&1 | Out-String
        if ($said -match 'Success') {
            & $adb -s $phone shell am start -n "$app/noca.MainActivity" 2>&1 | Out-Null
            Write-Host "`nDone. noca-voice is open on the phone and shows three steps." -ForegroundColor Green
            Write-Host "Now switch 'USB debugging' off again. The app does not need it, and new versions come with its own Update button."
        } elseif ($said -match 'USER_RESTRICTED') { Write-Host "`nThe phone does not allow it yet. Switch on 'Install via USB' in the developer options, then run the line again." -ForegroundColor Yellow
        } elseif ($said -match 'VERIFICATION') { Write-Host "`nGoogle Play Protect stopped it on this phone. Please leave Play Protect on, and tell us: https://github.com/rishu-tgbmrk11-boop/noca-voice/issues/new/choose" -ForegroundColor Yellow
        } elseif ($said -match 'UPDATE_INCOMPATIBLE|VERSION_DOWNGRADE') { Write-Host "`nAnother or a newer version is on the phone already. Remove it there first if you want this one." -ForegroundColor Yellow
        } else { Write-Host "`nIt did not work. The phone said:`n$said" -ForegroundColor Yellow }
    } finally {
        if (Test-Path $adb) { & $adb kill-server 2>$null; Start-Sleep 1 }
        Remove-Item $folder -Recurse -Force -ErrorAction SilentlyContinue
    }
}
