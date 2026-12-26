# -*- coding: utf-8 -*-
"""
微信多开启动器（纯管理器版）
左侧栏切换微信账号实例，右侧显示账号信息卡片；点击按钮把对应微信独立窗口
前置 / 平铺到半屏 / 关闭。微信始终以独立进程、独立窗口运行，本工具不嵌入、
不注入、不 Hook、不 Patch 主程序、不读取微信内存。

合规说明：仅供本人本地使用，不对外分发、不上架、不售卖；多开存在风控风险，自负。
依赖：pywin32（pip install pywin32）；运行需带完整 tkinter/tcl 的 Python 解释器。

关于“内嵌微信界面”：微信 4.x 为 Chromium 自绘窗口，经实测外部 SetParent 挂靠后
客户区内容无法渲染，故本版不做窗口嵌入，只做独立窗口的前置与平铺联动。
"""

import os
import re
import sys
import json
import subprocess
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

try:
    import win32gui
    import win32con
    import win32process
    import win32api
    HAS_WIN32 = True
except ImportError:
    HAS_WIN32 = False

try:
    import winreg
    HAS_WINREG = True
except ImportError:
    HAS_WINREG = False

AUTOSTART_REGKEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_NAME = "WeChatMultiLauncher"


# ---------------- 后端：路径 / 进程 ----------------

def candidate_dirs():
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    lad = os.environ.get("LocalAppData", "")
    return [
        os.path.join(pf, "Tencent", "Weixin"),
        os.path.join(pf86, "Tencent", "Weixin"),
        os.path.join(lad, "Tencent", "Weixin"),
        os.path.join(pf, "Tencent", "WeChat"),
        os.path.join(pf86, "Tencent", "WeChat"),
        os.path.join(lad, "Tencent", "WeChat"),
    ]


def find_wechat():
    for d in candidate_dirs():
        for exe in ("Weixin.exe", "WeChat.exe"):
            p = os.path.join(d, exe)
            if os.path.exists(p):
                return p
    for d in candidate_dirs():
        if os.path.isdir(d):
            try:
                for sub in os.listdir(d):
                    sd = os.path.join(d, sub)
                    if os.path.isdir(sd):
                        for exe in ("Weixin.exe", "WeChat.exe"):
                            p = os.path.join(sd, exe)
                            if os.path.exists(p):
                                return p
            except OSError:
                pass
    return ""


def _ps_get_instances():
    ps = (
        "Get-CimInstance Win32_Process -Filter "
        "\"Name='Weixin.exe' OR Name='WeChat.exe'\" | "
        "Select-Object ProcessId,CommandLine,CreationDate | ConvertTo-Json -Depth 2"
    )
    out = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10
    ).stdout
    if not out.strip():
        return []
    data = json.loads(out)
    if isinstance(data, dict):
        data = [data]
    return data


def list_main_instances():
    """主进程（不含 --type=）列表：pid / created / cmd。"""
    rows = []
    from datetime import datetime
    for rec in _ps_get_instances():
        cmd = rec.get("CommandLine") or ""
        if "--type=" in cmd:
            continue
        cdate = str(rec.get("CreationDate"))
        cstr = cdate
        try:
            m = re.match(r"/Date\((\d+)(?:[+-]\d+)?\)/", cdate)
            if m:
                cstr = datetime.fromtimestamp(int(m.group(1)) / 1000).strftime("%Y-%m-%d %H:%M:%S")
            else:
                cstr = datetime.strptime(cdate.split(".")[0], "%Y-%m-%d %H:%M:%S").strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            pass
        rows.append({"pid": rec.get("ProcessId"), "created": cstr, "cmd": " ".join(cmd.split())})
    return rows


# ---------------- 后端：账号目录（wxid） ----------------

