// Native file drag for hosts that cannot accept browser URLs.
using System;
using System.IO;
using System.Drawing;
using System.Windows.Forms;
using System.Runtime.InteropServices;
using Com = System.Runtime.InteropServices.ComTypes;
using System.Text;

class DragVocal : Form
{
    readonly DataObject transfer;
    readonly Label grip = new Label();
    Point origin;

    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    static extern uint DragQueryFile(IntPtr data, uint index, StringBuilder name, uint capacity);
    [DllImport("ole32.dll")]
    static extern void ReleaseStgMedium(ref Com.STGMEDIUM medium);

    // Ask Windows to read the same CF_HDROP a DAW receives. No clipboard access.
    static bool CheckDrop(DataObject obj, string path)
    {
        Com.FORMATETC fmt = new Com.FORMATETC {
            cfFormat = 15, dwAspect = Com.DVASPECT.DVASPECT_CONTENT,
            lindex = -1, tymed = Com.TYMED.TYMED_HGLOBAL };
        Com.STGMEDIUM data;
        ((Com.IDataObject)obj).GetData(ref fmt, out data);
        try {
            StringBuilder name = new StringBuilder(32768);
            return DragQueryFile(data.unionmember, 0, name, 32768) > 0 && name.ToString() == path;
        } finally { ReleaseStgMedium(ref data); }
    }

    [STAThread]
    static int Main(string[] args)
    {
        try {
#if DRAG_TEST
            if (args.Length == 0) {
                string exports = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "..", "..", "output", "formant", "beat-sync");
                args = Directory.GetFiles(Path.GetFullPath(exports), "Formant_*.wav");
            }
#endif
            if (args.Length == 0) return 2;
            string file = Path.GetFullPath(args[0]);
            if (!File.Exists(file) || Path.GetExtension(file).ToLowerInvariant() != ".wav") return 2;
            var obj = new DataObject();
            obj.SetData(DataFormats.FileDrop, true, new string[] {file});
            if (args.Length == 2 && args[1] == "--check")
                return CheckDrop(obj, file) ? 0 : 3;
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new DragVocal(file, obj));
            return 0;
        } catch { return 1; }
    }

    DragVocal(string file, DataObject obj)
    {
        transfer = obj;
        Text = "Formant    /    Beat Sync";
        AutoScaleMode = AutoScaleMode.Dpi;
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = MinimizeBox = ShowIcon = false;
        StartPosition = FormStartPosition.CenterScreen;
        TopMost = true;
        ShowInTaskbar = true;
        ClientSize = new Size(396,148);
        BackColor = Color.FromArgb(21,30,49);
        ForeColor = Color.White;
        Font = new Font("Segoe UI",10);
        KeyPreview = true;
        KeyDown += delegate(object s, KeyEventArgs e) { if (e.KeyCode == Keys.Escape) Close(); };
        string name = Path.GetFileNameWithoutExtension(file);
        int pos = name.LastIndexOf('_');
        string title = (pos < 0 ? name : name.Substring(0,pos)).Replace("Formant_", "").Replace("_","   /   ");
        var info = new Label { Text = title, AutoEllipsis = true, Bounds = new Rectangle(16,9,364,26),
            TextAlign = ContentAlignment.MiddleCenter };
        Controls.Add(info);
        grip.Text = "Drag WAV onto a Live audio track";
        grip.Bounds = new Rectangle(16,42,364,62);
        grip.TextAlign = ContentAlignment.MiddleCenter;
        grip.Font = new Font("Segoe UI",12, FontStyle.Bold);
        grip.BackColor = Color.FromArgb(49,90,244);
        grip.Cursor = Cursors.Hand;
        grip.MouseDown += delegate(object sender, MouseEventArgs e) {
            if (e.Button == MouseButtons.Left) { origin = e.Location; grip.Capture = true; }
        };
        grip.MouseMove += BeginFileDrag;
        Controls.Add(grip);
        Controls.Add(new Label {Text = "Move this window by its title bar. Esc closes it.",
            ForeColor = Color.FromArgb(198,208,230), TextAlign = ContentAlignment.MiddleCenter,
            Bounds = new Rectangle(12,108,372,33)});
#if DRAG_TEST
        ClientSize = new Size(396,240);
        var target = new Label { Text = "Test drop here", AllowDrop = true, BackColor = Color.DarkSlateGray,
            TextAlign = ContentAlignment.MiddleCenter, Bounds = new Rectangle(16,155,364,66) };
        target.DragEnter += delegate(object s, DragEventArgs e) {
            if (e.Data.GetDataPresent(DataFormats.FileDrop)) e.Effect = DragDropEffects.Copy;
        };
        target.DragDrop += delegate(object s, DragEventArgs e) {
            var files = (string[])e.Data.GetData(DataFormats.FileDrop);
            target.Text = files.Length == 1 && files[0] == file ? "WAV received" : "Invalid file";
            e.Effect = DragDropEffects.None;
        };
        Controls.Add(target);
#endif
    }

    void BeginFileDrag(object sender, MouseEventArgs e)
    {
        if (e.Button != MouseButtons.Left || !grip.Capture ||
            (Math.Abs(e.X-origin.X)<4 && Math.Abs(e.Y-origin.Y)<4)) return;
        grip.Capture = false;
        if (grip.DoDragDrop(transfer, DragDropEffects.Copy) == DragDropEffects.Copy)
            Close();
    }
}
