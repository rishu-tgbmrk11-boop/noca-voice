package noca;

import android.graphics.Rect;
import android.os.Build;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.util.ArrayList;
import java.util.List;

/**
 * What is on the phone's screen, in words: every button, field and text with its place.
 * Used by the app and by the helper that the laptop version starts on the phone (hand/Hand.java).
 */
public final class Screen {
    public static final class Item {
        public String kind, name, value;
        public boolean secret;
        public final Rect box = new Rect();
        public AccessibilityNodeInfo node;
    }

    private static final int MOST = 400, DEEP = 60;
    public final List<Item> items = new ArrayList<>();
    public String app = "", title = "";         // the package in front, and what its window calls itself
    public boolean keyboard, asksPermission;
    private int seen;

    /** windows: all that are on the screen, in any order. */
    public static Screen read(List<AccessibilityWindowInfo> windows, AccessibilityNodeInfo active, int width, int height, String own) {
        Screen s = new Screen();
        List<AccessibilityWindowInfo> sorted = new ArrayList<>(windows);
        sorted.sort((a, b) -> b.getLayer() - a.getLayer());         // the one on top first
        Rect r = new Rect(), screen = new Rect(0, 0, width, height), keys = new Rect();
        for (AccessibilityWindowInfo w : sorted) {
            w.getBoundsInScreen(r);
            int type = w.getType();
            if (type == AccessibilityWindowInfo.TYPE_INPUT_METHOD) {     // the letters of the keyboard say nothing
                s.keyboard = true;
                keys.set(r);
                continue;
            }
            if (type == AccessibilityWindowInfo.TYPE_SYSTEM && r.height() < height / 6) continue;    // clock, battery, back button
            if (type == AccessibilityWindowInfo.TYPE_ACCESSIBILITY_OVERLAY && own.isEmpty()) {      // the laptop also sees the floating button of our app
                s.walk(w.getRoot(), screen, null, 0);
                continue;
            }
            if (type != AccessibilityWindowInfo.TYPE_APPLICATION && type != AccessibilityWindowInfo.TYPE_SYSTEM && type != AccessibilityWindowInfo.TYPE_SPLIT_SCREEN_DIVIDER) continue;
            AccessibilityNodeInfo root = w.getRoot();
            if (root == null || own.contentEquals(root.getPackageName() == null ? "" : root.getPackageName())) continue;
            boolean first = s.app.isEmpty();
            if (first) {
                s.app = String.valueOf(root.getPackageName());
                s.title = w.getTitle() == null ? "" : w.getTitle().toString();
            }
            s.walk(root, screen, null, 0);
            if (r.width() >= width * .98 && r.height() >= height * .85) break;      // it covers everything below it
        }
        if (s.app.isEmpty() && active != null) {        // some phones do not tell about their windows
            s.app = String.valueOf(active.getPackageName());
            s.walk(active, screen, null, 0);
        }
        s.asksPermission = s.app.contains("permissioncontroller") || s.app.contains("packageinstaller");
        if (!keys.isEmpty()) s.items.removeIf(i -> keys.contains(i.box.centerX(), i.box.centerY()));    // hidden under the keyboard
        return s;
    }

    /** Two screens with the same signature look the same to the AI. */
    public String signature() {
        StringBuilder s = new StringBuilder(app).append(title).append(keyboard);
        for (Item i : items) s.append('|').append(i.kind).append(i.name).append('=').append(i.value).append(i.box.top);
        return s.toString();
    }

    private void walk(AccessibilityNodeInfo n, Rect clip, Item inside, int depth) {
        if (n == null || depth > DEEP || items.size() >= MOST || ++seen > 4000) return;
        Rect box = new Rect();
        n.getBoundsInScreen(box);
        boolean shown = n.isVisibleToUser() && box.intersect(clip) && box.width() > 1 && box.height() > 1;
        Item within = inside;
        if (shown) {
            String kind = kind(n), text = words(n.getText()), says = words(n.getContentDescription());
            if (kind.equals("Input")) {
                add(n, kind, box);
                return;
            }
            if (n.isClickable() || n.isCheckable() || kind.equals("Button") || kind.equals("Slider")) {
                boolean unnamed = text.isEmpty() && says.isEmpty();
                if (n.isCheckable() && unnamed && inside != null && inside.value.equals(n.isChecked() ? "on" : "off")) return;     // the switch of a line that is a switch itself
                Item i = add(n, kind, box);
                if (n.isCheckable() && unnamed && inside != null) i.name = "Switch of " + inside.name;      // pressing the line opens it, pressing this switches it
                within = i;
                AccessibilityNodeInfo tick = n.isCheckable() ? null : tick(n, 0);
                if (tick != null) {             // a line with a switch in it: pressing the line turns the switch
                    i.kind = "Checkbox";
                    i.value = tick.isChecked() ? "on" : "off";
                }
            } else if (inside == null && !(text.isEmpty() && says.isEmpty())) {
                Item i = add(n, text.isEmpty() ? "Image" : Build.VERSION.SDK_INT >= 28 && n.isHeading() ? "Heading" : "Text", box);
                i.name = cut(text.isEmpty() ? says : text, 600);
            }
        }
        if (!shown && box.isEmpty() && n.getChildCount() == 0) return;
        for (int c = 0; c < n.getChildCount(); c++) walk(n.getChild(c), clip, within, depth + 1);
    }

