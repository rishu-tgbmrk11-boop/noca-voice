"""Rules for what counts as a wake word, a command, a yes, or nothing. Run: .venv\\Scripts\\python tests\\test_decide.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import whole_sentences
from app import ASLEEP, AWAKE, WORKING, decide, pause_needed, without_echo

CASES = [
    (ASLEEP, "Jarvis, wake up.", "wake"), (ASLEEP, "Hey Jarvis, wake up.", "wake"), (ASLEEP, "Wake up, Jarvis", "wake"),
    (ASLEEP, "Jarvis, wakeup.", "wake"), (ASLEEP, "Jarvis, wake up. Jarvis, wake up.", "wake"),
    (ASLEEP, "Jarvis, Jarvis, wake up", "wake"), (ASLEEP, "Jarvis, make up", "wake"), (ASLEEP, "Jarvis, wake up now please", "wake"),
    (ASLEEP, "Jarvis, set a wake up call for six", "maybe wake"), (ASLEEP, "Jarvis, what is up", "maybe wake"),
    (ASLEEP, "Jarvis", "asleep"), (ASLEEP, "Hey Jarvis", "asleep"), (ASLEEP, "Jarvis, Jarvis", "asleep"), (ASLEEP, "wake up", "ignore"), (ASLEEP, "Jarvis, are you there?", "wake"),
    (ASLEEP, "Jarvis, listen. Jarvis, listen.", "wake"), (ASLEEP, "Hello Jarvis, can you hear me?", "wake"), (ASLEEP, "Hey Jarvis, are you listening?", "wake"),
    (ASLEEP, "Jarvis, why are you not responding?", "wake"), (ASLEEP, "Jarvis suno", "wake"), (ASLEEP, "Jarvis is not responding anymore", "maybe wake"),
    (ASLEEP, "Jarvis, listen to this song", "maybe wake"), (ASLEEP, "Look at Jarvis", "maybe wake"), (ASLEEP, "Can you listen to me?", "ignore"),
    (ASLEEP, "Jarvis, wake up and open YouTube", "wake and run"), (ASLEEP, "Hey Jarvis wake up, what time is it?", "wake and run"),
    (ASLEEP, "Jarvis, wake up at six", "maybe wake"), (ASLEEP, "Jarvis, wake up. Jarvis, wake up now", "wake"),
    (ASLEEP, "bro why is it not working Jarvis wake up", "wake"), (ASLEEP, "I don't know what happened. Jarvis, wake up. Jarvis, listen.", "wake"),
    (ASLEEP, "Let me check that for you. Jarvis, can you hear me?", "wake"), (ASLEEP, "Jarvis, wake up, bro", "wake"),
    (ASLEEP, "I told him Jarvis will wake up at six", "ignore"), (ASLEEP, "This is the project where Jarvis can open apps", "ignore"),
    (ASLEEP, "Jarvis, wake up, it's waking time", "wake"), (ASLEEP, "Jarvis, don't wake up", "maybe wake"), (ASLEEP, "open YouTube", "ignore"),
    (ASLEEP, "Hey Jarvis, open YouTube", "maybe wake"), (AWAKE, "Hey Jarvis, open YouTube", "run"), (ASLEEP, "I was watching a movie where Jarvis talks", "ignore"),
    (ASLEEP, "Jarvis go to sleep", "ignore"), (AWAKE, "Jarvis.", "wake"), (AWAKE, "Jarvis, listen. Jarvis, listen.", "wake"), (AWAKE, "Jarvis, listen to this song and name it", "run"), (AWAKE, "Jarvis, wake up", "wake"), (AWAKE, "Okay, go to sleep.", "sleep"),
    (AWAKE, "Go to sleep", "sleep"), (AWAKE, "Jarvis, go to sleep.", "sleep"), (AWAKE, "Okay, go sleep.", "sleep"),
    (AWAKE, "Okay, go and sleep.", "sleep"), (AWAKE, "You sleep, you sleep. I will tell you when to wake up.", "sleep"),
    (AWAKE, "so jao", "sleep"), (AWAKE, "Jarvis, go to sleep, it's sleeping time", "sleep"), (AWAKE, "don't go to sleep", "run"), (AWAKE, "Put the laptop to sleep", "run"), (AWAKE, "how do I sleep better", "run"),
    (AWAKE, "go back", "run"), (AWAKE, "Open Notepad", "run"), (AWAKE, "Thank you so much. Thank you.", "ignore"),
    (AWAKE, "Change your name to Nova", "rename"), (WORKING, "stop", "stop"), (WORKING, "Jarvis stop", "stop"), (WORKING, "Jarvis.", "wake"), (WORKING, "Jarvis, Jarvis,", "wake"), (AWAKE, "Stop.", "ignore"),
    (WORKING, "Don't do this task.", "stop"), (WORKING, "Jarvis, don't do that", "stop"), (WORKING, "No, no, cancel this task", "stop"), (WORKING, "never mind", "stop"),
    (WORKING, "Don't do this, do the other one", "add"), (WORKING, "stop the music", "add"), (WORKING, "leave a note for me", "add"), (AWAKE, "cancel this", "run"),
    (WORKING, "Hey, what are you doing, man?", "status"), (WORKING, "Jarvis, listen.", "status"), (WORKING, "Tell me what happened", "status"),
    (WORKING, "what happened to the file", "add"), (AWAKE, "Fine.", "ignore"),
    (WORKING, "make it red instead", "add"), (WORKING, "Jarvis, also add a door", "add"),
    (WORKING, "thank you", "ignore"), (WORKING, "okay go to sleep", "sleep"), (WORKING, "you can sleep now", "sleep"),
]
ASKING = [("yes", "ignore"), ("Jarvis, yes.", "yes"), ("Jarvis no", "no"), ("Jarvis, know", "no"),
          ("Jarvis yesterday was fun", "no"), ("Jarvis yes no don't", "no"), ("Jarvis", "ignore")]

wrong = [(s, t, want, decide(s, t, "Jarvis")[0]) for s, t, want in CASES if decide(s, t, "Jarvis")[0] != want]
wrong += [("asking", t, want, decide(WORKING, t, "Jarvis", True)[0]) for t, want in ASKING if decide(WORKING, t, "Jarvis", True)[0] != want]

# Its own voice, heard back through the microphone, must not become a command.
MOON = "The Moon is about 384,400 km from Earth. It drifts away about 3.8 cm each year."
ECHO = [("The moon is about 384,400 kilometers from Earth", MOON, ""), ("kilometers centimeters", MOON, ""),
        ("the moon is about stop", MOON, "stop"), ("the moon is about Jarvis open paint", MOON, "jarvis open paint"),
        ("", MOON, ""), ("Yes?", "Yes?", ""), ("Yes. Open calculator and work out", "Yes?", "open calculator and work out"),
        ("It drifts away now please draw a red car", MOON, "now please draw a red car"),
        ("Done the house is drawing", "Done, the house is drawn.", ""), ("open youtube", "Done, the house is drawn.", "open youtube")]
wrong += [("echo", h, w, without_echo(h, s, "jarvis")) for h, s, w in ECHO if without_echo(h, s, "jarvis").lower() != w]
# What may be spoken while the answer is still being written.
PARTS = [("The Moon is far", ""), ("The Moon is far. It", "The Moon is far."), ("It is 3.8 cm. Next", "It is 3.8 cm."), ("It is 3.8", ""),
         ("The answer is 2,368. Shall", "The answer is 2,368."), ("1. The Moon", ""), ("Facts:\n1. The", "Facts:"), ("Done.", ""), ("Done. SLEEP", "Done."), ("IGNORE", "")]
wrong += [("part", t, w, whole_sentences(t)) for t, w in PARTS if whole_sentences(t) != w]
PAUSES = [("Open Paint.", 0.6), ("Open YouTube and", 1.1), ("Search for the...", 1.1)]
wrong += [("pause", t, w, pause_needed(t)) for t, w in PAUSES if pause_needed(t) != w]
print("\n".join(map(str, wrong)) or f"all {len(CASES) + len(ASKING) + len(ECHO) + len(PAUSES) + len(PARTS)} rules pass")
sys.exit(bool(wrong))
