"""Makes a finished version of the Android app, so that the Update button in the app finds it.
    python android/publish.py "What is new, in one or two sentences"            builds and signs it, and shows what would be published
    python android/publish.py "..." --really                                    also puts it on GitHub as a release; then push website/phone.json
It needs JAVA_HOME, ANDROID_HOME, the GitHub program gh, and the signing key: NOCA_KEY (file), NOCA_KEY_PASS (a file with its password) and NOCA_KEY_BEFORE
(the proof that this key follows the one of the first test versions). Whoever loses that key can never update the app again."""
import hashlib, json, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = "rishu-tgbmrk11-boop/noca-voice"
EXE = ".exe" if os.name == "nt" else ""


def run(*a, **k):
    r = subprocess.run([str(x) for x in a], capture_output=True, text=True, encoding="utf-8", errors="replace", **k)
    if r.returncode:
        sys.exit(f"Failed: {os.path.basename(str(a[0]))} {a[1] if len(a) > 1 else ''}\n{(r.stdout + r.stderr)[-1500:]}")
    return r.stdout


def main():
    news = next((a for a in sys.argv[1:] if not a.startswith("--")), None)
    key, word = os.environ.get("NOCA_KEY", ""), os.environ.get("NOCA_KEY_PASS", "")
    if not news or not os.path.exists(key) or not os.path.exists(word):
        sys.exit(__doc__)
    tools = os.path.join(os.environ["ANDROID_HOME"], "build-tools", "36.0.0")
    java = os.path.join(os.environ["JAVA_HOME"], "bin", "java" + EXE)
    signer = [java, "-jar", os.path.join(tools, "lib", "apksigner.jar")]
    gradle = shutil.which("gradle") or os.path.join(HERE, "gradlew" + (".bat" if os.name == "nt" else ""))
    if "--built" not in sys.argv:                           # --built: take the one that is there
        run(gradle, "--console=plain", "-q", ":app:assembleRelease", cwd=HERE)
    out = os.path.join(HERE, "app", "build", "outputs", "apk", "release")
    apk = os.path.join(out, "noca-voice.apk")
    run(os.path.join(tools, "zipalign" + EXE), "-f", "-p", "4", os.path.join(out, "app-release-unsigned.apk"), apk)
    old = os.environ.get("NOCA_KEY_BEFORE")                 # made with "apksigner rotate". Leave it in: somebody may still have a version from before
    run(*signer, "sign", *(["--lineage", old, "--rotation-min-sdk-version", "28", "--v1-signing-enabled", "false", "--v2-signing-enabled", "false"] if old else []), "--ks", key, "--ks-pass", "file:" + word, apk)
    print(run(*signer, "verify", "--print-certs", apk).splitlines()[1])
    about = run(os.path.join(tools, "aapt2" + EXE), "dump", "badging", apk)
    code, name = re.search(r"versionCode='(\d+)' versionName='([^']+)'", about).groups()
    tag = f"phone-v{name}"
    page = {"code": int(code), "name": name, "url": f"https://github.com/{REPO}/releases/download/{tag}/noca-voice.apk", "sha256": hashlib.sha256(open(apk, "rb").read()).hexdigest(), "news": news}
    print(json.dumps(page, indent=1), f"\n{apk}: {os.path.getsize(apk) // 1024} KB")
    if "--really" not in sys.argv:
        return print("Nothing was published. Add --really for that.")
    print(run("gh", "release", "create", tag, apk, "-R", REPO, "--title", f"Android app {name}", "--notes", news, "--latest=false"))
    with open(os.path.join(os.path.dirname(HERE), "website", "phone.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(page, f, indent=1, ensure_ascii=False)
    print("Now commit and push website/phone.json. The apps find it within a day.")


if __name__ == "__main__":
    main()
