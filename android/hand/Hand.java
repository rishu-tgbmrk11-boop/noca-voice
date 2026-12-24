package noca;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.UiAutomation;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.Bitmap;
import android.graphics.Point;
import android.graphics.Rect;
import android.hardware.display.DisplayManager;
import android.os.Build;
import android.os.HandlerThread;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Base64;
import android.view.Display;
import android.view.InputDevice;
import android.view.KeyCharacterMap;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * The laptop's hand on the phone. phone.py starts it over adb with app_process: it is not installed, opens no port,
 * and ends as soon as the cable or connection is gone. One JSON question a line comes in, one JSON answer a line goes out.
 */
public final class Hand {
    static UiAutomation ui;
    static Context context;
    static boolean mayTouch = true;             // some phones (Xiaomi) do not let a computer touch the screen without a further setting
    static Screen last = new Screen();
    static int width, height;
    static int display = 0;                     // the screen it works on: 0 is the one the user sees
    static Shell shell;
    static PrintStream out;

    public static void main(String[] a) throws Exception {
        out = new PrintStream(System.out, true, "UTF-8");
        System.setOut(System.err);              // nothing else may get between the answers
        try {
            start();
        } catch (Throwable e) {
            out.println(new JSONObject().put("error", "start: " + whole(e)));
            System.exit(1);
        }
        if (a.length > 0 && a[0].equals("names")) mayTouch = false;     // for tests: as on a phone that forbids touching
        out.println(hello());
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        for (String line; (line = in.readLine()) != null; ) {
            if (line.trim().isEmpty()) continue;
            JSONObject answer;
            try {
                answer = act(new JSONObject(line));
            } catch (Throwable e) {
                answer = new JSONObject().put("error", e instanceof IllegalStateException ? e.getMessage() : whole(e));
            }
            out.println(answer);
        }
        System.exit(0);
    }

    static String whole(Throwable e) {
        Throwable c = e.getCause() != null ? e.getCause() : e;
        return c.getClass().getSimpleName() + " " + c.getMessage() + (c.getStackTrace().length > 0 ? " at " + c.getStackTrace()[0] : "");
    }

    static void start() throws Exception {
        if (Looper.getMainLooper() == null) Looper.prepareMainLooper();
        HandlerThread t = new HandlerThread("ui");
        t.start();
        Object line = Class.forName("android.app.UiAutomationConnection").getConstructor().newInstance();
        ui = UiAutomation.class.getDeclaredConstructor(Looper.class, Class.forName("android.app.IUiAutomationConnection")).newInstance(t.getLooper(), line);
        // 1: other helpers for people with disabilities, such as TalkBack, go on working
        UiAutomation.class.getMethod("connect", int.class).invoke(ui, 1);
        AccessibilityServiceInfo i = ui.getServiceInfo();
        i.flags |= AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS | AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;
        ui.setServiceInfo(i);
        try {
            Class<?> c = Class.forName("android.app.ActivityThread");
            Object thread = c.getMethod("systemMain").invoke(null);
            context = (Context) c.getMethod("getSystemContext").invoke(thread);
        } catch (Throwable e) {
            System.err.println("no context: " + whole(e));
        }
        if (context != null) shell = new Shell(context);
        size();
        try {                                   // a finger that is taken away without having touched anything: only to see whether that is forbidden
            ui.injectInputEvent(touch(SystemClock.uptimeMillis(), MotionEvent.ACTION_CANCEL, 0, 0), true);
        } catch (SecurityException e) {
            mayTouch = false;
        }
    }

    static void size() {
        Point p = new Point();
        if (context != null) {
            Display d = context.getSystemService(DisplayManager.class).getDisplay(display);
            if (d == null) throw new IllegalStateException("The second screen is gone.");
            d.getRealSize(p);
        }
        if (p.x == 0) {
            Bitmap b = ui.takeScreenshot();
            p.set(b.getWidth(), b.getHeight());
        }
        width = p.x;
        height = p.y;
    }

    static JSONObject hello() throws Exception {
        return new JSONObject().put("ready", true).put("width", width).put("height", height).put("android", Build.VERSION.RELEASE).put("sdk", Build.VERSION.SDK_INT)
                .put("model", Build.MODEL).put("maker", Build.MANUFACTURER).put("touch", mayTouch).put("context", context != null);
    }