def _xwechat_files_root():
    ini_dir = os.path.join(os.environ.get("APPDATA", ""), "Tencent", "xwechat", "config")
    if os.path.isdir(ini_dir):
        for f in os.listdir(ini_dir):
            if f.endswith(".ini"):
                try:
                    val = open(os.path.join(ini_dir, f), encoding="utf-8", errors="replace").read().strip()
                    if val and os.path.isdir(val):
                        return os.path.join(val, "xwechat_files")
                except OSError:
                    pass
    return os.path.join(os.environ.get("USERPROFILE", ""), "Documents", "xwechat_files")


def list_known_wxids():
    wxids = set()
    login_dir = os.path.join(os.environ.get("APPDATA", ""), "Tencent", "xwechat", "login")
    if os.path.isdir(login_dir):
        for name in os.listdir(login_dir):
            if name.startswith("wxid_"):
                wxids.add(name)
    files_root = _xwechat_files_root()
    if os.path.isdir(files_root):
        for name in os.listdir(files_root):
            m = re.match(r"(wxid_[0-9a-zA-Z]+)", name)
            if m:
                wxids.add(m.group(1))
    return sorted(wxids)


# ---------------- 后端：窗口 ----------------

def enum_top_windows():
    """{pid: hwnd}；排除托盘/IME 辅助窗，优先主标题窗口。"""
    result = {}
    if not HAS_WIN32:
        return result
    helper_keywords = ("TrayIcon", "IME", "MSCTFIME", "Default IME", "XPlayer")
    main_titles = ("微信", "WeChat", "Weixin")

    def _cb(hwnd, _):
        title = win32gui.GetWindowText(hwnd)
        if any(k in title for k in helper_keywords):
            return True
        _, proc_id = win32process.GetWindowThreadProcessId(hwnd)
        if not proc_id:
            return True
        if proc_id in result:
            if title in main_titles:
                result[proc_id] = hwnd
            return True
        if title in main_titles:
            result[proc_id] = hwnd
        elif title:
            result[proc_id] = hwnd
        return True

    win32gui.EnumWindows(_cb, 0)
    return result


def focus_window(hwnd):
    if not HAS_WIN32 or not hwnd:
        return
    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    win32gui.SetForegroundWindow(hwnd)


def _screen_size():
    w = win32api.GetSystemMetrics(win32con.SM_CXSCREEN) if HAS_WIN32 else 1920
    h = win32api.GetSystemMetrics(win32con.SM_CYSCREEN) if HAS_WIN32 else 1080
    return w, h


def tile_window(hwnd, side):
    """把独立微信窗口摆到主屏半屏。side: left / right / max。"""
    if not HAS_WIN32 or not hwnd:
        return
    sw, sh = _screen_size()
    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    if side == "left":
        win32gui.MoveWindow(hwnd, 0, 0, sw // 2, sh, True)
    elif side == "right":
        win32gui.MoveWindow(hwnd, sw // 2, 0, sw // 2, sh, True)
    else:
        win32gui.MoveWindow(hwnd, 0, 0, sw, sh, True)


# ---------------- 后端：启动 / 关闭 / 自启 ----------------

def launch_instances(exe, count, logger):
    if not exe or not os.path.exists(exe):
        raise RuntimeError("未找到微信程序，请先在上方指定正确路径。")
    for i in range(count):
        subprocess.Popen([exe])
        logger(f"已拉起第 {i + 1}/{count} 个实例")
        if i < count - 1:
            time.sleep(2)


def kill_pid(proc_id):
    subprocess.run(["taskkill", "/PID", str(proc_id), "/T", "/F"], capture_output=True, text=True)


def kill_all():
    for name in ("Weixin.exe", "WeChat.exe"):
        subprocess.run(["taskkill", "/IM", name, "/T", "/F"], capture_output=True, text=True)


def get_autostart():
    if not HAS_WINREG:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REGKEY) as k:
            winreg.QueryValueEx(k, AUTOSTART_NAME)
            return True
    except OSError:
        return False


def set_autostart(enable):
    if not HAS_WINREG:
        raise RuntimeError("当前系统不支持注册表自启。")
    target = f'"{sys.executable}" "{os.path.abspath(__file__)}"' if sys.executable.endswith("python.exe") \
        else f'"{os.path.abspath(__file__)}"'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REGKEY, 0, winreg.KEY_SET_VALUE) as k:
        if enable:
            winreg.SetValueEx(k, AUTOSTART_NAME, 0, winreg.REG_SZ, target)
        else:
            try:
                winreg.DeleteValue(k, AUTOSTART_NAME)
            except OSError:
                pass


