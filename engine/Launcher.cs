using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("印页")]
[assembly: AssemblyProduct("印页 · 本地 PDF 排版翻译")]
[assembly: AssemblyDescription("启动本机印页工作台")]
[assembly: AssemblyVersion("1.0.0.0")]
class YinYe {
    [STAThread]
    static int Main(string[] args) {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string service = Path.Combine(root, @"engine\server.py");
        string python = null;
        string optional = "";
        // A diagnostic run can start a local process without opening the browser.
        if (args.Length >= 1 && args[0] == "--headless") {
            optional = " --headless";
            int port;
            if (args.Length == 3 && args[1]=="--port" && Int32.TryParse(args[2],out port)
                    && port>1024 && port<65521) optional += " --port " + port;
        }
        try {
            string local = Path.Combine(root, @"runtime\python-path.txt");
            foreach (string exe in new string[]{
                Path.Combine(root, @".venv\Scripts\python.exe"),
                Path.Combine(root, @"runtime\python\python.exe"),
                File.Exists(local) ? File.ReadAllText(local).Trim() : ""}) {
                if (File.Exists(exe)) {python = exe; break;}
            }
            if (!File.Exists(service)) throw new FileNotFoundException("请将印页与 engine、web、runtime、models 文件夹放在同一目录中。");
            if (python==null) throw new FileNotFoundException("没有找到 Python 环境。请按 README.md 创建 .venv 或在 runtime\\python-path.txt 填写解释器路径。");
            var info = new ProcessStartInfo(python, "-X utf8 -B -u \""+service+"\""+optional);
            info.CreateNoWindow=true;
            info.WindowStyle=ProcessWindowStyle.Hidden;
            info.UseShellExecute=false;
            info.WorkingDirectory=root;
            info.EnvironmentVariables["PYTHONNOUSERSITE"]="1";
            info.EnvironmentVariables["PYTHONUTF8"]="1";
            using (var proc=Process.Start(info)) {
                if (proc==null) throw new ApplicationException("本地服务没有启动。");
                if (proc.WaitForExit(4800) && proc.ExitCode!=0)
                    throw new ApplicationException("本机服务启动失败。请检查原 Python 环境与第三方组件是否可用，详情见 data 文件夹中的启动记录。");
            }
            return 0;
        } catch (Exception e) {
            if (optional=="") MessageBox.Show(e.Message,"印页",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            else {
                Directory.CreateDirectory(Path.Combine(root,"data"));
                File.WriteAllText(Path.Combine(root,@"data\launcher.log"),e.ToString());
            }
            return 1;
        }
    }
}
