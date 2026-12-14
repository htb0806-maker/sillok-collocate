# -*- coding: utf-8 -*-
"""실록 공기어 분석기 (Tkinter GUI)

- 텍스트 파일(txt)을 불러와 핵심어의 공기어를 분석합니다.
- 지표: 공기빈도, PMI, t-score, Log-likelihood (G2)
- 결과를 CSV(엑셀에서 열림)로 저장할 수 있습니다.
- 파이썬 기본 라이브러리만 사용하므로 추가 설치가 필요 없습니다.
"""
import csv
import math
import queue
import re
import threading
import unicodedata
from collections import Counter

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

APP_TITLE = "실록 공기어 분석기"

# ---------------------------------------------------------------- 분석 로직


def read_text(path):
    """인코딩을 자동으로 추정해서 파일을 읽는다."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore")


def tokenize(text, mode):
    """mode='char': 한문 원문(한 글자씩), mode='word': 국역문(띄어쓰기 단위)."""
    if mode == "char":
        tokens = []
        for ch in text:
            if ch.isascii():  # 공백, 숫자, 영문, 기본 문장부호 제거
                continue
            if unicodedata.category(ch)[0] in "PSZC":  # 문장부호·기호·공백 제거
                continue
            tokens.append(ch)
        return tokens
    return re.findall(r"[가-힣\u4e00-\u9fff\u3400-\u4dbf]+", text)


def analyze(tokens, target, window, min_freq, exclude):
    n = len(tokens)
    m = len(target)
    total = Counter(tokens)

    first = target[0]
    positions = [i for i, t in enumerate(tokens) if t == first]
    co = Counter()
    hits = 0
    r1 = 0
    for i in positions:
        if tokens[i:i + m] != target:
            continue
        hits += 1
        left = tokens[max(0, i - window):i]
        right = tokens[i + m:i + m + window]
        r1 += len(left) + len(right)
        co.update(left)
        co.update(right)

    rows = []
    if hits == 0 or r1 == 0:
        return {"n": n, "hits": hits, "r1": r1, "rows": rows}

    r2 = n - r1
    for word, o11 in co.items():
        if o11 < min_freq or word in exclude:
            continue
        c1 = total[word]
        e11 = r1 * c1 / n
        if e11 <= 0:
            continue
        pmi = math.log2(o11 / e11)
        tscore = (o11 - e11) / math.sqrt(o11)

        o12 = r1 - o11
        o21 = max(c1 - o11, 0)
        o22 = max(n - r1 - o21, 0)
        c2 = n - c1
        ll = 0.0
        for o, e in (
            (o11, r1 * c1 / n),
            (o12, r1 * c2 / n),
            (o21, r2 * c1 / n),
            (o22, r2 * c2 / n),
        ):
            if o > 0 and e > 0:
                ll += o * math.log(o / e)
        ll *= 2
        rows.append((word, o11, c1, pmi, tscore, ll))

    rows.sort(key=lambda r: r[5], reverse=True)
    return {"n": n, "hits": hits, "r1": r1, "rows": rows}


# ---------------------------------------------------------------- 화면(UI)

BG = "#f4f5f7"
CARD = "#ffffff"
ACCENT = "#7a2e2e"       # 조선풍 짙은 적갈색
ACCENT_HOVER = "#5e2222"
TEXT = "#222222"
MUTED = "#6b7280"
FONT = "맑은 고딕"

COLUMNS = (
    ("rank", "순위", 60, "center"),
    ("word", "공기어", 140, "center"),
    ("o11", "공기빈도", 90, "e"),
    ("freq", "전체빈도", 100, "e"),
    ("pmi", "PMI", 90, "e"),
    ("t", "t-score", 90, "e"),
    ("ll", "Log-likelihood", 120, "e"),
)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("900x680")
        self.minsize(820, 600)
        self.configure(bg=BG)

        self.path = tk.StringVar()
        self.target = tk.StringVar()
        self.window = tk.IntVar(value=5)
        self.min_freq = tk.IntVar(value=5)
        self.mode = tk.StringVar(value="char")
        self.exclude = tk.StringVar()
        self.status = tk.StringVar(value="텍스트 파일을 선택하고 핵심어를 입력하세요.")

        self.rows = []
        self.sort_col = None
        self.sort_rev = True
        self.cache = {}
        self.q = queue.Queue()

        self._style()
        self._build()
        self.bind("<Return>", lambda e: self.start())

    # ---- 스타일
    def _style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", font=(FONT, 10), background=BG, foreground=TEXT)
        s.configure("Card.TFrame", background=CARD)
        s.configure("Card.TLabel", background=CARD, foreground=TEXT)
        s.configure("Muted.TLabel", background=CARD, foreground=MUTED, font=(FONT, 9))
        s.configure("Card.TRadiobutton", background=CARD)
        s.configure("Accent.TButton", background=ACCENT, foreground="white",
                    font=(FONT, 11, "bold"), padding=(18, 8), borderwidth=0)
        s.map("Accent.TButton",
              background=[("active", ACCENT_HOVER), ("disabled", "#c9b3b3")])
        s.configure("Plain.TButton", padding=(12, 6))
        s.configure("Treeview", font=(FONT, 11), rowheight=28,
                    background=CARD, fieldbackground=CARD)
        s.configure("Treeview.Heading", font=(FONT, 10, "bold"),
                    background="#e5e7eb", padding=6)
        s.map("Treeview", background=[("selected", "#ead9d9")],
              foreground=[("selected", TEXT)])
        s.configure("Accent.Horizontal.TProgressbar", background=ACCENT,
                    troughcolor="#e5e7eb", borderwidth=0)

    # ---- 레이아웃
    def _build(self):
        head = tk.Frame(self, bg=ACCENT)
        head.pack(fill="x")
        tk.Label(head, text=APP_TITLE, bg=ACCENT, fg="white",
                 font=(FONT, 17, "bold")).pack(anchor="w", padx=22, pady=(14, 0))
        tk.Label(head, text="조선시대 사료 말뭉치 · Collocation Analyzer",
                 bg=ACCENT, fg="#e7c9c9", font=(FONT, 9)).pack(anchor="w", padx=22, pady=(0, 12))

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=18, pady=14)

        # 카드 1: 파일
        c1 = ttk.Frame(body, style="Card.TFrame", padding=14)
        c1.pack(fill="x")
        ttk.Label(c1, text="① 분석할 파일", style="Card.TLabel",
                  font=(FONT, 10, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Entry(c1, textvariable=self.path, state="readonly").grid(
            row=1, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(c1, text="찾아보기", style="Plain.TButton",
                   command=self.browse).grid(row=1, column=1, padx=(8, 0), pady=(6, 0))
        c1.columnconfigure(0, weight=1)

        # 카드 2: 설정
        c2 = ttk.Frame(body, style="Card.TFrame", padding=14)
        c2.pack(fill="x", pady=(10, 0))
        ttk.Label(c2, text="② 분석 설정", style="Card.TLabel",
                  font=(FONT, 10, "bold")).grid(row=0, column=0, columnspan=6, sticky="w")

        ttk.Label(c2, text="핵심어", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.ent_target = ttk.Entry(c2, textvariable=self.target, width=14, font=(FONT, 12))
        self.ent_target.grid(row=1, column=1, sticky="w", padx=(8, 20), pady=(8, 0))

        ttk.Label(c2, text="윈도우(앞뒤 몇 개)", style="Card.TLabel").grid(row=1, column=2, sticky="w", pady=(8, 0))
        ttk.Spinbox(c2, from_=1, to=50, textvariable=self.window, width=5).grid(
            row=1, column=3, sticky="w", padx=(8, 20), pady=(8, 0))

        ttk.Label(c2, text="최소 공기빈도", style="Card.TLabel").grid(row=1, column=4, sticky="w", pady=(8, 0))
        ttk.Spinbox(c2, from_=1, to=1000, textvariable=self.min_freq, width=6).grid(
            row=1, column=5, sticky="w", padx=(8, 0), pady=(8, 0))

        ttk.Label(c2, text="분석 단위", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=(10, 0))
        rb = ttk.Frame(c2, style="Card.TFrame")
        rb.grid(row=2, column=1, columnspan=5, sticky="w", padx=(8, 0), pady=(10, 0))
        ttk.Radiobutton(rb, text="한문 원문 (글자 단위)", value="char", variable=self.mode,
                        style="Card.TRadiobutton").pack(side="left")
        ttk.Radiobutton(rb, text="국역문 (띄어쓰기 단위)", value="word", variable=self.mode,
                        style="Card.TRadiobutton").pack(side="left", padx=(16, 0))

        ttk.Label(c2, text="제외할 글자", style="Card.TLabel").grid(row=3, column=0, sticky="w", pady=(10, 0))
        ttk.Entry(c2, textvariable=self.exclude).grid(
            row=3, column=1, columnspan=5, sticky="ew", padx=(8, 0), pady=(10, 0))
        ttk.Label(c2, text="예) 之 而 以 於 其 也  (공백으로 구분, 비워도 됩니다. 결과 표에서만 빠집니다)",
                  style="Muted.TLabel").grid(row=4, column=1, columnspan=5, sticky="w", padx=(8, 0))

        # 실행 줄
        run = tk.Frame(body, bg=BG)
        run.pack(fill="x", pady=(12, 0))
        self.btn_run = ttk.Button(run, text="분석 시작", style="Accent.TButton", command=self.start)
        self.btn_run.pack(side="left")
        self.progress = ttk.Progressbar(run, mode="indeterminate", length=180,
                                        style="Accent.Horizontal.TProgressbar")
        self.progress.pack(side="left", padx=14)
        self.btn_save = ttk.Button(run, text="CSV로 저장", style="Plain.TButton",
                                   command=self.export, state="disabled")
        self.btn_save.pack(side="right")

        # 결과 표
        self.summary = tk.Label(body, text="", bg=BG, fg=MUTED, font=(FONT, 9), anchor="w")
        self.summary.pack(fill="x", pady=(10, 2))

        box = tk.Frame(body, bg=CARD)
        box.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(box, columns=[c[0] for c in COLUMNS], show="headings")
        for idx, (key, label, width, anchor) in enumerate(COLUMNS):
            self.tree.heading(key, text=label, command=lambda i=idx: self.sort_by(i))
            self.tree.column(key, width=width, anchor=anchor)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.tag_configure("odd", background="#faf7f7")

        # 상태바
        tk.Label(self, textvariable=self.status, bg="#e5e7eb", fg=TEXT,
                 anchor="w", font=(FONT, 9), padx=12, pady=5).pack(fill="x", side="bottom")

    # ---- 동작
    def browse(self):
        p = filedialog.askopenfilename(
            title="실록 텍스트 파일 선택",
            filetypes=[("텍스트 파일", "*.txt"), ("모든 파일", "*.*")])
        if p:
            self.path.set(p)
            self.status.set("파일을 선택했습니다. 핵심어를 입력하고 '분석 시작'을 누르세요.")
            self.ent_target.focus_set()

    def start(self):
        if str(self.btn_run["state"]) == "disabled":
            return
        path = self.path.get()
        target_text = self.target.get().strip()
        if not path:
            messagebox.showwarning(APP_TITLE, "먼저 분석할 텍스트 파일을 선택해 주세요.")
            return
        if not target_text:
            messagebox.showwarning(APP_TITLE, "핵심어를 입력해 주세요. 예) 民")
            return
        try:
            window = int(self.window.get())
            min_freq = int(self.min_freq.get())
        except (tk.TclError, ValueError):
            messagebox.showwarning(APP_TITLE, "윈도우와 최소 공기빈도는 숫자로 입력해 주세요.")
            return

        mode = self.mode.get()
        exclude = set(self.exclude.get().replace(",", " ").split())
        if mode == "char":
            exclude |= {ch for ch in self.exclude.get() if not ch.isspace() and ch != ","}

        self.btn_run.config(state="disabled")
        self.btn_save.config(state="disabled")
        self.progress.start(12)
        self.status.set("분석 중입니다... (파일이 크면 시간이 걸립니다)")
        threading.Thread(target=self._worker,
                         args=(path, mode, target_text, window, min_freq, exclude),
                         daemon=True).start()
        self.after(100, self._poll)

    def _worker(self, path, mode, target_text, window, min_freq, exclude):
        try:
            key = (path, mode)
            if key not in self.cache:
                self.q.put(("status", "파일을 읽고 글자를 나누는 중..."))
                self.cache[key] = tokenize(read_text(path), mode)
            tokens = self.cache[key]
            target = tokenize(target_text, mode)
            if not target:
                raise ValueError("핵심어에서 분석 가능한 글자를 찾지 못했습니다.")
            self.q.put(("status", "공기어를 계산하는 중..."))
            self.q.put(("done", analyze(tokens, target, window, min_freq, exclude), target_text))
        except Exception as e:  # noqa: BLE001
            self.q.put(("error", str(e)))

    def _poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                if msg[0] == "status":
                    self.status.set(msg[1])
                elif msg[0] == "error":
                    self._finish()
                    self.status.set("오류가 발생했습니다.")
                    messagebox.showerror(APP_TITLE, msg[1])
                    return
                elif msg[0] == "done":
                    self._finish()
                    self._show(msg[1], msg[2])
                    return
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _finish(self):
        self.progress.stop()
        self.btn_run.config(state="normal")

    def _show(self, res, target_text):
        self.rows = res["rows"]
        self.sort_col = 5
        self.sort_rev = True
        self._fill()
        self.summary.config(
            text=f"핵심어 「{target_text}」 {res['hits']:,}회 등장  |  "
                 f"전체 {res['n']:,}개 단위  |  공기어 {len(self.rows):,}개")
        if res["hits"] == 0:
            self.status.set("핵심어가 본문에서 발견되지 않았습니다. 분석 단위(원문/국역)를 확인해 보세요.")
        elif not self.rows:
            self.status.set("조건을 만족하는 공기어가 없습니다. 최소 공기빈도를 낮춰 보세요.")
        else:
            self.status.set("완료! 열 제목을 누르면 정렬됩니다.")
            self.btn_save.config(state="normal")

    def _fill(self):
        self.tree.delete(*self.tree.get_children())
        for i, (w, o11, f, pmi, t, ll) in enumerate(self.rows, 1):
            self.tree.insert("", "end", tags=("odd",) if i % 2 == 0 else (),
                             values=(i, w, f"{o11:,}", f"{f:,}",
                                     f"{pmi:.2f}", f"{t:.2f}", f"{ll:.1f}"))

    def sort_by(self, col_idx):
        if not self.rows or col_idx == 0:
            return
        data_idx = col_idx - 1  # rows에는 '순위'가 없다
        if self.sort_col == col_idx:
            self.sort_rev = not self.sort_rev
        else:
            self.sort_col, self.sort_rev = col_idx, col_idx != 1
        self.rows.sort(key=lambda r: r[data_idx], reverse=self.sort_rev)
        self._fill()

    def export(self):
        if not self.rows:
            return
        p = filedialog.asksaveasfilename(
            title="결과 저장", defaultextension=".csv",
            initialfile=f"공기어_{self.target.get().strip()}.csv",
            filetypes=[("CSV (엑셀에서 열기)", "*.csv")])
        if not p:
            return
        try:
            with open(p, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(["순위", "공기어", "공기빈도", "전체빈도", "PMI", "t-score", "Log-likelihood"])
                for i, (word, o11, freq, pmi, t, ll) in enumerate(self.rows, 1):
                    w.writerow([i, word, o11, freq, round(pmi, 4), round(t, 4), round(ll, 4)])
            self.status.set(f"저장했습니다: {p}")
        except OSError as e:
            messagebox.showerror(APP_TITLE, f"저장하지 못했습니다.\n{e}")


def main():
    try:  # 윈도우에서 글자가 흐릿하게 보이는 것을 방지
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass
    App().mainloop()


if __name__ == "__main__":
    main()
