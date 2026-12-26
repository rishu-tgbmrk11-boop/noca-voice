# noca-voice for Android

Say it, and your phone does it: this app opens apps, taps, types and scrolls for you. No laptop needed.

**It is new, and it can make mistakes.** It passes its tests on a virtual phone with Android 16, and it works on the first real phones. If you try it, please [say how it went](https://github.com/rishu-tgbmrk11-boop/noca-voice/issues/new/choose).

## What it does

- Tap the small button at the edge of the screen, in any app, and speak. Or type the command in the app.
- To call it by holding the power or home button, or the button of your earbuds, choose it as your phone's digital assistant (in its settings).
- If it did not catch you, it says so and listens again. While it works, nothing covers your screen: what it is doing stands up with your notifications, with a Stop button. A tap on the small button shows it, too.
- For a command with several parts it writes down a plan first, and checks its work before it says that it is done. If it gets stuck, it takes a picture of the screen, with a number on every button, and tries another way.
- It opens pages of the settings directly, and new contacts, messages, mails and events already filled in. For YouTube, Maps, WhatsApp and some more it knows links that lead straight to the result.
- It reads the names on the screen, asks the AI you chose for the next step, does it, and looks again. Only if the names say too little does it take a picture.
- Everyday things are done at once, without the AI: the battery, the flashlight, the volume, alarms, timers, the time, sums, opening an app, settings such as dark mode, back, home, a screenshot, music, "play ... on YouTube", "search YouTube for ...", "navigate to ...". Many of them also in Hinglish: "torch chalu karo", "YouTube kholo", "volume badhao".
- For these it needs no AI and no key. You can start without one and add it later.
- **Your people:** pick somebody from your contacts in the settings, and "call Mum" or "text Dad I'll be late" is done at once. It still asks before it calls or sends. The app sees only the people you pick, and has no access to your other contacts.
- **Pause and go on:** after a pause it begins, and listens for about four more seconds. "Open YouTube" ... "and play Hanuman Chalisa" is one command, and new words reach a task that is already running. It stops listening when music, a video or a call starts.
- To answer faster, it opens the line to the AI while you are still speaking, starts to speak while a longer answer is still being written, and does the clear first step ("open WhatsApp and ...") before the AI is even asked.
- Free AIs can be slow. It measures how long each model takes, and goes on with the next one when one is slow.
- New versions come inside the app: it looks when you open it, and every few hours after a command, and shows an Update button. The first time, Android asks you to allow it.

- **My laptop:** with [noca-voice on your Windows laptop](../README.md), the phone also gives the laptop commands, from anywhere. For that alone, the app needs no AI key and no accessibility service. [How it works, and what to know](../README.md#this-laptop-from-your-phone).

## Its rules, checked in the code

- Buttons that send, post, call, delete, pay, book or install, and permission questions, stay locked until you say yes. One yes is for one button.
- It never types into password, PIN, code or card fields.
- Password apps, and money apps that it recognizes by name, are blocked. You can hide more apps from it.
- It does not work while the phone is locked.
- It never switches on something that would give another app or a computer the whole phone.

The rules are written by [build_rules.py](build_rules.py) out of the files of the laptop version, so both ask before the same buttons. A button without any name can slip through.

## What is sent where

What is on the screen while it works on a command goes to the AI you chose, with your own key, and to nobody else. There is no server of ours. Once a day it asks this project's website on GitHub whether there is a newer version, and sends nothing about you with it. Your voice is turned into text by the speech recognition of your phone: on the phone itself where the phone can do that, otherwise by the service it uses for that, such as Google's. In the settings you can also let the AI itself listen, which is best for mixed languages: then the recording of each command goes to it, too. Codes in messages, such as those for logging in, are left out of what the AI gets to read. The key is encrypted with Android's key store. The last 30 commands stay on the phone, and so does a log for finding problems, without words, texts or names; you can share that in the settings.

Commands for your own laptop do not go to the AI of the phone. They go to the laptop, locked: directly in the same Wi-Fi, and otherwise through a relay that cannot read them. It hears the words while you are still speaking, and begins. After a pause you can simply go on, without another tap.

With a **free** Google Gemini key, Google may use what is sent to improve its products, and people may read it. So keep private things off the screen, or use a paid key.

## Install

Android 9 or newer. Get it from the [website](https://rishu-tgbmrk11-boop.github.io/noca-voice/#phone), or here under [Releases](https://github.com/rishu-tgbmrk11-boop/noca-voice/releases):

1. Open that page on the phone, download `noca-voice.apk`, open it, and allow the install. From then on, new versions come with the Update button in the app. In some countries, such as India, Google Play Protect may block apps from a browser that need the accessibility service. Do not switch it off for this. Install with a cable instead: connect the phone to any Windows laptop and paste this line into PowerShell. It shows what it will do and asks first.

   ```powershell
   irm https://raw.githubusercontent.com/rishu-tgbmrk11-boop/noca-voice/main/install-phone.ps1 | iex
   ```

2. In the app: choose an AI and paste its key, allow the microphone, and switch on noca-voice in the accessibility settings.
3. If Android says "Restricted setting": open the app info, tap the three dots, choose "Allow restricted settings", and switch it on again. Android does this with every app that is not from the Play Store.

Xiaomi, Redmi and Poco phones switch apps off to save power. If it stops working there, open its app info, allow Autostart, and set the battery saver to "No restrictions".

Phones in Google's Advanced Protection do not allow apps like this one. Google Play does not allow them either, so it will not be there.

## Build and test

It needs Java 17 and the Android SDK (`JAVA_HOME`, `ANDROID_HOME`).

```sh
./gradlew :app:assembleDebug                 # the app
python build_rules.py                        # after a change to gate.py, phone.py or brain.py
python build_hand.py                         # hand.jar, the helper for the laptop version
python publish.py "What is new"              # a signed version for the Update button; needs the signing key

# on an emulator without personal things on it: these press real buttons. Emulators have no speech recognition,
# so the test version brings pretend ears (app/src/debug), which are not in the real app
python tests/test_app.py app/build/outputs/apk/debug/app-debug.apk
python tests/test_far.py app/build/outputs/apk/debug/app-debug.apk    # My laptop, against the real remote.py; on Windows only
python tests/tasks.py haiku                  # everyday tasks with a real AI; uses your own Claude limit
```

| File | Job |
|---|---|
| `Screen.java` | What is on the screen, in words. Also used by the laptop version |
| `Hands.kt` | Taps, types, scrolls and opens apps |
| `Agent.kt` | One command: asks the AI, does what it says, shows it the new screen |
| `Instant.kt` | What needs no AI |
| `Far.kt` | Commands for the user's laptop |
| `Gate.kt`, `Rules.java` | What needs a yes |
| `Ai.kt` | Talks to the AI, with limits and errors |
| `Update.kt` | New versions: finds, checks and installs them |
| `Ways.kt`, `Doors.kt` | Links, pages and filled-in forms that save steps, and hints for often used apps |
| `Bubble.kt`, `Status.kt` | The floating button, the yes-or-no question, and the notification while it works |
| `Speech.kt`, `Ears.kt` | Its ears and its voice |
| `MainActivity.kt` | Setting it up, typing a command, settings |
| `Diary.kt` | What happened and when, for problem reports, without anything private |
| `Store.kt` | What it remembers, only on the phone |
| `hand/Hand.java` | The helper that the laptop version starts on a connected phone |