    static JSONObject act(JSONObject q) throws Exception {
        JSONObject r = new JSONObject();
        switch (q.getString("do")) {
            case "hello": return hello();
            case "read": return read();
            case "idle":
                try {
                    ui.waitForIdle(q.optLong("quiet", 150), q.optLong("most", 1500));
                } catch (java.util.concurrent.TimeoutException e) {
                    r.put("busy", true);
                }
                return r;
            case "shot": return shot(q.optInt("height", 1200), q.optInt("quality", 75));
            case "press": return press(q);
            case "tap":
                tap(q.getInt("x"), q.getInt("y"), q.optInt("count", 1), q.optBoolean("long"));
                return r;
            case "drag":
                swipe(q.getInt("x"), q.getInt("y"), q.getInt("x2"), q.getInt("y2"), q.optInt("ms", 500), 350);
                return r;
            case "scroll": return scroll(q.getInt("x"), q.getInt("y"), q.getString("direction"), q.optInt("amount", 5));
            case "focus": return focus();
            case "type": return type(q.getString("text"));
            case "key": return key(q.getString("key"));
            case "apps": return apps();
            case "state": return state();
            case "screen": return screen(q.getBoolean("own"));
            case "clipboard":
                if (q.has("text")) shell.clipboard(q.getString("text")); else r.put("text", shell.clipboard());
                return r;
            case "loud": shell.loud(); return r;
            default: throw new IllegalStateException("unknown: " + q.getString("do"));
        }
    }

    /** own: from now on a second screen that nobody sees. Else back to the one the user sees, and what was open on the second one ends. */
    static JSONObject screen(boolean own) throws Exception {
        if (own && Build.VERSION.SDK_INT < 30) throw new IllegalStateException("This needs Android 11 or newer.");
        if (own && display == 0) {
            size();
            display = shell.open(width, height, context.getResources().getDisplayMetrics().densityDpi);
        } else if (!own && display != 0) {
            display = 0;
            shell.close();
        }
        last = new Screen();
        size();
        return new JSONObject().put("display", display).put("width", width).put("height", height);
    }

    static List<AccessibilityWindowInfo> windows() {
        if (display == 0) return ui.getWindows();
        List<AccessibilityWindowInfo> w = ui.getWindowsOnAllDisplays().get(display);
        return w == null ? new ArrayList<>() : w;
    }

    static AccessibilityNodeInfo active() {
        if (display == 0) return ui.getRootInActiveWindow();
        for (AccessibilityWindowInfo w : windows()) if (w.isActive() || w.isFocused()) return w.getRoot();
        return null;
    }

    static JSONObject read() throws Exception {
        size();
        last = Screen.read(windows(), active(), width, height, "");
        JSONArray items = new JSONArray();
        for (Screen.Item i : last.items)
            items.put(new JSONArray().put(i.kind).put(i.name).put(i.value).put(i.box.left).put(i.box.top).put(i.box.right).put(i.box.bottom).put(i.secret));
        return new JSONObject().put("app", last.app).put("label", label(last.app)).put("title", last.title).put("keyboard", last.keyboard)
                .put("asks", last.asksPermission).put("width", width).put("height", height).put("items", items);
    }

    static String label(String app) {
        try {
            PackageManager pm = context.getPackageManager();
            return pm.getApplicationLabel(pm.getApplicationInfo(app, 0)).toString();
        } catch (Throwable e) {
            return app;
        }
    }

    static JSONObject shot(int high, int quality) throws Exception {
        Bitmap b = display == 0 ? ui.takeScreenshot() : shell.look();
        if (b == null) throw new IllegalStateException("The phone gives no picture of this screen.");
        if (b.getConfig() == Bitmap.Config.HARDWARE) b = b.copy(Bitmap.Config.ARGB_8888, false);
        int w = b.getWidth(), h = b.getHeight(), side = Math.max(w, h);
        if (side > high) b = Bitmap.createScaledBitmap(b, Math.round(w * (float) high / side), Math.round(h * (float) high / side), true);
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        b.compress(Bitmap.CompressFormat.JPEG, quality, o);
        return new JSONObject().put("jpg", Base64.encodeToString(o.toByteArray(), Base64.NO_WRAP));
    }

