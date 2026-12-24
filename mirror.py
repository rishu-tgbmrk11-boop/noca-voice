"""The phone live in a window on the laptop, for the user: click, scroll and type in it. Runs as a program of its own. Nothing of it goes to the AI, and it cannot be seen in the AI's pictures of the screen.
The phone sends its screen as a film with Android's own screenrecord. python mirror.py"""
import ctypes, os, queue, subprocess, sys, threading, time
import av
import phone

P = phone.Phone()


class Film(threading.Thread):
    """Keeps the newest picture of the phone."""
    def __init__(self, wide, high):
        super().__init__(daemon=True)
        self.wide, self.high, self.new, self.on, self.p, self.count = wide, high, queue.Queue(1), True, None, 0

    def run(self):
        while self.on:
            self.p = subprocess.Popen([phone.adb_path(), "-s", P.serial, "exec-out", f"screenrecord --output-format=h264 --bit-rate 8000000 --size {self.wide}x{self.high} --time-limit 175 -"],
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=phone.HIDE)
            reader, began = av.CodecContext.create("h264", "r"), time.time()
            reader.flags |= av.codec.context.Flags.low_delay
            while self.on:
                part = self.p.stdout.read1(1 << 16)
                if not part:
                    break
                for packet in reader.parse(part):
                    for frame in reader.decode(packet):
                        self.count += 1
                        while not self.new.empty():
                            self.new.get_nowait()
                        self.new.put(frame)
            if time.time() - began < 2:         # locked away, unplugged or switched off
                time.sleep(1.5)

    def close(self):
        self.on = False
        if self.p:
            self.p.kill()


class Fingers:
    """Touches and keys, sent to the phone's own `input` program one after the other, without waiting for it."""
    def __init__(self):
        self.p = subprocess.Popen([phone.adb_path(), "-s", P.serial, "shell", "-T", "sh"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=phone.HIDE)

    def do(self, words):
        try:
            self.p.stdin.write(words.encode() + b"\n")
            self.p.stdin.flush()
        except OSError:
            self.__init__()

    def text(self, s):
        self.do("input text '" + s.replace("%", "\\%").replace(" ", "%s").replace("'", "'\\''") + "'")


def main(check=0):
    import tkinter as tk
    from PIL import ImageTk
    P.find()
    size = [int(n) for n in P.adb("shell", "wm size").split()[-1].split("x")]
    root = tk.Tk()
    high = min(int(root.winfo_screenheight() * 0.8), 1100)
    k = size[1] / high
    wide, tall = round(size[0] / k / 16) * 16, high // 16 * 16
    film, hand = Film(wide, tall), Fingers()
    root.title(P.adb("shell", "getprop ro.product.model") or "Your phone")
    root.resizable(False, False)
    root.configure(bg="#1d0d09")
    if check:
        root.geometry("+-3000+0")
    face = tk.Label(root, bd=0, bg="black", width=wide, height=tall)
    face.image = tk.PhotoImage(width=wide, height=tall)
    face.configure(image=face.image)
    face.pack()
    row = tk.Frame(root, bg="#1d0d09")
    row.pack(fill="x")
    for name, key in (("Back", 4), ("Home", 3), ("Apps", 187)):
        tk.Button(row, text=name, command=lambda key=key: hand.do(f"input keyevent {key}"), bd=0, bg="#1d0d09", fg="white", activebackground="#3b1c14", activeforeground="white", font=("Segoe UI", 11), pady=6).pack(side="left", expand=True, fill="x")
    root.update()
    # The user's own window: pictures of the laptop's screen, such as those for the AI, leave it out.
    top = ctypes.windll.user32.GetAncestor(root.winfo_id(), 2)
    ctypes.windll.user32.SetWindowDisplayAffinity(ctypes.c_void_p(top), 0x11)
    place = lambda e: (max(0, min(size[0] - 1, round(e.x * size[0] / wide))), max(0, min(size[1] - 1, round(e.y * size[1] / tall))))
    start = [None, 0.0]

    def down(e):
        start[:] = place(e), time.time()

    def up(e):
        (x, y), (x2, y2), ms = start[0], place(e), round((time.time() - start[1]) * 1000)
        if abs(x - x2) + abs(y - y2) < 24:
            hand.do(f"input swipe {x} {y} {x} {y} {ms}" if ms > 450 else f"input tap {x} {y}")
        else:
            hand.do(f"input swipe {x} {y} {x2} {y2} {max(120, min(ms, 900))}")

    def wheel(e):
        x, y = place(e)
        by = round(size[1] * 0.28) * (1 if e.delta > 0 else -1)
        hand.do(f"input swipe {x} {y} {x} {max(5, min(size[1] - 5, y + by))} 180")
    typed, KEYS = [], {"Return": 66, "BackSpace": 67, "Escape": 4, "Left": 21, "Right": 22, "Up": 19, "Down": 20, "Tab": 61, "Home": 3}

    def flush():
        if typed:
            hand.text("".join(typed))
            typed.clear()

    def key(e):
        if e.keysym in KEYS:
            flush()
            hand.do(f"input keyevent {KEYS[e.keysym]}")
        elif e.char and e.char.isprintable() and e.char.isascii():
            typed.append(e.char)
            root.after(120, flush)
    face.bind("<Button-1>", down)
    face.bind("<ButtonRelease-1>", up)
    face.bind("<Button-3>", lambda e: hand.do("input keyevent 4"))
    root.bind("<MouseWheel>", wheel)
    root.bind("<Key>", key)
    film.start()
    began = time.time()

    def show():
        try:
            frame = film.new.get_nowait()
            face.image = ImageTk.PhotoImage(frame.to_image())
            face.configure(image=face.image)
        except queue.Empty:
            pass
        if check and time.time() - began > check:
            root.destroy()
        else:
            root.after(12, show)
    show()
    root.mainloop()
    film.close()
    hand.p.kill()
    return film.count


if __name__ == "__main__":
    try:
        main()
    except ValueError as e:
        ctypes.windll.user32.MessageBoxW(None, str(e), "Your phone", 0x40)
