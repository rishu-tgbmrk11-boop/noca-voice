# The window for tests/bench.py: two fields, a tick box and two buttons. It writes what is in it to a file whenever something changes.
param($state)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$f = New-Object System.Windows.Forms.Form; $f.Text = 'Jarvis bench window'; $f.Width = 760; $f.Height = 420; $f.StartPosition = 'CenterScreen'; $f.Font = New-Object System.Drawing.Font('Segoe UI', 12)
$l1 = New-Object System.Windows.Forms.Label; $l1.Text = 'Name'; $l1.SetBounds(20, 24, 90, 28)
$n = New-Object System.Windows.Forms.TextBox; $n.AccessibleName = 'Name'; $n.SetBounds(120, 20, 400, 32)
$l2 = New-Object System.Windows.Forms.Label; $l2.Text = 'City'; $l2.SetBounds(20, 74, 90, 28)
$c = New-Object System.Windows.Forms.TextBox; $c.AccessibleName = 'City'; $c.SetBounds(120, 70, 400, 32)
$w = New-Object System.Windows.Forms.CheckBox; $w.Text = 'Weekly report'; $w.SetBounds(120, 120, 260, 32)
$s = New-Object System.Windows.Forms.Button; $s.Text = 'Save'; $s.SetBounds(120, 170, 140, 44)
$e = New-Object System.Windows.Forms.Button; $e.Text = 'Clear'; $e.SetBounds(280, 170, 140, 44)
$r = New-Object System.Windows.Forms.Label; $r.Text = 'nothing yet'; $r.SetBounds(120, 240, 560, 32)
$script:saved = 0
$tell = { Set-Content -Encoding utf8 $state (@{ name = $n.Text; city = $c.Text; weekly = $w.Checked; saved = $script:saved } | ConvertTo-Json -Compress) }
$n.Add_TextChanged($tell); $c.Add_TextChanged($tell); $w.Add_CheckedChanged($tell)
$s.Add_Click({ $script:saved++; $r.Text = "Saved $($script:saved) times"; & $tell }); $e.Add_Click({ $n.Text = ''; $c.Text = ''; $w.Checked = $false })
$f.Controls.AddRange(@($l1, $n, $l2, $c, $w, $s, $e, $r)); $f.Add_Shown({ $f.Activate(); & $tell })
$t = New-Object System.Windows.Forms.Timer; $t.Interval = 120000; $t.Add_Tick({ $f.Close() }); $t.Start()
[void][System.Windows.Forms.Application]::Run($f)
