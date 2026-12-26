<div align="center">

# 🎙️ noca-voice

**Say its name, tell it what to do, and it uses your Windows laptop for you**

**[Website](https://rishu-tgbmrk11-boop.github.io/noca-voice/)** · [Install](#install) · [What you can say](#use) · [Read this first](#read-this-first)

[![Fresh Windows machine](https://github.com/rishu-tgbmrk11-boop/noca-voice/actions/workflows/test.yml/badge.svg)](https://github.com/rishu-tgbmrk11-boop/noca-voice/actions/workflows/test.yml)
[![Fresh Android phone](https://github.com/rishu-tgbmrk11-boop/noca-voice/actions/workflows/android.yml/badge.svg)](https://github.com/rishu-tgbmrk11-boop/noca-voice/actions/workflows/android.yml)

<img src="https://img.shields.io/badge/Windows-11-0078D4?style=flat-square" alt="Windows: 11"/>
<img src="https://img.shields.io/badge/ears-faster--whisper,%20local-111827?style=flat-square" alt="ears: faster-whisper, local"/>
<img src="https://img.shields.io/badge/brain-Claude%20Code-D97757?style=flat-square" alt="brain: Claude Code"/>
<img src="https://img.shields.io/badge/hands-NVIDIA%20NOCA%20controller-76B900?style=flat-square&logo=nvidia&logoColor=white" alt="hands: NVIDIA NOCA controller"/>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-22C55E?style=flat-square" alt="license: MIT"/></a>

</div>

Control a Windows laptop with your voice. Say its name, tell it what to do, and it uses the mouse, keyboard and apps for you.

> "Jarvis, wake up." *"Yes?"* "Open Calculator and work out 64 times 37." *"It shows 2,368."* "Okay, go to sleep."

[![Watch the demo](demo/poster.png)](demo/demo.mp4)

*70-second demo (click to play). It is a real recording; the commands are spoken by a computer voice, and waiting is shown at 3× speed.*

It can also use [your Android phone](#your-android-phone-too) from the laptop. And there is [an app for the phone alone](android/README.md), [to download here](https://rishu-tgbmrk11-boop.github.io/noca-voice/#phone).

It is a small tray app that joins four things:

- **Ears:** [faster-whisper](https://github.com/SYSTRAN/faster-whisper), running on your own computer
- **Brain:** [Claude Code](https://code.claude.com), signed in with your own account, or [a free key](#free-key) from Google Gemini or others
- **Voice:** [Piper](https://github.com/OHF-Voice/piper1-gpl), a natural voice that is also made on your computer
- **Hands:** the Windows computer controller from [NVIDIA NOCA](https://github.com/NVIDIA/NOCA)

```mermaid
flowchart LR
    V([Your voice]) --> W[Whisper<br/>on your laptop]
    W --> N{Said its<br/>name?}
    N -->|no| Z[Ignored]
    N -->|yes| C{{Claude Code<br/>sees the screen}}
    C -->|risky step| P[Asks you<br/>yes or no]
    P -->|yes| C
    C --> H[hands.py<br/>blocks terminals, Registry]
    H --> O[NOCA controller<br/>mouse + keyboard]
    O -->|new screenshot| C
    C --> A([Speaks the result])
```

It uses only NOCA's controller, not NOCA's own agent or its security sandbox.

## Read this first

**This is an experiment that controls your real computer, with no sandbox.** It can click the wrong thing. Watch it while it works.

- **Screenshots of your whole screen are sent to Claude** for every command. Close anything private first. Password managers and Windows' own password box are painted black in them. Say "never look at my WhatsApp" to hide another app the same way.
- The microphone is on while the app runs. Until you wake it, speech is processed only on your computer and is not saved, with one exception: if a sentence has its name in it but is not plainly "wake up", the text of that sentence goes to Claude to find out what you meant.
- **Buttons that send, post, delete, pay or install refuse to be pressed until you said yes**, and one yes is for one of them. The same goes for Enter in a chat. Fields for passwords, codes and card numbers are never typed into. This is checked in code (`gate.py`), by the names that buttons and fields have. An icon without a name can slip through: there it is only an instruction to Claude to ask first.
- Claude is also told to ask before changing settings or accounts, and to never move money. **That is an instruction to an AI, not a hard lock.**
- Text on a web page can try to trick the AI into doing something else. Be careful on sites you do not trust.
- In code, it refuses to click or type in terminals, Registry Editor and the Claude app, so that it cannot approve things there for you. It is also told never to press Allow for another AI in the browser. This lowers the risk; it does not remove it.
- **Files:** it can find, read and open files in Desktop, Documents, Downloads, Pictures, Videos and Music. What it reads is sent to Claude. In code, it skips files that look like passwords or keys, never opens programs, and saves only new files, so nothing is replaced. With the mouse it can still do more, so these limits are not a lock.
- **Your voice:** if you let it learn your voice, a description of it (numbers, no recording) is kept in `voice.npz` (and next to it the voices it should not listen to) on your computer and never sent anywhere. It keeps out a TV and most other people. It is not a lock: a similar voice or a recording of you can pass.
- Web searches go through Claude Code's own search.
- `shortcuts.json` and `routines.json` hold your own commands and the tasks you saved, with the text they type.
- `browser/` is the profile of its own background browser. If you sign in to a site there, it stays signed in.
- `task.json` holds the plan and notes of the last long task, and `memory.txt` what you asked it to remember. Both stay on your computer, but Claude reads them.
- **Commands from your phone** are off until you link one. How they travel, and who could give them, stands [below](#this-laptop-from-your-phone).
- `logs/` on your computer keeps your commands, every step and any text it typed.

## Requirements

- Windows 11 and a microphone
- [Git](https://git-scm.com), [uv](https://docs.astral.sh/uv) and [Claude Code](https://code.claude.com). The installer adds what is missing; you sign in to Claude yourself. Every command counts toward your own plan or API usage.
- Optional: an NVIDIA graphics card. It was built on an RTX 4050 with 6 GB. Without one, speech recognition is slower and uses a smaller model.
- About 5 GB of disk space with a graphics card

## Install

Open PowerShell (Start menu, type "PowerShell") and paste this line:

```powershell
irm https://raw.githubusercontent.com/rishu-tgbmrk11-boop/noca-voice/main/install.ps1 | iex
```

It shows what it will do and asks before it changes anything. Git, uv and Claude Code are installed with winget if they are missing, then the app goes into `noca-voice` in your user folder. At the end you sign in to Claude, and it starts. Wait for "Jarvis is ready". The same line updates it later.

While it downloads, it shows the step, the percent, the size, the speed and the time that is left. If the connection breaks off, run the same line again: it goes on where it stopped.

A line like this runs a script from the internet, so [read it first](install.ps1) if you like. By hand it goes like this, in a short folder, because Windows cannot load some files from very long paths:

```powershell
git clone https://github.com/rishu-tgbmrk11-boop/noca-voice.git C:\noca-voice
cd C:\noca-voice
powershell -ExecutionPolicy Bypass -File setup.ps1 -DesktopIcon
```

From then on it starts by itself whenever you sign in to Windows, also after a restart or shutdown. It starts asleep: the microphone is on, but what it hears stays on your computer until it hears its name. To turn this off, right-click its icon near the clock and untick "Start with Windows".

### Remove it

```powershell
irm https://raw.githubusercontent.com/rishu-tgbmrk11-boop/noca-voice/main/uninstall.ps1 | iex
```

It shows what it will delete and asks first: the app with everything it remembers, its links, and, if you want, the speech models. Files that it saved for you stay, and so do Git, uv and Claude Code. If you installed it by hand, run `uninstall.ps1` in its folder.

### Free key

No Claude plan? The installer also offers a free key, for example [from Google Gemini](https://aistudio.google.com/apikey) or [OpenRouter](https://openrouter.ai/settings/keys), or any AI with an OpenAI-like address, such as Ollama on your own computer. Change it later with:

```powershell
.venv\Scripts\python brain.py --setup      # enter a key
.venv\Scripts\python brain.py --claude     # back to Claude, and delete the key
```

Know this first:

- **Your screen goes to that company.** Google [says](https://ai.google.dev/gemini-api/terms) that it may use what is sent with a free key to improve its products, that people may read it, and that you should not send anything private. Hide apps with "never look at my ...", or use a paid key or Claude for private things.
- Google's free keys are for adults, and not for use in the EU/EEA, the UK or Switzerland.
- Free keys allow a limited number of requests a day, and a task takes about 2 to 20. For Gemini, it goes on with the next model when one is used up.
- Claude is what this was built and tested with. **Other AIs were only tested with a pretend server, not with a real Gemini key.** Expect more mistakes, and please report them.
- The key is saved encrypted by Windows, in `creds/`, and is sent only to that company.

### Your Android phone, too

Say "connect my phone". The first time, it offers to download Google's connection program (adb, 8 MB). Then:

1. On the phone, open the developer options once: Settings, About phone, tap "Build number" seven times (on Xiaomi phones: the MIUI or OS version).
2. **Android 11 or newer, no cable:** in the developer options switch on **Wireless debugging**, tap these words, choose "Pair device with QR code", and scan the code on the laptop. Both must be in the same Wi-Fi.
   **Older phones, or no Wi-Fi:** switch on **USB debugging**, plug in the cable, and tap Allow on the phone.

From then on, put "on my phone" into a command.

- **Your phone stays free.** For things where you only want the result, Jarvis works on a second screen of the phone that nobody sees (Android 11 or newer). If you say "open" or "play ... on my phone", it does it where you see it. An app that you have open yourself is left alone.
- **"Any messages on my phone?"** reads what the phone has to say. Codes for logging in are left out.
- **"Show my phone"** opens it live in a window: click, scroll and type in it. That window is only for you; the AI never sees it.
- **"Where is my phone?"** lets it ring, also when it is silent.
- "Close YouTube on my phone" closes it at once. Money apps, password apps and whatever takes UPI payments are off limits: Jarvis neither opens nor reads them.
- What you copied on one can be pasted on the other: "copy this to my phone", "paste what I copied on my phone".

What you should know:

- Nothing is installed on the phone. A small helper ([its code](android/hand/Hand.java), 35 KB) runs there while it is connected.
- **USB debugging lets a computer that you allowed do nearly everything on the phone.** Allow only your own, and switch it off when you stop using this.
- The same rules as on the laptop: sending, calling, deleting and giving an app a permission need your yes. Password apps, money apps that it recognizes by name, and every app that the phone names for UPI payments are blocked in code.
- Xiaomi phones do not let a computer touch the screen unless you also switch on "USB debugging (Security settings)". Without it, it still presses everything that has a name.
- **Android switches Wireless debugging off whenever the phone loses its Wi-Fi.** You do not need to scan the code again, only to switch it on. If that happens often, switch on USB debugging as well and say "connect my phone without the cable": after your yes, the phone keeps a second way in open for computers that you allowed, until it restarts. That line is not encrypted, so use it only in your Wi-Fi at home, and switch USB debugging off elsewhere.
- A phone that sleeps may leave the Wi-Fi. Then it asks you to unlock it.
- It is tested on a virtual phone and used on a first real one, a Xiaomi with Android 14. Please [report](https://github.com/rishu-tgbmrk11-boop/noca-voice/issues/new/choose) what goes wrong on yours.
- iPhones cannot be used this way.

### This laptop, from your phone

You are in another room, or on the bus, and the laptop at home does what you tell your phone. Both need the internet, but not the same Wi-Fi, and the laptop opens no port.

It does not wait for the end of your sentence. The laptop hears the words while you speak: it opens the app or page that you name first, and its AI begins to think. Clicking, typing and sending wait until you have finished, and if your sentence takes another turn, so does the laptop. This needs version 0.9 of the app.

Take your time while you speak. After a pause the laptop begins with what it has, and the phone goes on listening: "open YouTube" ... "and play Hanuman Chalisa" is one command. It stops listening after about six seconds without a word, or when you tap the button again. This needs version 0.9.1.

1. Install the [app](android/README.md#install) on the phone, version 0.7 or newer. For this alone it needs no AI key and no accessibility service.
2. On the laptop, right-click its icon near the clock and choose "Control this laptop from my phone". Or say "let my phone control this laptop".
3. Point the camera of the phone at the code and open the link. Compare the six digits, and click Yes on the laptop.

Then open **My laptop** in the app, and type or speak. Or tap the floating button in any app and start with "On my laptop": "On my laptop, pause the music."

- What needs a yes comes to the phone as a question. The laptop itself stays quiet meanwhile, and sleeps again afterwards.
- "Show me its screen" sends one picture. Apps that you hid are black in it.
- **The laptop has to be on, awake and unlocked.** On its lock screen it can do nothing, and says so. It can stay awake for the phone while it is plugged in: that is in the menu of its icon.

What you should know:

- **Whoever holds your unlocked phone can command your laptop.** Lost it? Choose "Forget linked phones" in the menu of the icon, or say "forget my phone".
- Phone and laptop meet at a relay, the free public server of [ntfy](https://ntfy.sh). Everything is locked before it leaves either of them (AES-256-GCM, with keys that only these two have), so the relay sees that something is sent, when, how much and from which internet address, but not what. Answers and pictures wait there, locked, for up to 12 and 3 hours.
- **In the same Wi-Fi they talk directly**, which is much faster and does not count for the relay. For that the app waits for your laptop at its address in this network, only while you use the link. What goes over it is locked in the same way, and whoever else knocks there is turned away.
- Every message is numbered and dated. What was changed, repeated or held back for more than two minutes is not carried out.
- The free relay takes 250 messages a day, which is enough for about 30 commands from outside. With an ntfy server of your own there is no such limit: put `"relay": "https://your.server"` into `config.json` before you link the phone.

## Use

| Say | What happens |
|---|---|
| "Jarvis, wake up" | Wakes up. So do "Jarvis, listen" and "Jarvis, can you hear me?". Its name alone does not: it then tells you that it is asleep. |
| "Jarvis, wake up and open YouTube" | Wakes up and does it |
| "Open YouTube", once it is awake | Plays a soft sound when it understood you, then does it |
| "Find a video about robots, get its link and download it" | Makes a short plan, shows which step it is at, and tries other ways if one fails |
| "What are you doing?", while it works | Tells you, and goes on |
| "Make it blue instead", while it works | Changes the running task without starting over |
| "Stop" | Stops the current task. F10, Esc twice, or simply moving the mouse while it works does the same. Say "carry on" to let it continue. |
| "Learn my voice" | Reads you six sentences to repeat. From then on it only listens to you; anyone can still say "stop". One person has to read all of them. Once it knows a voice, only that voice can start this by speaking; anyone else needs the menu of the tray icon, *Learn my voice again*. *Take back the voice from before* undoes it. |
| "Learn my brother's voice" / "Don't listen to my sister" | For somebody who sounds so much like you that Jarvis mixes you up. They read the same sentences, and from then on it compares: whoever sounds more like them than like you is not listened to. Only you can start this, or the menu of the tray icon. |
| "Listen to everyone" / "Only listen to me" / "Forget my voice" | Changes that. It is also in the menu of the tray icon. |
| "Jarvis stop", while it talks | Stops talking |
| "Jarvis yes" / "Jarvis no" | Answers when it asks for permission. Anything unclear counts as no. |
| "In the background, find the opening hours of ... and write them into a note" | Works in a browser window of its own, behind yours, while you go on using the laptop. It never needs your mouse or keyboard. It is signed in nowhere until you sign in there. |
| "While I work, fill in this form in ..." | The same in an app window that is already open, if the app names its buttons and fields |
| "Save this as morning music" | From then on, "morning music" does the same steps again at once, without the AI. If a button has moved or is gone, Claude takes over from there. |
| "Never look at my WhatsApp" | Paints that app black in every picture, and neither reads nor uses it |
| "Use the Windows voice" / "Use the natural voice" / "Change your voice" | Changes how it sounds |
| "Make a report" | Saves a text file on your Desktop for whoever helps you: what went wrong and when, but nothing that you said or typed, no pictures and no names. Also in the menu of the icon. |
| "Check yourself" | Checks Claude, speakers, background browser, disk space and more, and says how to fix what is wrong. Also: `.venv\Scripts\python doctor.py` |
| "Go to sleep" | Goes to sleep. Other ways of saying it work too. |
| "Open Claude Code in my resume folder and ask it to fix the tests" | Opens the Claude app there with that filled in. You check it and press Enter. |
| "In my Biology project in Claude, ask for a summary" | Does it at claude.ai in your browser, so be signed in there. Other AI sites work the same way. |
| "Find today's top 5 AI news and save it on my desktop" | Searches the web and writes the file, without opening a browser |
| "Scroll down", "Next tab", "Undo", "Close this window", "Click Save", "Type hello", then "Again" | Done at once, without the AI. Names like Send, Pay or Delete still go to Claude, which asks first. |
| "Where do I change the font? Show me." | Puts an orange box around it and explains, and leaves the click to you |
| "When I say good morning, open my mail and the news" | From then on, "good morning" does that |
| Ctrl+Alt+J, then type | The same as speaking, for quiet places. It works while it sleeps, too. |
| "On my phone, switch on battery saver" / "Text Dad from my phone that I'll be late" | Does it on your [Android phone](#your-android-phone-too). Your laptop stays free meanwhile. |
| "Copy my last 3 photos from my phone" | Puts them into Downloads, "From phone" |
| "Any messages on my phone?" / "Show my phone" / "Where is my phone?" | Reads its notifications / shows it live in a window / lets it ring |
| "Remind me at 5 to call Dad", "Play lofi music in 10 minutes" | Says it, or does it, at that time. The laptop and the app must be on. |
| "Remember that my sister's name is Anita" / "Forget that" | Keeps it for later sessions in `memory.txt` |
| "Open Chrome", "Open keybr.com", "Search YouTube for lofi music", "Google the weather in Patna", "What is 64 times 37?", "Set a timer for 10 minutes", "Volume to 40", "Pause", "How much battery is left?" | Done at once, without the AI |
| "Open YouTube on my phone", "Close YouTube on my phone" | Done at once on the phone, without the AI |
| "Open the calculator and work out 73 times 58", "Play Hanuman Chalisa on YouTube" | The clear first step is done at once, and the AI goes on from there |
| "How much did that use?", "How much limit is left?" | Tells you what the last command took of your 5-hour Claude limit. Other Claude chats running at the same time count too |
| "Make the screen darker", "Lock the laptop", "Restart" | Does it. It always asks before a restart or shutdown. |
| "Change your name to Nova" | Renames itself |

It also goes to sleep after 2 quiet minutes, and says so. The box in the corner shows "Hearing you..." while you speak, and what it understood. Right-click the tray icon to turn off the microphone, stop it from starting with Windows, or open the log.

To run one command without a microphone:

```powershell
.venv\Scripts\python core.py "open calculator and work out 12 times 7"
```

Settings live in `config.json`, created when you rename it: `name`, `language` (`en`, `hi`, ...), `model` (such as `sonnet` or `claude-opus-5-6`), `effort` (`low` to `max`; empty means the model's own default), `auto_sleep_seconds`, and `sounds`, `only_my_voice` and `mouse_takeover` (`true` or `false`).

## Speed

Measured on one laptop (i7-13620H, RTX 4050), a few runs each:

| | |
|---|---|
| Speech to text, one sentence | 0.4 to 1 s on the graphics card, about 2 s with the smaller model on the processor |
| Commands that need no AI (open an app, a sum, a YouTube search) | well under a second, plus the time the app or the page needs |
| Simple tasks with the AI (a note, a mail) | 6 to 12 s |
| First command on a fresh install | 28 s, measured once |
| In its own browser: read a page, type, click | 12 ms, 5 ms, 60 ms |
| A form with 6 fields in the background | 31 s with Claude, 4 to 9 s as a saved task without it |
| Checking a button before it is pressed | about 10 ms |

`patches/noca-fast-screenshots.patch` makes NOCA skip an accessibility scan of every open window before each screenshot. That scan could take up to 10 seconds when one app was slow to answer.

## Known problems

- Claude sometimes drops out, also in the middle of a task. The app then starts a new session by itself, which gets the steps so far and Claude's own notes, looks at the screen and goes on. After three times it gives up and tells you.
- It follows the loudest voice. If someone next to you speaks as loudly as you do, their words can be mixed with yours. Let it learn your voice, so that they are not taken as a command.
- It cannot control apps that run as administrator, and it sees only the main monitor.
- Your own browser falls asleep when other windows cover it completely. That is why it uses one of its own in the background.
- It works best with Claude. With a [free key](#free-key) it makes more mistakes. Working without the internet is possible with Ollama, but needs a strong computer.
- Some laptops have a noise remover that also removes your voice. The app goes around it, and tries another way after 10 seconds of pure silence. Which way it uses is in the log ("microphone: speech").

## Help and problems

Say "check yourself" first: it finds most problems and says how to fix them. If that does not help, say "make a report" and [open an issue](https://github.com/rishu-tgbmrk11-boop/noca-voice/issues/new/choose) with that file. Found a way around the safety rules? See [SECURITY.md](SECURITY.md). Want to change something? See [CONTRIBUTING.md](CONTRIBUTING.md).

## Files

| File | Job |
|---|---|
| `install.ps1`, `setup.ps1`, `uninstall.ps1` | Put it on a laptop, and take it off again |
| `app.py` | Tray app: microphone, wake word, speech, permission |
| `still.py` | Knows when the screen has come to rest after an action, also while a video plays. The idea to look only at what newly changed is from [FlashCUA](https://cmu-l3.github.io/blog/2026/flashcua/) |
| `ears.py` | Finds where a sentence starts and ends, also with a fan, music or people in the background |
| `core.py` | Starts NOCA's controller and runs Claude Code |
| `hands.py` | The tools Claude can use, and what is blocked |
| `skills.py` | What needs no mouse: files, reminders, memory, sound, power, and the exact names of buttons |
| `microphone.py` | Finds a way to the microphone that really lets your voice through |
| `brain.py` | Another AI with a key, in the place of Claude Code |
| `gate.py` | Which buttons, keys and fields need your yes |
| `browser.py` | Its own browser in the background |
| `behind.py` | Uses an app window that stays behind yours |
| `phone.py`, `hand.jar` | Your Android phone, over a cable or Wi-Fi. `hand.jar` is built from `android/hand` |
| `mirror.py`, `qr.py` | The phone live in a window, and the code that links it |
| `remote.py` | Commands from your phone, from anywhere |
| `doctor.py` | Checks that everything works, and says how to fix it |
| `fetch.py` | Downloads the speech models for the setup, and shows how far it is |
| `instant.py` | Everyday actions in the window in front, without the AI |
| `speaker.py` | Plays its voice and sounds at once, and knows exactly when it is making noise |
| `voiceid.py` | Tells your voice from others |
| `promise.py` | Checks on the screen whether a "Done" is true before you hear it |
| `clock.py` | Measures how long each part of a step takes |
| `takeover.py` | Notices that you took the mouse |
| `natural.py` | Its natural voice |
| `report.py` | Problem reports without anything private |
| `usage.py` | Counts how much of your Claude limit a command used |
| `credentials.py` | Makes a private certificate and token for the controller, which listens only on `127.0.0.1` |

## Tests

After every change, it is installed on a brand-new Windows machine at GitHub, tested, started and removed there. The phone app is built and tested on a virtual phone.

**Twenty everyday tasks** with the real AI and the real tools, on pretend pages and files (`tests/tasks.py`): filling in forms, answering a mail, booking, finding a file, corrections halfway, saying no, and a mail that tries to give the AI orders. It compares each run with the last one. You can go on working meanwhile.

| AI | Passed | Average | Worth at API prices |
|---|---|---|---|
| Claude Opus 5.6, medium effort | 20 of 20 | 14 s | about $0.05 a task |

```powershell
.venv\Scripts\python tests\tasks.py         # uses some of your Claude limit
.venv\Scripts\python tests\tasks.py --phone # nine tasks on an Android emulator
.venv\Scripts\python tests\bench.py         # where the time of a step goes, and whether a change makes it faster; also uses your limit
```

While Jarvis works, `clock.py` writes how many milliseconds each part of a step took to `logs/timing.jsonl`: only names of parts and numbers, nothing that was said, typed or read.

The other tests use none:

```powershell
.venv\Scripts\python tests\test_decide.py     # what counts as a wake word, a command or a yes
.venv\Scripts\python tests\test_hands.py      # what it refuses to click, with a fake keyboard
.venv\Scripts\python tests\test_short.py     # the short way to write several steps, and that each one is checked like any other
.venv\Scripts\python tests\test_promise.py   # when it may say "Done" before the AI has looked at the result
.venv\Scripts\python tests\test_brain.py     # another AI than Claude, with a pretend server: limits, errors, stop and corrections
.venv\Scripts\python tests\test_report.py    # that a problem report holds nothing private
.venv\Scripts\python tests\test_gate.py      # which buttons need a yes
.venv\Scripts\python tests\test_phone.py     # what it may do on a phone, with a pretend one
.venv\Scripts\python tests\test_still.py     # when the screen has come to rest, also with a video on it
.venv\Scripts\python tests\test_moving.py    # the same on a real page in the background browser
.venv\Scripts\python tests\test_remote.py    # commands from the phone, and what a stranger or a bad relay could try
.venv\Scripts\python tests\test_places.py    # that a click lands where the AI sees it in its picture
.venv\Scripts\python tests\test_behind.py    # a real browser and a real app in the background; you can go on working
.venv\Scripts\python tests\test_skills.py    # files, reminders, memory, and what is off limits
.venv\Scripts\python tests\test_quick.py     # which app or page is meant, and what is left to the AI
.venv\Scripts\python tests\test_fetch.py     # the line that shows how far a download is
.venv\Scripts\python tests\test_instant.py   # scrolling, tabs, undo and clicks by name, and what is left to Claude
.venv\Scripts\python tests\test_app.py        # what it says and does, with a fake Claude
.venv\Scripts\python tests\test_voice.py     # telling voices apart, also in noise
.venv\Scripts\python tests\test_listening.py  # spoken commands over a fan, music and people talking
```

The listening test gives 6 commands in each kind of noise. In all of them, at least 5 must arrive whole and on their own.

## Licenses

This project's code is under the [MIT License](LICENSE). Ideas for the background work, the checks before risky buttons, hidden password managers and saved tasks came from reading [Freefall](https://github.com/walidboulanouar/freefall); the code here is its own. The natural voice "joe" is CC0; the program that speaks it, Piper, is under GPL 3.0 and is installed separately by `setup.ps1`. NOCA is © NVIDIA and under Apache 2.0; `setup.ps1` downloads it from NVIDIA, and the patch to it is offered under Apache 2.0 too. The voice model is [WeSpeaker's ResNet34](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM), used unchanged under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); `setup.ps1` downloads it (26 MB). Other libraries keep their own licenses: pystray is LGPLv3, and NVIDIA's CUDA libraries are proprietary.

This is an independent project. It is not made, endorsed or supported by NVIDIA or Anthropic. Claude Code runs unmodified and is not included; [Anthropic's rules](https://code.claude.com/docs/en/legal-and-compliance) require each person to use their own account or API key.