# ---------------- GUI ----------------

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("微信多开启动器")
        self.geometry("1080x680")
        self.minsize(900, 560)

        self.instances = []
        self.win_map = {}
        self.known = []
        self.selected_pid = None
        self.path_var = tk.StringVar(value=find_wechat())

        self._build_ui()
        self.refresh()

    def _build_ui(self):
        root = ttk.Frame(self)
        root.pack(fill="both", expand=True, padx=8, pady=8)

        # 左侧栏
        left = ttk.Frame(root, width=280)
        left.pack(side="left", fill="y", padx=(0, 8))
        left.pack_propagate(False)

        ttk.Label(left, text="账号实例", font=("Microsoft YaHei", 11, "bold")).pack(anchor="w")
        cols = ("label", "pid", "status")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", height=18)
        self.tree.heading("label", text="账号 / 实例")
        self.tree.heading("pid", text="PID")
        self.tree.heading("status", text="状态")
        self.tree.column("label", width=160)
        self.tree.column("pid", width=70)
        self.tree.column("status", width=60)
        self.tree.pack(fill="both", expand=True, pady=(6, 6))
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        ttk.Button(left, text="刷新列表", command=self.refresh).pack(fill="x", pady=2)
        ttk.Button(left, text="启动新实例", command=self.on_launch).pack(fill="x", pady=2)
        ttk.Button(left, text="关闭选中", command=self.on_kill_selected).pack(fill="x", pady=2)
        ttk.Button(left, text="关闭全部微信", command=self.on_kill_all).pack(fill="x", pady=2)

        self.autostart_var = tk.BooleanVar(value=get_autostart())
        ttk.Checkbutton(left, text="开机自启", variable=self.autostart_var,
                        command=self.on_autostart).pack(anchor="w", pady=(8, 0))

        # 右侧信息卡片
        right = ttk.Frame(root)
        right.pack(side="left", fill="both", expand=True)

        self.cur_label = tk.StringVar(value="未选择账号")
        ttk.Label(right, textvariable=self.cur_label, font=("Microsoft YaHei", 11, "bold")).pack(anchor="w")

        card = ttk.LabelFrame(right, text="账号信息")
        card.pack(fill="both", expand=True, pady=(6, 6))
        self.info_vars = {k: tk.StringVar(value="—") for k in ("账号", "PID", "状态", "窗口句柄", "启动时间")}
        row = 0
        for k, v in self.info_vars.items():
            ttk.Label(card, text=k).grid(row=row, column=0, sticky="w", padx=12, pady=8)
            ttk.Label(card, textvariable=v).grid(row=row, column=1, sticky="w", padx=12)
            row += 1

        tip = ttk.Label(card, foreground="#888",
                        text="说明：微信以独立窗口运行，本工具只做前置与平铺联动，不嵌入微信界面。")
        tip.grid(row=row, column=0, columnspan=2, sticky="w", padx=12, pady=10)

        bar = ttk.Frame(right)
        bar.pack(fill="x")
        ttk.Button(bar, text="前置窗口", command=self.on_focus).pack(side="left", padx=2)
        ttk.Button(bar, text="放左半屏", command=lambda: self.on_tile("left")).pack(side="left", padx=2)
        ttk.Button(bar, text="放右半屏", command=lambda: self.on_tile("right")).pack(side="left", padx=2)
        ttk.Button(bar, text="最大化", command=lambda: self.on_tile("max")).pack(side="left", padx=2)

        # 日志
        self.log = tk.Text(self, height=7, wrap="word", state="disabled")
        self.log.pack(fill="x", padx=8, pady=(6, 8))

    def log_msg(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def refresh(self):
        try:
            self.instances = list_main_instances()
            self.win_map = enum_top_windows()
            self.known = list_known_wxids()
        except Exception as e:
            self.log_msg(f"[错误] {e}")
            return

        self.tree.delete(*self.tree.get_children())
        for inst in self.instances:
            pid = inst["pid"]
            hwnd = self.win_map.get(pid)
            label = self.known[0] if len(self.known) == 1 else f"实例 {pid}"
            status = "在线" if hwnd else "无窗口"
            self.tree.insert("", "end", values=(label, pid, status), tags=("online",))
        for wx in self.known:
            if not any(self.tree.set(c, "label") == wx for c in self.tree.get_children()):
                self.tree.insert("", "end", values=(wx, "-", "离线"), tags=("offline",))
        self.tree.tag_configure("offline", foreground="#999")
        self.log_msg(f"刷新完成：在线 {len(self.instances)} 个实例，已知账号 {len(self.known)} 个")

    def _selected(self):
        sel = self.tree.selection()
        if not sel:
            return None
        vals = self.tree.item(sel[0], "values")
        pid = int(vals[1]) if vals[1] not in ("-", "") else None
        return {"label": vals[0], "pid": pid}

    def on_select(self, _evt=None):
        sel = self._selected()
        if not sel:
            return
        self.selected_pid = sel["pid"]
        inst = next((i for i in self.instances if i["pid"] == sel["pid"]), None)
        hwnd = self.win_map.get(sel["pid"]) if sel["pid"] else None
        self.cur_label.set(f"当前：{sel['label']}（PID {sel['pid']}）")
        self.info_vars["账号"].set(sel["label"])
        self.info_vars["PID"].set(sel["pid"] if sel["pid"] else "—")
        self.info_vars["状态"].set("在线" if hwnd else "无窗口")
        self.info_vars["窗口句柄"].set(hwnd if hwnd else "—")
        self.info_vars["启动时间"].set(inst["created"] if inst else "—")

    def _selected_hwnd(self):
        if self.selected_pid is None:
            return None
        return self.win_map.get(self.selected_pid)

    def on_focus(self):
        hwnd = self._selected_hwnd()
        if not hwnd:
            messagebox.showinfo("提示", "该实例暂无可见窗口。")
            return
        focus_window(hwnd)
        self.log_msg("已前置选中微信窗口")

    def on_tile(self, side):
        hwnd = self._selected_hwnd()
        if not hwnd:
            messagebox.showinfo("提示", "该实例暂无可见窗口。")
            return
        tile_window(hwnd, side)
        self.log_msg(f"已摆放微信窗口：{side}")

    def on_launch(self):
        try:
            launch_instances(self.path_var.get().strip(), 1, self.log_msg)
            self.after(2500, self.refresh)
        except Exception as e:
            messagebox.showerror("错误", str(e))
            self.log_msg(f"[错误] {e}")

    def on_kill_selected(self):
        sel = self._selected()
        if not sel or sel["pid"] is None:
            messagebox.showinfo("提示", "请先在左侧选中一个在线实例。")
            return
        if messagebox.askyesno("确认", f"关闭 PID {sel['pid']} 对应的微信实例？"):
            kill_pid(sel["pid"])
            self.log_msg(f"已关闭实例 PID {sel['pid']}")
            self.selected_pid = None
            self.after(1000, self.refresh)

    def on_kill_all(self):
        if messagebox.askyesno("确认", "关闭全部微信进程？"):
            kill_all()
            self.log_msg("已关闭全部微信进程")
            self.selected_pid = None
            self.after(1000, self.refresh)

    def on_autostart(self):
        try:
            set_autostart(self.autostart_var.get())
            self.log_msg(f"开机自启：{'开启' if self.autostart_var.get() else '关闭'}")
        except Exception as e:
            messagebox.showerror("错误", str(e))
            self.autostart_var.set(get_autostart())


if __name__ == "__main__":
    App().mainloop()