    static JSONObject press(JSONObject q) throws Exception {
        int n = q.getInt("item");
        if (n < 0 || n >= last.items.size() || !last.items.get(n).name.equals(q.getString("name"))) throw new IllegalStateException("It is gone. Look again.");
        Screen.Item i = last.items.get(n);
        if (!i.node.refresh()) throw new IllegalStateException("It is gone. Look again.");
        Rect r = new Rect();
        i.node.getBoundsInScreen(r);            // it may have moved since
        boolean longer = q.optBoolean("long");
        if (mayTouch && r.intersect(0, 0, width, height) && r.width() > 1 && r.height() > 1) tap(r.centerX(), r.centerY(), 1, longer);
        else if (i.kind.equals("Input")) i.node.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
        else if (!Screen.press(i.node, longer)) throw new IllegalStateException("This cannot be pressed.");
        if (i.kind.equals("Input"))             // the cursor may take a moment to get there
            for (int k = 0; k < 10 && !(i.node.refresh() && i.node.isFocused()); k++) SystemClock.sleep(50);
        return new JSONObject();
    }

    // ---- touching ----
    static MotionEvent touch(long down, int what, float x, float y) {
        MotionEvent m = MotionEvent.obtain(down, SystemClock.uptimeMillis(), what, x, y, what == MotionEvent.ACTION_UP ? 0f : 1f, 1f, 0, 1f, 1f, 0, 0);
        m.setSource(InputDevice.SOURCE_TOUCHSCREEN);
        return onto(m);
    }

    static <E extends android.view.InputEvent> E onto(E e) {
        try {
            Shell.onto(e, display);
        } catch (ReflectiveOperationException x) {
            throw new IllegalStateException("This phone does not let me touch a second screen.");
        }
        return e;
    }

    static void put(MotionEvent m) {
        if (!ui.injectInputEvent(m, true)) throw new IllegalStateException("The phone did not take the touch.");
    }

    static final String BLOCKED = "This phone does not let a computer touch its screen. Use click_on with a name, or ask the user to switch on \"USB debugging (Security settings)\" in the developer options.";

    static void tap(int x, int y, int count, boolean longer) {
        if (!mayTouch) {                        // then press what is there by its name
            Screen.Item best = null;
            for (Screen.Item i : last.items)
                if (i.node.isClickable() && i.box.contains(x, y) && (best == null || i.box.width() * i.box.height() < best.box.width() * best.box.height())) best = i;
            if (best == null || !Screen.press(best.node, longer)) throw new IllegalStateException(BLOCKED);
            return;
        }
        for (int n = 0; n < Math.max(1, Math.min(count, 3)); n++) {
            long t = SystemClock.uptimeMillis();
            put(touch(t, MotionEvent.ACTION_DOWN, x, y));
            SystemClock.sleep(longer ? 750 : 45);
            put(touch(t, MotionEvent.ACTION_UP, x, y));
            SystemClock.sleep(60);
        }
    }

    static void swipe(int x, int y, int x2, int y2, int ms, int hold) {
        if (!mayTouch) throw new IllegalStateException(BLOCKED);
        long t = SystemClock.uptimeMillis();
        put(touch(t, MotionEvent.ACTION_DOWN, x, y));
        if (hold > 300) SystemClock.sleep(hold);            // picks a thing up before it is dragged
        for (long now; (now = SystemClock.uptimeMillis() - t - (hold > 300 ? hold : 0)) < ms; SystemClock.sleep(8)) {
            float p = now / (float) ms, soft = 1 - (1 - p) * (1 - p);
            put(touch(t, MotionEvent.ACTION_MOVE, x + (x2 - x) * soft, y + (y2 - y) * soft));
        }
        put(touch(t, MotionEvent.ACTION_MOVE, x2, y2));
        SystemClock.sleep(90);                  // stand still, or it goes on rolling
        put(touch(t, MotionEvent.ACTION_MOVE, x2, y2));
        put(touch(t, MotionEvent.ACTION_UP, x2, y2));
    }

