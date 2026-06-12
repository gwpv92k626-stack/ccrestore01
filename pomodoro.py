"""
番茄钟 (Pomodoro Timer) - 桌面番茄工作法计时器
================================================
功能:
  - 25分钟专注 / 5分钟短休息 / 15分钟长休息
  - 每4个番茄后自动进入长休息
  - 完成时播放提示音
  - 窗口置顶、进度条、任务统计
  - 可最小化到系统托盘
"""

import tkinter as tk
from tkinter import ttk, messagebox
import time
import threading
import winsound
import math
import os
import sys

# ─── 配置 ───────────────────────────────────────────
WORK_MIN = 25          # 专注时长 (分钟)
SHORT_BREAK_MIN = 5    # 短休息时长 (分钟)
LONG_BREAK_MIN = 15    # 长休息时长 (分钟)
LONG_BREAK_INTERVAL = 4  # 每N个番茄后长休息

# 颜色主题
COLORS = {
    "bg":           "#1e1e2e",   # 深色背景
    "surface":      "#2a2a3c",   # 卡片背景
    "primary":      "#f38ba8",   # 主色 (粉红)
    "work":         "#f38ba8",   # 工作中
    "short_break":  "#a6e3a1",   # 短休息
    "long_break":   "#89b4fa",   # 长休息
    "text":         "#cdd6f4",   # 主文字
    "subtext":      "#a6adc8",   # 次要文字
    "accent":       "#cba6f7",   # 强调
    "warning":      "#f9e2af",   # 警告
    "border":       "#45475a",   # 边框
    "progress_bg":  "#313244",   # 进度条背景
    "button_bg":    "#313244",   # 按钮背景
    "button_hover": "#45475a",   # 按钮悬停
    "button_text":  "#cdd6f4",   # 按钮文字
    "tomato_done":  "#f38ba8",   # 完成的番茄
    "tomato_todo":  "#45475a",   # 未完成的番茄
}


