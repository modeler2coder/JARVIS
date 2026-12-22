"""Jarvis desktop app. Run: python app.py"""
import math
import os
import queue
import random
import sys
import threading
import tkinter as tk
from tkinter import messagebox, simpledialog

# a windowed app has no console; give libraries somewhere to print
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

if __name__ == "__main__" and sys.argv[1:2] == ["--tts"]:
    import tts
    tts.render(*sys.argv[2:4])
    sys.exit()

import audio
import config
from brain import Brain

HERE = os.path.dirname(os.path.abspath(__file__))
BG = "#08111c"
KEY_FILE = os.path.join(os.path.expanduser("~"), ".jarvis_key")


def load_key(root):
    """Ask for the API key once and remember it in the user's home folder."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return
    key = ""
    if os.path.exists(KEY_FILE):
        with open(KEY_FILE) as f:
            key = f.read().strip()
    if not key:
        key = (simpledialog.askstring("Jarvis", "Paste your Anthropic API key:",
                                      show="*", parent=root) or "").strip()
        if key:
            with open(KEY_FILE, "w") as f:
                f.write(key)
            os.chmod(KEY_FILE, 0o600)
    if key:
        os.environ["ANTHROPIC_API_KEY"] = key


class App:
    def __init__(self, root):
        self.root = root
        self.jobs = queue.Queue()      # work sent to the UI thread
        self.brain = Brain(self.approve)
        self.recording = self.busy = False
        self.phase = 0.0

        root.title("Jarvis")
        root.configure(bg=BG)
        root.geometry("520x640")
        self.icon = tk.PhotoImage(file=os.path.join(HERE, "icon.png"))
        root.iconphoto(True, self.icon)

        self.canvas = tk.Canvas(root, height=180, bg=BG, highlightthickness=0)
        self.canvas.pack(fill="x", padx=16, pady=(16, 0))
        self.status = tk.Label(root, text="Ready", bg=BG, fg=config.COLOR)
        self.status.pack()
        self.log = tk.Text(root, height=14, wrap="word", bg="#0e1b2b", fg="#dceefa",
                           relief="flat", state="disabled", padx=10, pady=10)
        self.log.pack(fill="both", expand=True, padx=16, pady=8)
        self.entry = tk.Entry(root)
        self.entry.pack(fill="x", padx=16)
        self.entry.bind("<Return>", self.send_typed)
        self.button = tk.Button(root, text="🎙 Talk", command=self.toggle)
        self.button.pack(pady=12)
        self.animate()

    # ---- display ----
    def animate(self):
        while not self.jobs.empty():
            self.jobs.get()()
        c = self.canvas
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        self.phase += 0.25
        bars = 48
        for i in range(bars):
            shape = math.sin(math.pi * (i + 0.5) / bars)
            wobble = 0.55 + 0.45 * math.sin(self.phase + i * 0.7) * random.uniform(0.6, 1)
            size = 2 + audio.level * shape * abs(wobble) * h * 0.48
            x = (i + 0.5) * w / bars
            c.create_line(x, h / 2 - size, x, h / 2 + size,
                          fill=config.COLOR, width=4, capstyle="round")
        self.root.after(33, self.animate)

    def say_in_log(self, who, text):
        self.log.configure(state="normal")
        self.log.insert("end", f"{who}: {text}\n\n")
        self.log.configure(state="disabled")
        self.log.see("end")

    def set_status(self, text):
        self.jobs.put(lambda: self.status.configure(text=text))

    def approve(self, command):
        """Called from the worker thread; the dialog must open on the UI thread."""
        done, answer = threading.Event(), []

        def ask():
            try:
                answer.append(messagebox.askyesno(
                    "Allow this command?", command, default="no", parent=self.root))
                self.say_in_log("Command " + ("allowed" if answer[0] else "denied"), command)
            finally:
                done.set()

        self.jobs.put(lambda: self.root.after(0, ask))
        done.wait()
        return bool(answer and answer[0])

    # ---- actions ----
    def toggle(self):
        if self.busy:
            return
        try:
            if not self.recording:
                audio.start_recording()
                self.recording = True
                self.button.configure(text="■ Stop")
                self.status.configure(text="Listening...")
            else:
                self.recording = False
                self.button.configure(text="🎙 Talk")
                self.start_work(samples=audio.stop_recording())
        except Exception as error:
            self.say_in_log("Error", error)

    def send_typed(self, _event):
        text = self.entry.get().strip()
        if text and not self.busy and not self.recording:
            self.entry.delete(0, "end")
            self.start_work(text=text)

    def start_work(self, text=None, samples=None):
        self.busy = True
        self.button.configure(state="disabled")
        threading.Thread(target=self.work, args=(text, samples), daemon=True).start()

    def work(self, text, samples):
        try:
            if text is None:
                self.set_status("Transcribing...")
                text = audio.transcribe(samples)
            if text:
                self.jobs.put(lambda t=text: self.say_in_log("You", t))
                self.set_status("Thinking...")
                answer = self.brain.ask(text)
                self.jobs.put(lambda: self.say_in_log("Jarvis", answer))
                self.set_status("Speaking...")
                audio.speak(answer)
        except Exception as error:
            message = f"{type(error).__name__}: {error}"
            self.jobs.put(lambda: self.say_in_log("Error", message))
        finally:
            self.busy = False
            self.jobs.put(lambda: self.button.configure(state="normal"))
            self.set_status("Ready")


if __name__ == "__main__":
    root = tk.Tk()
    load_key(root)
    App(root)
    root.mainloop()
