package noca;

import android.content.AttributionSource;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.ContextWrapper;
import android.graphics.Bitmap;
import android.graphics.PixelFormat;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.AudioManager;
import android.media.Image;
import android.media.ImageReader;
import android.os.Build;
import android.os.SystemClock;
import android.view.InputEvent;
import android.view.Surface;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;

/** What the phone allows a computer that its owner has accepted: a second, invisible screen, and the clipboard. In Android's eyes this is the program "shell". */
final class Shell extends ContextWrapper {
    private static final String NAME = "com.android.shell";

    Shell(Context c) { super(c); }
    @Override public String getPackageName() { return NAME; }
    @Override public String getOpPackageName() { return NAME; }
    @Override public Context getApplicationContext() { return this; }
    @Override public AttributionSource getAttributionSource() { return new AttributionSource.Builder(2000).setPackageName(NAME).build(); }
    @Override public int getDeviceId() { return 0; }
    @Override public Object getSystemService(String name) {
        Object s = super.getSystemService(name);
        if (s != null && name.equals(CLIPBOARD_SERVICE)) try {      // it was made for another program
            Field f = s.getClass().getDeclaredField("mContext");
            f.setAccessible(true);
            f.set(s, this);
        } catch (ReflectiveOperationException e) { System.err.println("clipboard: " + e); }
        return s;
    }

    // ---- a second screen that nobody sees ----
    private VirtualDisplay screen;
    private ImageReader eye;
    private Bitmap seen;
    private int w, h;

    /** The number of the new screen. The user goes on using the real one. */
    int open(int width, int height, int dpi) throws Exception {
        close();
        w = width;
        h = height;
        eye = ImageReader.newInstance(w, h, PixelFormat.RGBA_8888, 3);
        // public, for presentations, only its own content, touchable, and what is open there ends with it
        int flags = 1 | 2 | 8 | 1 << 6 | 1 << 8;
        if (Build.VERSION.SDK_INT >= 33) flags |= 1 << 10 | 1 << 11 | 1 << 13;      // trusted, awake on its own, no traces of touches
        if (Build.VERSION.SDK_INT >= 34) flags |= 1 << 14;                          // a cursor of its own
        Constructor<DisplayManager> make = DisplayManager.class.getDeclaredConstructor(Context.class);
        make.setAccessible(true);
        Surface s = eye.getSurface();
        screen = make.newInstance(this).createVirtualDisplay("noca", w, h, dpi, s, flags);
        if (screen == null) throw new IllegalStateException("This phone gives no second screen.");
        int id = screen.getDisplay().getDisplayId();
        try {                                   // no keyboard popping up, neither there nor in front of the user
            Object wm = Class.forName("android.view.WindowManagerGlobal").getMethod("getWindowManagerService").invoke(null);
            if (Build.VERSION.SDK_INT >= 31) wm.getClass().getMethod("setDisplayImePolicy", int.class, int.class).invoke(wm, id, 2);
        } catch (ReflectiveOperationException e) { System.err.println("keyboard: " + e); }
        return id;
    }

    void close() {
        if (screen != null) screen.release();
        if (eye != null) eye.close();
        screen = null;
        eye = null;
        seen = null;
    }

    /** What it shows now. */
    Bitmap look() {
        for (int k = 0; k < 40; k++) {
            Image i = eye.acquireLatestImage();
            if (i != null) {
                Image.Plane p = i.getPlanes()[0];
                int wide = p.getRowStride() / p.getPixelStride();
                Bitmap b = Bitmap.createBitmap(wide, h, Bitmap.Config.ARGB_8888);
                b.copyPixelsFromBuffer(p.getBuffer());
                seen = wide == w ? b : Bitmap.createBitmap(b, 0, 0, w, h);
                i.close();
            }
            if (seen != null) return seen;
            SystemClock.sleep(50);
        }
        return null;
    }

    static void onto(InputEvent e, int display) throws ReflectiveOperationException {
        if (display != 0) InputEvent.class.getMethod("setDisplayId", int.class).invoke(e, display);
    }

    // ---- small things ----
    String clipboard() {
        ClipData c = getSystemService(ClipboardManager.class).getPrimaryClip();
        return c == null || c.getItemCount() == 0 || c.getItemAt(0).getText() == null ? "" : c.getItemAt(0).getText().toString();
    }

    void clipboard(String text) { getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("noca", text)); }

    /** "Where is my phone?" The alarm is loud also when the phone is silent. */
    void loud() {
        AudioManager a = getSystemService(AudioManager.class);
        a.setStreamVolume(AudioManager.STREAM_ALARM, a.getStreamMaxVolume(AudioManager.STREAM_ALARM), 0);
    }
}
