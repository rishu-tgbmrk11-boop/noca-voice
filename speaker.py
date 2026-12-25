"""Plays the app's own sounds through one line that stays open while the app is awake. Opening it can take almost a second,
so without this every answer comes late, and the app cannot know when it is really making noise and when to listen again."""
import threading, time
import numpy as np
import sounddevice as sd

RATE = 22050


class Speaker:
    def __init__(self):
        self.stream, self.sound, self.at, self.until, self.lock = None, np.zeros(0, "float32"), 0, 0.0, threading.Lock()

    def fill(self, out, frames, *_):
        part = self.sound[self.at:self.at + frames]
        out[:len(part)] = part[:, None]
        out[len(part):] = 0
        if len(part):
            self.at += len(part)
            self.until = time.time() + len(part) / RATE + 0.1       # what is on its way to the speakers

    def open(self):
        """Raises if there is no way to play sound."""
        with self.lock:
            if self.stream is not None and self.stream.active:
                return
            self.shut()
            wrong = None
            for way in self.ways():             # the first is the fastest. But sometimes Windows refuses it for a while, and then any sound is better than none
                try:
                    self.stream = sd.OutputStream(samplerate=RATE, channels=2, dtype="float32", callback=self.fill, **way)
                    self.stream.start()
                    return
                except Exception as e:
                    wrong = wrong or e
                    self.shut()
            raise wrong or OSError("this laptop has no speakers")

    @staticmethod
    def ways():
        apis = {h["name"]: h["default_output_device"] for h in sd.query_hostapis() if h["default_output_device"] >= 0}
        fast = next((d for n, d in apis.items() if "WASAPI" in n), None)
        if fast is not None:
            yield {"device": fast, "latency": "low", "extra_settings": sd.WasapiSettings(auto_convert=True)}
            yield {"device": fast, "latency": "high", "extra_settings": sd.WasapiSettings(auto_convert=True)}
        for name in ("DirectSound", "MME"):
            for n, d in apis.items():
                if name in n:
                    yield {"device": d, "latency": "low"}

    def shut(self):
        s, self.stream = self.stream, None
        if s is not None:
            try:
                s.close()
            except Exception:
                pass

    def close(self):
        with self.lock:
            self.stop()
            self.shut()

    def play(self, sound):
        self.open()
        self.sound, self.at = np.zeros(0, "float32"), 0
        self.until = time.time() + 0.1
        self.sound = np.asarray(sound, "float32")

    def stop(self):
        self.sound, self.at = np.zeros(0, "float32"), 0

    def sounding(self):
        return self.at < len(self.sound) or time.time() < self.until


def default_devices():
    """The speakers and the microphone Windows uses now. They change when a headset is connected."""
    import comtypes
    from comtypes import COMMETHOD, GUID, HRESULT, IUnknown
    from ctypes import POINTER, c_int, c_void_p
    from ctypes.wintypes import DWORD, LPWSTR

    class Device(IUnknown):
        _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
        _methods_ = [COMMETHOD([], HRESULT, "a"), COMMETHOD([], HRESULT, "b"), COMMETHOD([], HRESULT, "GetId", (["out"], POINTER(LPWSTR)))]

    class Devices(IUnknown):
        _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
        _methods_ = [COMMETHOD([], HRESULT, "a", (["in"], c_int), (["in"], DWORD), (["out"], POINTER(c_void_p))),
                     COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], c_int), (["in"], c_int), (["out"], POINTER(POINTER(Device))))]
    comtypes.CoInitialize()
    all_ = comtypes.CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), interface=Devices)
    ids = []
    for kind in (0, 1):
        try:
            ids.append(all_.GetDefaultAudioEndpoint(kind, 0).GetId())
        except comtypes.COMError:       # there is none
            ids.append(None)
    return tuple(ids)