    static JSONObject scroll(int x, int y, String direction, int amount) throws Exception {
        AccessibilityNodeInfo part = null;
        List<AccessibilityWindowInfo> all = new ArrayList<>(windows());
        all.sort((a, b) -> b.getLayer() - a.getLayer());
        for (AccessibilityWindowInfo w : all)
            if (part == null && w.getType() != AccessibilityWindowInfo.TYPE_INPUT_METHOD) part = Screen.scrollable(w.getRoot(), x, y, 0);
        boolean on = direction.equals("down") || direction.equals("right"), level = direction.equals("left") || direction.equals("right");
        int pages = Math.max(1, Math.round(Math.abs(amount) / 5f));
        Rect r = new Rect(0, height / 8, width, height * 7 / 8);
        if (part != null) {
            Rect p = new Rect();
            part.getBoundsInScreen(p);
            if (p.intersect(0, height / 20, width, height * 19 / 20) && p.height() > 60 && p.width() > 60) r = p;
        }
        for (int n = 0; n < Math.min(pages, 10); n++) {
            if (!mayTouch) {
                if (part == null || !Screen.move(part, direction))
                    return new JSONObject().put("end", true);
                SystemClock.sleep(250);
                continue;
            }
            float share = Math.min(1f, Math.abs(amount) / 5f) * .36f;
            int cx = level ? r.centerX() : Math.max(r.left + 8, Math.min(x, r.right - 8)), cy = level ? Math.max(r.top + 8, Math.min(y, r.bottom - 8)) : r.centerY();
            int dx = level ? Math.round(r.width() * share) * (on ? -1 : 1) : 0, dy = level ? 0 : Math.round(r.height() * share) * (on ? -1 : 1);
            swipe(cx - dx, cy - dy, cx + dx, cy + dy, 260, 0);
        }
        return new JSONObject().put("found", part != null);
    }

    // ---- writing ----
    static AccessibilityNodeInfo field() {
        return Screen.cursor(windows(), active());
    }

    static JSONObject focus() throws Exception {
        AccessibilityNodeInfo f = field();
        if (f == null) return new JSONObject();
        return new JSONObject().put("name", Screen.name(f, "Input")).put("value", Screen.value(f, "Input")).put("secret", f.isPassword() || (f.getInputType() & 0xf) == 2 && (f.getInputType() & 0xff0) == 16);
    }

    static JSONObject type(String text) throws Exception {
        AccessibilityNodeInfo f = field();
        if (f == null) throw new IllegalStateException("Nothing was typed: no field has the cursor. Click on the field first.");
        if (f.isPassword()) throw new IllegalStateException("Nothing was typed: this field is for a password.");
        String old = Screen.value(f, "Input");
        if (Screen.write(f, text)) {
            for (int k = 0; k < 8; k++) {       // did it really arrive?
                f.refresh();
                String now = Screen.words(f.getText());
                if (!now.equals(old) || text.trim().isEmpty()) return new JSONObject().put("value", Screen.value(f, "Input"));
                SystemClock.sleep(40);
            }
        }
        KeyEvent[] keys = mayTouch ? KeyCharacterMap.load(KeyCharacterMap.VIRTUAL_KEYBOARD).getEvents(text.toCharArray()) : null;
        if (keys == null) throw new IllegalStateException("This field does not take the text.");
        for (KeyEvent k : keys) ui.injectInputEvent(onto(k), true);
        return new JSONObject().put("value", Screen.value(f, "Input"));
    }