    private Item add(AccessibilityNodeInfo n, String kind, Rect box) {
        Item i = new Item();
        i.node = n;
        i.kind = kind;
        i.box.set(box);
        i.secret = n.isPassword();
        i.name = name(n, kind);
        i.value = value(n, kind);
        items.add(i);
        return i;
    }

    static String kind(AccessibilityNodeInfo n) {
        String c = n.getClassName() == null ? "" : n.getClassName().toString();
        if (n.isEditable() || c.endsWith("EditText")) return "Input";
        if (c.endsWith("RadioButton")) return "Option";
        if (n.isCheckable() || c.endsWith("Switch") || c.endsWith("CheckBox")) return "Checkbox";
        if (c.endsWith("Spinner")) return "Dropdown";
        if (c.endsWith("SeekBar")) return "Slider";
        if (c.endsWith("Button")) return "Button";
        if (n.isClickable() && n.getCollectionItemInfo() != null && n.isSelected()) return "Tab";
        return !n.isClickable() ? "" : several(n) ? "Item" : "Button";
    }

    private static boolean several(AccessibilityNodeInfo n) {
        List<String> out = new ArrayList<>();
        gather(n, out, 0);
        return out.size() > 1;
    }

    /** The name somebody would use for it: what it says, what is written in it, or at least what its maker called it. */
    static String name(AccessibilityNodeInfo n, String kind) {
        if (kind.equals("Input")) {
            String hint = words(n.getHintText()), says = words(n.getContentDescription());
            AccessibilityNodeInfo label = n.getLabeledBy();
            if (hint.isEmpty() && label != null) hint = words(label.getText());
            if (hint.isEmpty() && n.isShowingHintText()) hint = words(n.getText());
            return cut(!hint.isEmpty() ? hint : !says.isEmpty() ? says : id(n), 120);
        }
        String own = words(n.getContentDescription());
        if (own.isEmpty()) own = words(n.getText());
        if (own.isEmpty()) {
            List<String> parts = new ArrayList<>();
            gather(n, parts, 0);
            own = String.join(", ", parts);
        }
        return cut(own.isEmpty() ? id(n) : own, 200);
    }

    static String value(AccessibilityNodeInfo n, String kind) {
        if (kind.equals("Input")) return n.isShowingHintText() || words(n.getText()).isEmpty() ? "" : n.isPassword() ? "(hidden)" : cut(words(n.getText()), 600);
        if (n.isCheckable()) return n.isChecked() ? "on" : "off";
        if (kind.equals("Slider") && n.getRangeInfo() != null) return String.valueOf(Math.round(n.getRangeInfo().getCurrent() * 100) / 100f);
        if (n.isSelected()) return "selected";
        if (!n.isEnabled()) return "disabled";
        return "";
    }

    private static void gather(AccessibilityNodeInfo n, List<String> out, int depth) {
        for (int c = 0; c < n.getChildCount() && out.size() < 6 && depth < 12; c++) {
            AccessibilityNodeInfo k = n.getChild(c);
            if (k == null || !k.isVisibleToUser()) continue;
            String t = words(k.getText());
            if (t.isEmpty()) t = words(k.getContentDescription());
            if (!t.isEmpty() && !k.isEditable()) out.add(cut(t, 100));
            else if (!k.isClickable()) gather(k, out, depth + 1);
        }
    }

    private static AccessibilityNodeInfo tick(AccessibilityNodeInfo n, int depth) {
        for (int c = 0; c < n.getChildCount() && depth < 5; c++) {
            AccessibilityNodeInfo k = n.getChild(c);
            if (k == null) continue;
            if (k.isCheckable() && !k.isClickable()) return k;
            if (!k.isClickable()) {
                AccessibilityNodeInfo t = tick(k, depth + 1);
                if (t != null) return t;
            }
        }
        return null;
    }

    /** "com.whatsapp:id/btn_send" is "send": for icons that nobody gave a name. */
    static String id(AccessibilityNodeInfo n) {
        String s = n.getViewIdResourceName();
        if (s == null) return "";
        s = s.substring(s.lastIndexOf('/') + 1).replaceAll("([a-z])([A-Z])", "$1 $2").replaceAll("[_.\\-]+", " ").toLowerCase(java.util.Locale.ROOT);
        return s.replaceAll("\\b(btn|button|iv|img|image|ic|icon|view|layout|container|wrapper|fab|action|bar|root|id|tv|ll|rl|fl|\\d+)\\b", " ").trim().replaceAll(" +", " ");
    }

