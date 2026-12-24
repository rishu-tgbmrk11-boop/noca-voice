"""Builds hand.jar, the small program that phone.py starts on the phone, out of hand/Hand.java and the app's Screen.java.
Needs the Android SDK (ANDROID_HOME) and Java (JAVA_HOME). hand.jar is in the repository, so only people who change it need this."""
import glob, os, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sdk = os.environ["ANDROID_HOME"]
tools = os.path.join(sdk, "build-tools", "36.0.0")          # always the same versions, or the same code gives other bytes
bat = lambda name: name + (".bat" if os.name == "nt" else "")
java = os.path.join(os.environ["JAVA_HOME"], "bin")
android = os.path.join(sdk, "platforms", "android-36", "android.jar")
lambdas = os.path.join(tools, "core-lambda-stubs.jar")
with tempfile.TemporaryDirectory() as t:
    subprocess.run([os.path.join(java, "javac"), "-nowarn", "-Xlint:-options", "-g:source,lines", "-source", "8", "-target", "8", "-encoding", "UTF-8", "-bootclasspath", android + os.pathsep + lambdas, "-d", t,
                    os.path.join(HERE, "hand", "Hand.java"), os.path.join(HERE, "hand", "Shell.java"), os.path.join(HERE, "app", "src", "main", "java", "noca", "Screen.java")], check=True)
    subprocess.run([os.path.join(tools, bat("d8")), "--release", "--min-api", "26", "--lib", android, "--output", t,
                    *sorted(glob.glob(os.path.join(t, "noca", "*.class")))], check=True, env=dict(os.environ, PATH=java + os.pathsep + os.environ["PATH"]))
    out = os.path.join(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(HERE), "hand.jar")
    with zipfile.ZipFile(out, "w") as z:            # not packed: the same code gives the same bytes on every computer, so anybody can check it
        entry = zipfile.ZipInfo("classes.dex", (2026, 1, 1, 0, 0, 0))
        entry.create_system = 3
        z.writestr(entry, open(os.path.join(t, "classes.dex"), "rb").read())
print(out, os.path.getsize(out), "bytes")
