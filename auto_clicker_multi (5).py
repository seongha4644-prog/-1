# -*- coding: utf-8 -*-
"""
자동 클릭 프로그램 (여러 위치 순차 클릭)
----------------------------------------
여러 개의 위치를 순서대로 저장해두면, 그 순서대로 마우스가 이동하며
각 위치를 클릭하는 프로그램입니다. (A 클릭 -> B 클릭 -> C 클릭 -> ... 반복)

[필요한 라이브러리 설치]
    pip install pyautogui keyboard

[사용 방법]
1. 이 스크립트를 실행합니다. (Windows에서는 관리자 권한으로 실행하면
   전역 단축키(F6/F7/F8)가 더 잘 동작합니다)
2. 클릭하고 싶은 첫 번째 위치에 마우스를 두고 F8 을 누르거나
   "3초 후 현재 위치 추가" 버튼을 누르면 목록에 위치가 추가됩니다.
3. 같은 방식으로 두 번째, 세 번째... 위치를 원하는 순서대로 추가합니다.
   (목록에 추가된 순서대로 클릭이 진행됩니다)
   - 특정 위치를 더블클릭(좌클릭 두 번)으로 동작시키고 싶다면, 그 위치를 추가하기
     "전에" 화면의 "다음에 추가할 위치는 더블클릭으로 동작" 체크박스를 켜두세요.
4. 각 위치를 클릭한 뒤 다음 위치로 넘어가기 전 대기 시간(초)과,
   전체 순서를 몇 번 반복할지(0=무한)를 설정합니다.
5. F6 또는 "시작" 버튼을 누르면 목록 순서대로 이동+클릭이 시작됩니다.
6. F7 또는 "중지" 버튼으로 언제든 멈출 수 있습니다.
7. 목록에서 항목을 선택 후 "선택 삭제"로 제거하거나 "전체 삭제"로 초기화할 수 있습니다.

주의: 마우스를 화면 좌상단 모서리로 이동하면 안전장치가 발동하여 즉시 멈춥니다.
"""

import threading
import time
import tkinter as tk
from tkinter import messagebox

try:
    import pyautogui
except ImportError:
    raise SystemExit("pyautogui가 설치되어 있지 않습니다. 'pip install pyautogui' 후 다시 실행하세요.")

try:
    import keyboard
    HAS_KEYBOARD = True
except ImportError:
    HAS_KEYBOARD = False

pyautogui.FAILSAFE = True
# pyautogui는 기본적으로 모든 동작(이동/클릭) 후 0.1초씩 자동 딜레이(PAUSE)를 넣습니다.
# 너무 빠르면 이동 직후 클릭이 인식되지 않는 경우가 있어, 아주 짧은 최소 지연만 남겨둡니다.
pyautogui.PAUSE = 0.02
pyautogui.MINIMUM_DURATION = 0
pyautogui.MINIMUM_SLEEP = 0.01


class MultiAutoClickerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("자동 클릭 프로그램 (여러 위치)")
        self.root.geometry("380x480")
        self.root.resizable(False, False)

        self.positions = []  # [(x, y, click_type), ...] 순서대로 클릭. click_type: "single" 또는 "double"
        self.clicking = False
        self.click_thread = None

        # ---- 위치 목록 ----
        tk.Label(root, text="클릭 순서 목록", font=("맑은 고딕", 12, "bold")).pack(pady=(15, 5))

        list_frame = tk.Frame(root)
        list_frame.pack(pady=5)

        self.listbox = tk.Listbox(list_frame, width=30, height=8, font=("맑은 고딕", 10))
        self.listbox.grid(row=0, column=0, padx=(0, 5))

        scrollbar = tk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.listbox.config(yscrollcommand=scrollbar.set)

        list_btn_frame = tk.Frame(root)
        list_btn_frame.pack(pady=5)

        tk.Button(list_btn_frame, text="3초 후 현재 위치 추가", width=20,
                  command=self.add_position_with_countdown).grid(row=0, column=0, padx=3, pady=3)
        tk.Button(list_btn_frame, text="선택 삭제", width=10,
                  command=self.delete_selected).grid(row=0, column=1, padx=3, pady=3)
        tk.Button(list_btn_frame, text="전체 삭제", width=10,
                  command=self.clear_all).grid(row=1, column=1, padx=3, pady=3)

        self.double_click_var = tk.BooleanVar(value=False)
        tk.Checkbutton(root, text="다음에 추가할 위치는 더블클릭으로 동작",
                        variable=self.double_click_var).pack(pady=(0, 5))

        hint = "(F8 키로도 즉시 추가 가능)" if HAS_KEYBOARD else "(전역 단축키 비활성 - keyboard 모듈 없음)"
        tk.Label(root, text=hint, font=("맑은 고딕", 9), fg="gray").pack()

        # ---- 간격 / 횟수 설정 ----
        settings_frame = tk.Frame(root)
        settings_frame.pack(pady=15)

        tk.Label(settings_frame, text="다음 위치까지 대기(초, 0=최대속도):").grid(row=0, column=0, sticky="e", padx=5, pady=5)
        self.interval_entry = tk.Entry(settings_frame, width=10)
        self.interval_entry.insert(0, "0.05")
        self.interval_entry.grid(row=0, column=1, padx=5, pady=5)

        tk.Label(settings_frame, text="전체 순서 반복 횟수(0=무한):").grid(row=1, column=0, sticky="e", padx=5, pady=5)
        self.count_entry = tk.Entry(settings_frame, width=10)
        self.count_entry.insert(0, "0")
        self.count_entry.grid(row=1, column=1, padx=5, pady=5)

        # ---- 시작 / 중지 버튼 ----
        btn_frame = tk.Frame(root)
        btn_frame.pack(pady=10)

        self.start_btn = tk.Button(btn_frame, text="시작 (F6)", width=12, bg="#4CAF50", fg="white",
                                    command=self.start_clicking)
        self.start_btn.grid(row=0, column=0, padx=5)

        self.stop_btn = tk.Button(btn_frame, text="중지 (F7)", width=12, bg="#f44336", fg="white",
                                   command=self.stop_clicking)
        self.stop_btn.grid(row=0, column=1, padx=5)

        # ---- 상태 표시 ----
        self.status_label = tk.Label(root, text="대기 중", font=("맑은 고딕", 11), fg="blue")
        self.status_label.pack(pady=(15, 5))

        tk.Label(root, text="마우스를 화면 맨 왼쪽 위 모서리로 이동하면\n강제로 중지됩니다 (안전장치).",
                 font=("맑은 고딕", 9), fg="gray").pack(pady=(10, 0))

        # ---- 전역 단축키 등록 ----
        if HAS_KEYBOARD:
            try:
                keyboard.add_hotkey("f8", self.add_position_instant)
                keyboard.add_hotkey("f6", self.start_clicking)
                keyboard.add_hotkey("f7", self.stop_clicking)
            except Exception:
                pass

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _refresh_listbox(self):
        self.listbox.delete(0, tk.END)
        for i, (x, y, click_type) in enumerate(self.positions, start=1):
            type_label = "더블클릭" if click_type == "double" else "클릭"
            self.listbox.insert(tk.END, f"{i}. ({x}, {y}) - {type_label}")

    def add_position_instant(self):
        """F8: 현재 마우스 위치를 즉시 목록에 추가"""
        x, y = pyautogui.position()
        click_type = "double" if self.double_click_var.get() else "single"
        self.positions.append((x, y, click_type))
        self._refresh_listbox()
        self.status_label.config(text=f"위치 추가됨: ({x}, {y})")

    def add_position_with_countdown(self):
        """GUI 버튼: 3초 카운트다운 후 그 시점의 마우스 위치를 목록에 추가"""
        def countdown():
            for i in range(3, 0, -1):
                self.status_label.config(text=f"{i}초 후 현재 마우스 위치를 추가합니다...")
                time.sleep(1)
            x, y = pyautogui.position()
            click_type = "double" if self.double_click_var.get() else "single"
            self.positions.append((x, y, click_type))
            self._refresh_listbox()
            self.status_label.config(text=f"위치 추가됨: ({x}, {y})")

        threading.Thread(target=countdown, daemon=True).start()

    def delete_selected(self):
        sel = self.listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        del self.positions[idx]
        self._refresh_listbox()

    def clear_all(self):
        self.positions = []
        self._refresh_listbox()

    def start_clicking(self):
        if self.clicking:
            return
        if not self.positions:
            messagebox.showwarning("위치 없음", "먼저 클릭할 위치를 하나 이상 추가해주세요.")
            return

        try:
            interval = float(self.interval_entry.get())
            if interval < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("입력 오류", "대기 시간은 0 이상의 숫자로 입력하세요. (예: 0, 0.05, 0.2)")
            return

        try:
            count = int(self.count_entry.get())
            if count < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("입력 오류", "반복 횟수는 0 이상의 정수로 입력하세요.")
            return

        self.clicking = True
        self.status_label.config(text="클릭 중...")
        self.click_thread = threading.Thread(target=self._click_loop, args=(interval, count), daemon=True)
        self.click_thread.start()

    def _click_loop(self, interval, count):
        cycles_done = 0
        while self.clicking:
            for i, (x, y, click_type) in enumerate(self.positions, start=1):
                if not self.clicking:
                    return
                try:
                    pyautogui.moveTo(x, y)
                    time.sleep(0.03)  # 이동 직후 클릭이 인식되도록 아주 짧은 대기
                    pyautogui.mouseDown()
                    time.sleep(0.02)
                    pyautogui.mouseUp()
                    if click_type == "double":
                        time.sleep(0.08)  # 더블클릭으로 인식되도록 클릭 사이 간격
                        pyautogui.mouseDown()
                        time.sleep(0.02)
                        pyautogui.mouseUp()
                except pyautogui.FailSafeException:
                    self.clicking = False
                    self.status_label.config(text="안전장치 발동으로 중지됨")
                    return
                type_label = "더블클릭" if click_type == "double" else "클릭"
                self.status_label.config(text=f"{type_label} 중... ({i}/{len(self.positions)}번째 위치)")
                time.sleep(interval)

            cycles_done += 1
            if count != 0 and cycles_done >= count:
                self.clicking = False
                self.status_label.config(text=f"완료 ({cycles_done}회 순서 반복)")
                return

        self.status_label.config(text="중지됨")

    def stop_clicking(self):
        self.clicking = False
        self.status_label.config(text="중지됨")

    def on_close(self):
        self.clicking = False
        if HAS_KEYBOARD:
            try:
                keyboard.unhook_all_hotkeys()
            except Exception:
                pass
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = MultiAutoClickerApp(root)
    root.mainloop()