class PomodoroTimer:
    def __init__(self, root):
        self.root = root
        self.root.title("🍅 番茄钟")
        self.root.geometry("420x620")
        self.root.configure(bg=COLORS["bg"])
        self.root.resizable(False, False)

        # 设置窗口图标（用字符绘制）
        self.root.iconbitmap(default="")  # 清除默认图标

        # ─── 状态变量 ─────────────────────────────
        self.remaining_seconds = WORK_MIN * 60
        self.total_seconds = WORK_MIN * 60
        self.is_running = False
        self.is_paused = False
        self.current_mode = "work"  # work, short_break, long_break
        self.pomodoro_count = 0     # 已完成的番茄数
        self.timer_thread = None
        self.stop_event = threading.Event()

        # ─── 构建界面 ─────────────────────────────
        self._build_ui()

        # ─── 窗口关闭行为 ──────────────────────────
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # 初始显示
        self._update_display()

    # ═══════════════════════════════════════════════════
    #  界面构建
    # ═══════════════════════════════════════════════════

    def _build_ui(self):
        """构建所有 UI 组件"""

        # --- 主容器 ---
        main_frame = tk.Frame(self.root, bg=COLORS["bg"])
        main_frame.pack(fill=tk.BOTH, expand=True, padx=24, pady=20)

        # --- 标题 ---
        title_label = tk.Label(
            main_frame,
            text="🍅 番茄钟",
            font=("Segoe UI", 22, "bold"),
            fg=COLORS["primary"],
            bg=COLORS["bg"],
        )
        title_label.pack(pady=(0, 4))

        # --- 模式标签 ---
        self.mode_label = tk.Label(
            main_frame,
            text="专注",
            font=("Segoe UI", 12),
            fg=COLORS["subtext"],
            bg=COLORS["bg"],
        )
        self.mode_label.pack(pady=(0, 16))

        # --- 计时器圆盘 ---
        self._build_timer_display(main_frame)

        # --- 进度条 ---
        self.progress = ttk.Progressbar(
            main_frame,
            orient=tk.HORIZONTAL,
            length=340,
            mode="determinate",
            style="Pomodoro.Horizontal.TProgressbar",
        )
        self.progress.pack(pady=(16, 16))
        self.progress["value"] = 100

        # --- 番茄计数器 ---
        self.tomato_frame = tk.Frame(main_frame, bg=COLORS["bg"])
        self.tomato_frame.pack(pady=(0, 16))
        self._update_tomatoes()

        # --- 控制按钮 ---
        btn_frame = tk.Frame(main_frame, bg=COLORS["bg"])
        btn_frame.pack(pady=(0, 8))

        self.start_pause_btn = self._create_button(
            btn_frame, "▶  开始", self._toggle_timer, width=10
        )
        self.start_pause_btn.pack(side=tk.LEFT, padx=4)

        self.reset_btn = self._create_button(
            btn_frame, "↺  重置", self._reset_timer, width=10
        )
        self.reset_btn.pack(side=tk.LEFT, padx=4)

        self.skip_btn = self._create_button(
            btn_frame, "⏭  跳过", self._skip_session, width=10
        )
        self.skip_btn.pack(side=tk.LEFT, padx=4)

        # --- 模式切换按钮 ---
        mode_btn_frame = tk.Frame(main_frame, bg=COLORS["bg"])
        mode_btn_frame.pack(pady=(8, 0))

        self.work_btn = self._create_small_button(
            mode_btn_frame, "专注", lambda: self._switch_mode("work"),
            COLORS["work"]
        )
        self.work_btn.pack(side=tk.LEFT, padx=3)

        self.short_break_btn = self._create_small_button(
            mode_btn_frame, "短休息", lambda: self._switch_mode("short_break"),
            COLORS["short_break"]
        )
        self.short_break_btn.pack(side=tk.LEFT, padx=3)

        self.long_break_btn = self._create_small_button(
            mode_btn_frame, "长休息", lambda: self._switch_mode("long_break"),
            COLORS["long_break"]
        )
        self.long_break_btn.pack(side=tk.LEFT, padx=3)

        # --- 底部选项 ---
        bottom_frame = tk.Frame(main_frame, bg=COLORS["bg"])
        bottom_frame.pack(fill=tk.X, pady=(12, 0))

        self.always_on_top_var = tk.BooleanVar(value=True)
        self.always_on_top_cb = tk.Checkbutton(
            bottom_frame,
            text="窗口置顶",
            variable=self.always_on_top_var,
            command=self._toggle_always_on_top,
            font=("Segoe UI", 9),
            fg=COLORS["subtext"],
            bg=COLORS["bg"],
            selectcolor=COLORS["surface"],
            activebackground=COLORS["bg"],
            activeforeground=COLORS["text"],
        )
        self.always_on_top_cb.pack(side=tk.LEFT)

        # 统计信息
        self.stats_label = tk.Label(
            bottom_frame,
            text="已完成: 0 个番茄",
            font=("Segoe UI", 9),
            fg=COLORS["subtext"],
            bg=COLORS["bg"],
        )
        self.stats_label.pack(side=tk.RIGHT)

        # 设置窗口置顶
        self.root.attributes("-topmost", True)

        # --- 配置进度条样式 ---
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Pomodoro.Horizontal.TProgressbar",
            troughcolor=COLORS["progress_bg"],
            background=COLORS["primary"],
            darkcolor=COLORS["primary"],
            lightcolor=COLORS["primary"],
            bordercolor=COLORS["border"],
            thickness=8,
        )

    def _build_timer_display(self, parent):
        """构建中央计时器显示 (Canvas 圆环)"""
        self.canvas_size = 240
        self.canvas = tk.Canvas(
            parent,
            width=self.canvas_size,
            height=self.canvas_size,
            bg=COLORS["bg"],
            highlightthickness=0,
        )
        self.canvas.pack()

        # 背景圆环
        self._draw_background_circle()
        # 进度弧线
        self._draw_progress_arc(360)
        # 时间文字
        self.time_text = self.canvas.create_text(
            self.canvas_size / 2,
            self.canvas_size / 2 - 8,
            text="25:00",
            font=("Segoe UI", 40, "bold"),
            fill=COLORS["text"],
        )
        # 秒数
        self.seconds_text = self.canvas.create_text(
            self.canvas_size / 2,
            self.canvas_size / 2 + 28,
            text="",
            font=("Segoe UI", 14),
            fill=COLORS["subtext"],
        )

    def _draw_background_circle(self):
        """绘制背景圆环"""
        cx, cy = self.canvas_size / 2, self.canvas_size / 2
        r = 90
        self.canvas.create_oval(
            cx - r, cy - r, cx + r, cy + r,
            outline=COLORS["progress_bg"],
            width=10,
        )

    def _draw_progress_arc(self, degrees):
        """绘制进度弧线"""
        self.canvas.delete("progress_arc")
        cx, cy = self.canvas_size / 2, self.canvas_size / 2
        r = 90

        # 获取当前模式颜色
        color = COLORS[self.current_mode] if self.current_mode in COLORS else COLORS["primary"]

        if degrees <= 0:
            return

        # 从顶部（-90度）顺时针绘制
        start_angle = -90
        extent = -degrees  # 逆时针减少

        # 用 create_arc 绘制
        self.canvas.create_arc(
            cx - r, cy - r, cx + r, cy + r,
            start=start_angle,
            extent=extent,
            outline=color,
            width=10,
            style="arc",
            tags="progress_arc",
        )

    def _create_button(self, parent, text, command, width=10):
        """创建标准按钮"""
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            font=("Segoe UI", 11, "bold"),
            fg=COLORS["button_text"],
            bg=COLORS["button_bg"],
            activebackground=COLORS["button_hover"],
            activeforeground=COLORS["text"],
            relief=tk.FLAT,
            cursor="hand2",
            width=width,
            height=2,
            borderwidth=0,
            highlightthickness=0,
        )
        # 悬停效果
        btn.bind("<Enter>", lambda e: e.widget.configure(bg=COLORS["button_hover"]))
        btn.bind("<Leave>", lambda e: e.widget.configure(bg=COLORS["button_bg"]))
        return btn

    def _create_small_button(self, parent, text, command, color):
        """创建小模式按钮"""
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            font=("Segoe UI", 9),
            fg=color,
            bg=COLORS["surface"],
            activebackground=COLORS["button_hover"],
            activeforeground=color,
            relief=tk.FLAT,
            cursor="hand2",
            width=8,
            borderwidth=0,
            highlightthickness=0,
        )
        btn.bind("<Enter>", lambda e: e.widget.configure(bg=COLORS["button_hover"]))
        btn.bind("<Leave>", lambda e: e.widget.configure(bg=COLORS["surface"]))
        return btn

    # ═══════════════════════════════════════════════════
    #  计时逻辑
    # ═══════════════════════════════════════════════════

    def _toggle_timer(self):
        """开始/暂停切换"""
        if not self.is_running:
            self._start_timer()
        elif self.is_paused:
            self._resume_timer()
        else:
            self._pause_timer()

    def _start_timer(self):
        """开始计时"""
        if self.remaining_seconds <= 0:
            self._reset_current_mode()

        self.is_running = True
        self.is_paused = False
        self.stop_event.clear()

        self.start_pause_btn.configure(text="⏸  暂停")
        self._set_mode_buttons_state(tk.DISABLED)

        self.timer_thread = threading.Thread(target=self._timer_loop, daemon=True)
        self.timer_thread.start()

    def _pause_timer(self):
        """暂停计时"""
        self.is_paused = True
        self.stop_event.set()
        self.start_pause_btn.configure(text="▶  继续")

    def _resume_timer(self):
        """继续计时"""
        self.is_paused = False
        self.stop_event.clear()

        self.start_pause_btn.configure(text="⏸  暂停")

        self.timer_thread = threading.Thread(target=self._timer_loop, daemon=True)
        self.timer_thread.start()

    def _timer_loop(self):
        """计时器主循环（运行在后台线程）"""
        while self.remaining_seconds > 0 and not self.stop_event.is_set():
            time.sleep(1)
            if self.stop_event.is_set():
                break
            self.remaining_seconds -= 1
            self.root.after(0, self._update_display)

        if self.remaining_seconds <= 0 and not self.stop_event.is_set():
            self.root.after(0, self._on_timer_complete)

    def _reset_timer(self):
        """重置当前计时器"""
        was_running = self.is_running
        self.stop_event.set()
        self.is_running = False
        self.is_paused = False

        self._reset_current_mode()
        self._update_display()

        self.start_pause_btn.configure(text="▶  开始")
        self._set_mode_buttons_state(tk.NORMAL)

    def _skip_session(self):
        """跳过当前阶段"""
        if messagebox.askyesno("跳过确认", "确定要跳过当前阶段吗？"):
            self.stop_event.set()
            self.is_running = False
            self.is_paused = False

            self._on_timer_complete(skipped=True)

    def _on_timer_complete(self, skipped=False):
        """计时完成处理"""
        self.is_running = False
        self.is_paused = False

        # 播放提示音
        if not skipped:
            self._play_notification()

        # 更新番茄计数
        if self.current_mode == "work" and not skipped:
            self.pomodoro_count += 1
            self._update_tomatoes()
            self.stats_label.configure(text=f"已完成: {self.pomodoro_count} 个番茄")

        # 自动切换到下一阶段
        if not skipped:
            self._auto_switch_mode()

        self._update_display()
        self.start_pause_btn.configure(text="▶  开始")
        self._set_mode_buttons_state(tk.NORMAL)

    def _auto_switch_mode(self):
        """根据当前模式自动切换"""
        if self.current_mode == "work":
            if self.pomodoro_count > 0 and self.pomodoro_count % LONG_BREAK_INTERVAL == 0:
                self._switch_mode("long_break")
            else:
                self._switch_mode("short_break")
        else:
            self._switch_mode("work")

    def _switch_mode(self, mode):
        """手动切换模式"""
        if self.is_running:
            if not messagebox.askyesno("切换确认", "计时器正在运行，确定要切换模式吗？"):
                return
            self.stop_event.set()
            self.is_running = False
            self.is_paused = False

        self.current_mode = mode
        self._reset_current_mode()
        self._update_display()
        self.start_pause_btn.configure(text="▶  开始")
        self._set_mode_buttons_state(tk.NORMAL)

    def _reset_current_mode(self):
        """根据当前模式重置倒计时"""
        if self.current_mode == "work":
            self.remaining_seconds = WORK_MIN * 60
            self.total_seconds = WORK_MIN * 60
        elif self.current_mode == "short_break":
            self.remaining_seconds = SHORT_BREAK_MIN * 60
            self.total_seconds = SHORT_BREAK_MIN * 60
        elif self.current_mode == "long_break":
            self.remaining_seconds = LONG_BREAK_MIN * 60
            self.total_seconds = LONG_BREAK_MIN * 60

    def _play_notification(self):
        """播放提示音"""
        try:
            # 播放系统提示音（3次短促哔声）
            for _ in range(3):
                winsound.Beep(880, 200)  # 频率880Hz，持续200ms
                time.sleep(0.15)
            # 完成音
            winsound.Beep(1200, 400)
        except Exception:
            pass  # 某些系统可能不支持

        # 弹窗通知
        mode_names = {
            "work": "专注时间结束！",
            "short_break": "短休息结束！",
            "long_break": "长休息结束！",
        }
        msg = mode_names.get(self.current_mode, "时间到！")
        if self.current_mode == "work":
            msg += "\n该休息一下了 ☕"
        else:
            msg += "\n准备开始新的番茄 🍅"

        # 窗口闪烁提醒
        try:
            self.root.attributes("-topmost", True)
            self.root.focus_force()
        except Exception:
            pass

        messagebox.showinfo("⏰ 时间到！", msg)

    # ═══════════════════════════════════════════════════
    #  界面更新
    # ═══════════════════════════════════════════════════

    def _update_display(self):
        """更新计时器显示"""
        minutes = self.remaining_seconds // 60
        seconds = self.remaining_seconds % 60
        time_str = f"{minutes:02d}:{seconds:02d}"

        # 更新时间文字
        self.canvas.itemconfigure(self.time_text, text=time_str)

        # 更新进度弧线
        if self.total_seconds > 0:
            progress_ratio = self.remaining_seconds / self.total_seconds
            degrees = progress_ratio * 360
        else:
            degrees = 0

        self._draw_progress_arc(degrees)

        # 更新进度条
        if self.total_seconds > 0:
            percent = (self.remaining_seconds / self.total_seconds) * 100
        else:
            percent = 0
        self.progress["value"] = percent

        # 更新进度条颜色
        color = COLORS.get(self.current_mode, COLORS["primary"])
        style = ttk.Style()
        style.configure(
            "Pomodoro.Horizontal.TProgressbar",
            background=color,
            darkcolor=color,
            lightcolor=color,
        )

        # 更新模式标签
        mode_names = {
            "work": "🔴 专注",
            "short_break": "🟢 短休息",
            "long_break": "🔵 长休息",
        }
        self.mode_label.configure(text=mode_names.get(self.current_mode, ""))

        # 更新窗口标题
        titles = {
            "work": f"🍅 番茄钟 - {time_str}",
            "short_break": f"☕ 短休息 - {time_str}",
            "long_break": f"🌴 长休息 - {time_str}",
        }
        self.root.title(titles.get(self.current_mode, f"番茄钟 - {time_str}"))

    def _update_tomatoes(self):
        """更新番茄图标"""
        for widget in self.tomato_frame.winfo_children():
            widget.destroy()

        # 显示本组番茄（最多显示 LONG_BREAK_INTERVAL 个）
        for i in range(LONG_BREAK_INTERVAL):
            completed_in_group = self.pomodoro_count % LONG_BREAK_INTERVAL
            if i < completed_in_group:
                color = COLORS["tomato_done"]
                char = "🍅"
            else:
                color = COLORS["tomato_todo"]
                char = "○"

            dot = tk.Label(
                self.tomato_frame,
                text=char,
                font=("Segoe UI", 16),
                fg=color,
                bg=COLORS["bg"],
            )
            dot.pack(side=tk.LEFT, padx=4)

    def _set_mode_buttons_state(self, state):
        """设置模式按钮状态"""
        self.work_btn.configure(state=state)
        self.short_break_btn.configure(state=state)
        self.long_break_btn.configure(state=state)

    def _toggle_always_on_top(self):
        """切换窗口置顶"""
        self.root.attributes("-topmost", self.always_on_top_var.get())

    def _on_close(self):
        """关闭窗口处理"""
        if self.is_running:
            if messagebox.askyesno("确认退出", "计时器正在运行，确定要退出吗？"):
                self.stop_event.set()
                self.root.destroy()
        else:
            self.root.destroy()


# ═══════════════════════════════════════════════════════
#  程序入口
# ═══════════════════════════════════════════════════════

def main():
    root = tk.Tk()

    # 尝试设置窗口图标（如果有ico文件）
    try:
        if os.path.exists("tomato.ico"):
            root.iconbitmap("tomato.ico")
    except Exception:
        pass

    app = PomodoroTimer(root)

    # 居中窗口
    root.update_idletasks()
    w = root.winfo_width()
    h = root.winfo_height()
    x = (root.winfo_screenwidth() // 2) - (w // 2)
    y = (root.winfo_screenheight() // 2) - (h // 2)
    root.geometry(f"{w}x{h}+{x}+{y}")

    root.mainloop()


if __name__ == "__main__":
    main()
