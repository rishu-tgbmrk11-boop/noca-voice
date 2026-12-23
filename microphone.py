"""Opens the microphone in the way that reaches it best. Windows offers several, and on some laptops the usual one goes
through a noise remover that also removes the user's voice: then the app hears nothing at all and just seems to wait."""
import numpy as np
import sounddevice as sd
from ears import BLOCK, RATE

WAYS = ("speech", "raw", "plain")       # made for speech recognition; as it comes from the hardware; what most apps get
ABOUT_10_S = 10 * RATE // BLOCK


def settings(way):
    s = sd.WasapiSettings(auto_convert=True)
    if way == "speech":
        s._streaminfo.streamCategory = 9        # AudioCategory_Speech
    elif way == "raw":
        s._streaminfo.streamOption = 1          # AUDCLNT_STREAMOPTIONS_RAW
    return s


def open_stream(way, put):
    """An open stream that hands every block to `put`. Raises if this way does not work here."""
    hear = lambda d, *_: put(d.mean(1).copy())
    if way == "plain":
        return sd.InputStream(samplerate=RATE, blocksize=BLOCK, channels=1, dtype="float32", callback=hear)
    wasapi = next(h for h in sd.query_hostapis() if "WASAPI" in h["name"])
    device = wasapi["default_input_device"]
    return sd.InputStream(device=device, samplerate=RATE, blocksize=BLOCK, channels=min(2, sd.query_devices(device)["max_input_channels"]),
                          dtype="float32", extra_settings=settings(way), callback=hear)


class Alive:
    """A working microphone always gives a little hiss, even in a silent room. Pure zeros mean that something swallows the sound."""
    def __init__(self):
        self.blocks = self.dead = 0

    def check(self, block):
        """None while it is not sure, else True or False. Judges every 10 seconds."""
        self.blocks += 1
        self.dead += float(np.abs(block).max()) < 1e-4
        if self.blocks < ABOUT_10_S:
            return None
        alive = self.dead < 0.98 * self.blocks
        self.blocks = self.dead = 0
        return alive
