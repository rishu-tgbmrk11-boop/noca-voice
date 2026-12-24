# Helping with noca-voice

Problem reports help the most, above all from laptops, microphones, languages and phones that nobody has tried yet. The form asks for what is needed.

## Changing the code

1. Install it by hand, as described under [Install](README.md#install), in a folder of its own.
2. Make the change. For anything big, open an issue first, so that no work is wasted.
3. Run the tests that belong to it. They are listed under [Tests](README.md#tests), and the [phone app](android/README.md#build-and-test) has its own. Most need no AI and do not touch your mouse.
4. Open a pull request that says what was wrong and how you checked it. GitHub then runs the tests on a fresh Windows machine and a virtual phone.

## What matters here

- **Safety rules live in code**, in `gate.py`, not only in the instructions to the AI. A change that loosens one needs a very good reason. A new one needs a line in `tests/test_gate.py`.
- After a change to `gate.py`, `phone.py` or `brain.py`, run `python android/build_rules.py`, so that the phone app has the same rules.
- After a change to `Screen.java` or `Hand.java`, run `python android/build_hand.py`.
- Every fixed bug gets a test that failed before.
- Speed is a feature: measure before and after if you change something on the way from voice to action.
- Few lines, plain words, and no new library where a few lines do.
- No keys, recordings, screenshots of private things or real names in code, tests and issues.