    static JSONObject key(String key) throws Exception {
        int global = 0, code = 0;
        switch (key) {
            case "back": case "esc": case "escape": global = AccessibilityService.GLOBAL_ACTION_BACK; break;
            case "home": case "win": global = AccessibilityService.GLOBAL_ACTION_HOME; break;
            case "recents": case "overview": case "alt+tab": global = AccessibilityService.GLOBAL_ACTION_RECENTS; break;
            case "notifications": global = AccessibilityService.GLOBAL_ACTION_NOTIFICATIONS; break;
            case "quick settings": global = AccessibilityService.GLOBAL_ACTION_QUICK_SETTINGS; break;
            case "lock": global = 8; break;     // GLOBAL_ACTION_LOCK_SCREEN, since Android 9
            case "screenshot": global = 9; break;
            case "volume up": code = KeyEvent.KEYCODE_VOLUME_UP; break;
            case "volume down": code = KeyEvent.KEYCODE_VOLUME_DOWN; break;
            case "play": case "pause": code = KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE; break;
            case "answer call": code = KeyEvent.KEYCODE_CALL; break;
            case "hang up": code = KeyEvent.KEYCODE_ENDCALL; break;
            case "next": code = KeyEvent.KEYCODE_MEDIA_NEXT; break;
            case "previous": code = KeyEvent.KEYCODE_MEDIA_PREVIOUS; break;
            case "wake": code = KeyEvent.KEYCODE_WAKEUP; break;
            case "tab": code = KeyEvent.KEYCODE_TAB; break;
            case "up": code = KeyEvent.KEYCODE_DPAD_UP; break;
            case "down": code = KeyEvent.KEYCODE_DPAD_DOWN; break;
            case "left": code = KeyEvent.KEYCODE_DPAD_LEFT; break;
            case "right": code = KeyEvent.KEYCODE_DPAD_RIGHT; break;
            case "enter": {
                AccessibilityNodeInfo f = field();
                if (f != null && Build.VERSION.SDK_INT >= 30 && f.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.getId())) return new JSONObject();
                code = KeyEvent.KEYCODE_ENTER;
                break;
            }
            case "ctrl+a": case "backspace": case "delete": {
                AccessibilityNodeInfo f = field();
                if (f == null) throw new IllegalStateException("No field has the cursor.");
                String t = f.isShowingHintText() || f.getText() == null ? "" : f.getText().toString();
                if (key.equals("ctrl+a")) {
                    Screen.select(f, 0, t.length());
                    return new JSONObject();
                }
                int a = f.getTextSelectionStart(), b = f.getTextSelectionEnd();
                if (t.isEmpty()) return new JSONObject();
                if (a < 0 || b < 0) a = b = t.length();
                if (a == b) Screen.select(f, Math.max(0, a - 1), a);
                Screen.write(f, "");
                return new JSONObject();
            }
            default: throw new IllegalStateException("The key " + key + " is not on a phone. There are: back, home, recents, notifications, quick settings, enter, backspace, ctrl+a, volume up, volume down, play, next, previous, answer call, hang up, lock.");
        }
        if (display != 0 && global != 0) {      // those would act on the screen of the user
            if (global != AccessibilityService.GLOBAL_ACTION_BACK) throw new IllegalStateException("On the second screen there is only: back, enter, backspace, ctrl+a. Use open_app to go somewhere else.");
            global = 0;
            code = KeyEvent.KEYCODE_BACK;
        }
        if (global != 0) {
            if (!ui.performGlobalAction(global)) throw new IllegalStateException("The phone did not do it.");
            return new JSONObject();
        }
        long t = SystemClock.uptimeMillis();
        for (int act : new int[]{KeyEvent.ACTION_DOWN, KeyEvent.ACTION_UP}) {
            KeyEvent k = new KeyEvent(t, SystemClock.uptimeMillis(), act, code, 0, 0, KeyCharacterMap.VIRTUAL_KEYBOARD, 0, 0, InputDevice.SOURCE_KEYBOARD);
            if (!mayTouch || !ui.injectInputEvent(onto(k), true)) throw new IllegalStateException(BLOCKED);
        }
        return new JSONObject();
    }

    // ---- the phone itself ----
    static JSONObject apps() throws Exception {
        PackageManager pm = context.getPackageManager();
        JSONArray all = new JSONArray();
        for (ResolveInfo i : pm.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0))
            all.put(new JSONArray().put(String.valueOf(i.loadLabel(pm))).put(i.activityInfo.packageName).put(i.activityInfo.name));
        return new JSONObject().put("apps", all);
    }

    static JSONObject state() throws Exception {
        android.os.PowerManager power = context.getSystemService(android.os.PowerManager.class);
        android.app.KeyguardManager lock = context.getSystemService(android.app.KeyguardManager.class);
        android.os.BatteryManager b = context.getSystemService(android.os.BatteryManager.class);
        return new JSONObject().put("on", power.isInteractive()).put("locked", lock.isKeyguardLocked()).put("battery", b.getIntProperty(android.os.BatteryManager.BATTERY_PROPERTY_CAPACITY));
    }
}