    static String words(CharSequence s) {
        return s == null ? "" : s.toString().replaceAll("[\\u200b-\\u200f\\u202a-\\u202e\\u2060-\\u2069\\ufffc]", "").replaceAll("\\s+", " ").trim();
    }

    static String cut(String s, int most) {
        return s.length() <= most ? s : s.substring(0, most) + "...";
    }

    /** Everything a finger at this place could press: things may lie on top of each other. The smallest comes first. */
    public List<Item> at(int x, int y) {
        List<Item> all = new ArrayList<>();
        for (Item i : items) if (i.box.contains(x, y) && !i.kind.equals("Text") && !i.kind.equals("Heading") && !i.kind.equals("Image")) all.add(i);
        all.sort((a, b) -> Long.compare(area(a), area(b)));
        if (!all.isEmpty()) {
            long most = 2 * area(all.get(0));
            all.removeIf(i -> area(i) > most);
        }
        return all;
    }

    private static long area(Item i) {
        return (long) i.box.width() * i.box.height();
    }

    /** The field that has the cursor, in any window. */
    public static AccessibilityNodeInfo cursor(List<AccessibilityWindowInfo> windows, AccessibilityNodeInfo active) {
        for (AccessibilityWindowInfo w : windows) {
            AccessibilityNodeInfo root = w.getType() == AccessibilityWindowInfo.TYPE_INPUT_METHOD ? null : w.getRoot();
            AccessibilityNodeInfo f = root == null ? null : root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
            if (f != null && f.isEditable()) return f;
        }
        AccessibilityNodeInfo f = active == null ? null : active.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        return f != null && f.isEditable() ? f : null;
    }

    /** The smallest part around x,y that can be scrolled. */
    public static AccessibilityNodeInfo scrollable(AccessibilityNodeInfo n, int x, int y, int depth) {
        if (n == null || depth > DEEP) return null;
        Rect r = new Rect();
        n.getBoundsInScreen(r);
        if (!r.contains(x, y)) return null;
        for (int c = n.getChildCount() - 1; c >= 0; c--) {
            AccessibilityNodeInfo best = scrollable(n.getChild(c), x, y, depth + 1);
            if (best != null) return best;
        }
        return n.isScrollable() ? n : null;
    }

    /** Scroll without touching: this part, or else the one around it. False if none of them moves. */
    public static boolean move(AccessibilityNodeInfo part, String direction) {
        AccessibilityNodeInfo.AccessibilityAction same = direction.equals("down") ? AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_DOWN : direction.equals("up") ? AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_UP
                : direction.equals("left") ? AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_LEFT : AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_RIGHT;
        boolean on = direction.equals("down") || direction.equals("right"), level = direction.equals("left") || direction.equals("right");
        AccessibilityNodeInfo.AccessibilityAction page = on ? AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_FORWARD : AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_BACKWARD;
        Rect r = new Rect();
        for (int up = 0; part != null && up < 25; up++, part = part.getParent()) {
            if (!part.isScrollable()) continue;
            List<AccessibilityNodeInfo.AccessibilityAction> can = part.getActionList();
            part.getBoundsInScreen(r);
            boolean sideways = r.width() > 3 * r.height();          // a row of pictures does not go down
            if (can.contains(same) ? part.performAction(same.getId()) : can.contains(page) && level == sideways && part.performAction(page.getId())) return true;
        }
        return false;
    }

    /** Put text where the cursor is, in any language. False if the field does not take it. */
    public static boolean write(AccessibilityNodeInfo field, String text) {
        field.refresh();
        String old = field.isShowingHintText() || field.getText() == null ? "" : field.getText().toString();
        int a = field.getTextSelectionStart(), b = field.getTextSelectionEnd();
        if (field.isPassword() || a < 0 || b < 0 || a > old.length() || b > old.length()) a = b = old.length();
        String all = old.substring(0, Math.min(a, b)) + text + old.substring(Math.max(a, b));
        android.os.Bundle with = new android.os.Bundle();
        with.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, all);
        if (!field.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, with)) return false;
        select(field, Math.min(a, b) + text.length(), Math.min(a, b) + text.length());
        return true;
    }

    public static boolean select(AccessibilityNodeInfo field, int from, int to) {
        android.os.Bundle with = new android.os.Bundle();
        with.putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_START_INT, from);
        with.putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_END_INT, to);
        return field.performAction(AccessibilityNodeInfo.ACTION_SET_SELECTION, with);
    }

    /** Press it without touching the screen: the thing itself, or what it lies in. */
    public static boolean press(AccessibilityNodeInfo n, boolean longer) {
        int act = longer ? AccessibilityNodeInfo.ACTION_LONG_CLICK : AccessibilityNodeInfo.ACTION_CLICK;
        for (int up = 0; n != null && up < 6; up++, n = n.getParent())
            if (longer ? n.isLongClickable() : n.isClickable()) return n.performAction(act);
        return false;
    }
}
