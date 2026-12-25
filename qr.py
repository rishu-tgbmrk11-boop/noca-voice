"""A QR code (up to 122 letters) without any library, and the small window that shows it while a phone is being connected."""
import sys

KINDS = {4: (2, 32, 18), 5: (2, 43, 24), 6: (4, 27, 16), 7: (4, 31, 18)}        # version: blocks, words in each, words of help for each. Level M


def matrix(text, mask=None):
    data = text.encode()
    version = next((v for v, (blocks, each, _) in KINDS.items() if len(data) <= blocks * each - 2), None)
    if not version:
        raise ValueError("too long")
    (blocks, each, extra), N = KINDS[version], 17 + 4 * version
    bits = "0100" + f"{len(data):08b}" + "".join(f"{b:08b}" for b in data)
    bits += "0000"[:blocks * each * 8 - len(bits)]
    bits += "0" * (-len(bits) % 8)
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    words += [0xEC, 0x11] * 60
    words = words[:blocks * each]
    exp, log = [1] * 512, [0] * 256
    for i in range(1, 512):                     # counting in the field that QR codes use
        v = exp[i - 1] << 1
        exp[i] = v ^ 0x11D if v > 255 else v
    for i in range(255):
        log[exp[i]] = i
    gen = [1]
    for i in range(extra):                      # words of help for each block, so that it can be read when a part is dirty
        gen = [(a if a else 0) ^ (exp[log[b] + i] if b else 0) for a, b in zip(gen + [0], [0] + gen)]
    def help_for(block):
        rest = block + [0] * extra
        for i in range(len(block)):
            now = rest[i]
            if now:
                for j, g in enumerate(gen):
                    if g:
                        rest[i + j] ^= exp[log[g] + log[now]]
        return rest[len(block):]
    parts = [words[i * each:(i + 1) * each] for i in range(blocks)]
    stream = [w for p in zip(*parts) for w in p] + [w for p in zip(*map(help_for, parts)) for w in p]
    stream = "".join(f"{w:08b}" for w in stream) + "0" * (7 if version < 7 else 0)
    m, fixed = [[0] * N for _ in range(N)], [[False] * N for _ in range(N)]
    def put(y, x, v):
        if 0 <= y < N and 0 <= x < N:
            m[y][x], fixed[y][x] = int(v), True
    for top, left in ((0, 0), (0, N - 7), (N - 7, 0)):          # the three corners
        for y in range(-1, 8):
            for x in range(-1, 8):
                put(top + y, left + x, 0 <= y <= 6 and 0 <= x <= 6 and (y in (0, 6) or x in (0, 6) or 2 <= y <= 4 and 2 <= x <= 4))
    spots = [N - 7] if version < 7 else [6, 22, 38]
    for cy in spots:
        for cx in spots:
            for y in range(-2, 3) if (cy, cx) not in ((6, 6), (6, N - 7), (N - 7, 6)) else ():
                for x in range(-2, 3):
                    put(cy + y, cx + x, max(abs(y), abs(x)) != 1)
    for i in range(18 if version == 7 else 0):          # from this size on, the code also says how large it is
        for y, x in ((i // 3, N - 11 + i % 3), (N - 11 + i % 3, i // 3)):
            put(y, x, 0x07C94 >> i & 1)
    for i in range(8, N - 8):
        for y, x in ((6, i), (i, 6)):
            if not fixed[y][x]:
                put(y, x, i % 2 == 0)
    for i in range(9):
        for y, x in ((8, i), (i, 8), (8, N - 1 - i), (N - 1 - i, 8)):
            if not fixed[y][x] and not (i == 8 and N - 1 - i in (y, x)):
                fixed[y][x] = True
    put(N - 8, 8, 1)
    way, y, up, x = iter(stream), N - 1, True, N - 1
    while x > 0:
        x -= x == 6
        for k in range(N):
            for c in (x, x - 1):
                r = N - 1 - k if up else k
                if not fixed[r][c]:
                    m[r][c] = int(next(way))
        up, x = not up, x - 2
    rules = [lambda y, x: (y + x) % 2, lambda y, x: y % 2, lambda y, x: x % 3, lambda y, x: (y + x) % 3, lambda y, x: (y // 2 + x // 3) % 2,
             lambda y, x: y * x % 2 + y * x % 3, lambda y, x: (y * x % 2 + y * x % 3) % 2, lambda y, x: ((y + x) % 2 + y * x % 3) % 2]
    def masked(k):
        o = [[v ^ (not fixed[y][x] and rules[k](y, x) == 0) for x, v in enumerate(row)] for y, row in enumerate(m)]
        code = rest = k << 10                   # which pattern it is, with help (level M is 00)
        for i in range(14, 9, -1):
            if rest >> i & 1:
                rest ^= 0x537 << i - 10
        code = (code | rest) ^ 0x5412
        for i in range(15):
            v = code >> i & 1
            y, x = (i if i < 6 else i + 1, 8) if i < 8 else (N - 15 + i, 8)
            o[y][x] = v
            y, x = (8, N - 1 - i) if i < 8 else (8, 15 - i if i < 9 else 14 - i)
            o[y][x] = v
        o[N - 8][8] = 1
        return o
    def ugly(o):                                # long lines of one colour are hard to read for a camera
        lines = ["".join(map(str, r)) for r in o] + ["".join(map(str, c)) for c in zip(*o)]
        import re
        s = sum(len(g[0]) - 2 for l in lines for g in re.finditer("0{5,}|1{5,}", l))
        s += 3 * sum(o[y][x] == o[y][x + 1] == o[y + 1][x] == o[y + 1][x + 1] for y in range(N - 1) for x in range(N - 1))
        s += 40 * sum(l.count("00001011101") + l.count("10111010000") for l in lines)
        return s + 10 * int(abs(sum(map(sum, o)) * 100 / N / N - 50) // 5)
    return masked(mask) if mask is not None else min((masked(k) for k in range(8)), key=ugly)


def draw(parent, text, size=9):
    """The code on a canvas, with the white edge that cameras need."""
    import tkinter as tk
    rows = matrix(text)
    c = tk.Canvas(parent, width=(len(rows) + 8) * size, height=(len(rows) + 8) * size, bg="white", highlightthickness=0)
    for y, row in enumerate(rows):
        for x, v in enumerate(row):
            if v:
                c.create_rectangle((x + 4) * size, (y + 4) * size, (x + 5) * size, (y + 5) * size, fill="black", width=0)
    return c


def window(text):
    import tkinter as tk
    root = tk.Tk()
    root.title("Connect your phone")
    root.configure(bg="white", padx=34, pady=26)
    root.attributes("-topmost", True)
    tk.Label(root, text="Scan this with your phone", font=("Segoe UI", 20, "bold"), bg="white", fg="#1d0d09").pack()
    draw(root, text).pack()
    tk.Label(root, justify="left", font=("Segoe UI", 12), bg="white", fg="#1d0d09", text="On the phone, in the same Wi-Fi as this laptop:\n1. Settings, Developer options (on Xiaomi under Additional settings)\n2. Switch on Wireless debugging, and tap these words\n3. Tap \"Pair device with QR code\"").pack(pady=(4, 0))
    root.after(180_000, root.destroy)
    root.mainloop()


if __name__ == "__main__":
    window(sys.argv[1])
