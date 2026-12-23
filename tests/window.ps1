# A small ordinary Windows app for test_behind.py. It opens without becoming the active window, and writes what happens to a file.
param($state)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type -ReferencedAssemblies System.Windows.Forms 'public class Quiet : System.Windows.Forms.Form { protected override bool ShowWithoutActivation { get { return true; } } }'
Add-Type -Namespace Native -Name W -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int w, int t, uint f);'
$f = New-Object Quiet; $f.Text = 'Jarvis test window'; $f.Width = 700; $f.Height = 420; $f.StartPosition = 'Manual'; $f.Left = 60; $f.Top = 60
$n = New-Object System.Windows.Forms.TextBox; $n.AccessibleName = 'Name'; $n.SetBounds(20, 20, 300, 24)
$b = New-Object System.Windows.Forms.Button; $b.Text = 'Save'; $b.SetBounds(20, 60, 100, 30)
$m = New-Object System.Windows.Forms.Button; $m.Text = 'Delete'; $m.SetBounds(140, 60, 100, 30)
$c = New-Object System.Windows.Forms.CheckBox; $c.Text = 'Weekly report'; $c.SetBounds(20, 100, 200, 24)
$l = New-Object System.Windows.Forms.Label; $l.Text = 'nothing yet'; $l.SetBounds(20, 140, 500, 24)
$b.Add_Click({ $l.Text = "saved: $($n.Text) / $($c.Checked)"; Set-Content $state $l.Text })
$m.Add_Click({ if ([System.Windows.Forms.MessageBox]::Show($f, 'Delete it? This cannot be undone.', 'Sure?', 'YesNo') -eq 'Yes') { $l.Text = 'deleted'; Set-Content $state 'deleted' } })
$f.Controls.AddRange(@($n, $b, $m, $c, $l))
$f.Add_Shown({ [void][Native.W]::SetWindowPos($f.Handle, [IntPtr]1, 0, 0, 0, 0, 0x13) })
$t = New-Object System.Windows.Forms.Timer; $t.Interval = 60000; $t.Add_Tick({ $f.Close() }); $t.Start()
[void][System.Windows.Forms.Application]::Run($f)
