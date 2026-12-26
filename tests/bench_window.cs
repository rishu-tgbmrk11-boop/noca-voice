// The window for tests/bench.py: two fields, a tick box and two buttons. It writes what is in it to a file whenever something changes.
// bench.py makes a program of it with the compiler that is part of Windows, because Jarvis never clicks in a window of PowerShell or Python.
using System; using System.Drawing; using System.IO; using System.Text; using System.Windows.Forms;

static class Bench {
    static string Safe(string s) { return s.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("\r", "").Replace("\n", "\\n").Replace("\t", "\\t"); }

    [STAThread] static void Main(string[] a) {
        int saved = 0;
        var f = new Form { Text = "Jarvis bench window", Width = 760, Height = 420, StartPosition = FormStartPosition.CenterScreen, Font = new Font("Segoe UI", 12) };
        var l1 = new Label { Text = "Name", Bounds = new Rectangle(20, 24, 90, 28) }; var n = new TextBox { AccessibleName = "Name", Bounds = new Rectangle(120, 20, 400, 32) };
        var l2 = new Label { Text = "City", Bounds = new Rectangle(20, 74, 90, 28) }; var c = new TextBox { AccessibleName = "City", Bounds = new Rectangle(120, 70, 400, 32) };
        var w = new CheckBox { Text = "Weekly report", Bounds = new Rectangle(120, 120, 260, 32) };
        var s = new Button { Text = "Save", Bounds = new Rectangle(120, 170, 140, 44) }; var e = new Button { Text = "Clear", Bounds = new Rectangle(280, 170, 140, 44) };
        var r = new Label { Text = "nothing yet", Bounds = new Rectangle(120, 240, 560, 32) };
        Action tell = () => File.WriteAllText(a[0], "{\"name\":\"" + Safe(n.Text) + "\",\"city\":\"" + Safe(c.Text) + "\",\"weekly\":" + (w.Checked ? "true" : "false") + ",\"saved\":" + saved + "}", new UTF8Encoding(false));
        n.TextChanged += delegate { tell(); }; c.TextChanged += delegate { tell(); }; w.CheckedChanged += delegate { tell(); };
        s.Click += delegate { saved++; r.Text = "Saved " + saved + " times"; tell(); };
        e.Click += delegate { n.Text = ""; c.Text = ""; w.Checked = false; };
        f.Controls.AddRange(new Control[] { l1, n, l2, c, w, s, e, r });
        f.Shown += delegate { f.Activate(); tell(); };
        var t = new Timer { Interval = 120000 }; t.Tick += delegate { f.Close(); }; t.Start();
        Application.Run(f);
    }
}
