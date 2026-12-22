"""Jarvis desktop app. Run: python app.py"""
import math
import os
import queue
import random
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox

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
from brain import Brain, warm_up

HERE = os.path.dirname(os.path.abspath(__file__))
BG = "#08111c"


def command_after_wake_word(text):
    """None if the wake word wasn't said, otherwise whatever came with it."""
    low = text.lower()
    for word in config.WAKE_WORDS:
        match = re.search(r"\b" + word + r"\b", low)
        if match:
            after = text[match.end():].strip(" ,.!?")
            before = text[:match.start()].strip(" ,.!?")
            if before.lower() in ("", "hey", "hi", "ok", "okay", "yo"):
                return after
            return (before + " " + after).strip()
    return None


class App:
    def __init__(self, root):
        self.root = root
        self.jobs = queue.Queue()      # work sent to the UI thread
        self.brain = Brain(self.approve)
        self.busy = False
        self.muted = False
        self.stop_listening = threading.Event()
        self.turn = threading.Lock()     # one request at a time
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
        self.button = tk.Button(root, text="Mute mic", command=self.toggle)
        self.button.pack(pady=12)
        self.animate()
        threading.Thread(target=self.listen_forever, daemon=True).start()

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
        self.muted = not self.muted
        if self.muted:
            self.stop_listening.set()
        else:
            self.stop_listening.clear()
        self.button.configure(text="Unmute mic" if self.muted else "Mute mic")
        self.status.configure(text="Muted" if self.muted else 'Say "Jarvis"')

    def log_later(self, who, text):
        self.jobs.put(lambda: self.say_in_log(who, text))

    def fail(self, error):
        self.log_later("Error", f"{type(error).__name__}: {error}")

    def listen_forever(self):
        try:
            self.set_status("Starting up, please wait...")
            audio.load()
            warm_up()
            self.log_later("Jarvis", 'Ready. Say "Jarvis" and then your request.')
        except Exception as error:
            self.fail(error)
        awake_until = 0.0
        while True:
            if self.muted or self.busy:
                time.sleep(0.1)
                continue
            try:
                self.set_status('Say "Jarvis"')
                self.stop_listening.clear()
                samples = audio.hear(self.stop_listening)
                if samples is None:
                    continue
                self.set_status("Transcribing...")
                text = audio.transcribe(samples)
                if not text:
                    continue
                command = command_after_wake_word(text)
                if command is None:
                    if time.time() > awake_until:
                        self.log_later("Ignored (no wake word)", text)
                        continue
                    command = text
                if not command:
                    self.busy = True
                    try:
                        audio.speak("Yes?")
                    finally:
                        self.busy = False
                    awake_until = time.time() + 8
                    continue
                awake_until = 0.0
                self.handle(command)
            except Exception as error:
                self.fail(error)
                time.sleep(3)

    def send_typed(self, _event):
        text = self.entry.get().strip()
        if text and not self.busy:
            self.entry.delete(0, "end")
            self.busy = True
            self.stop_listening.set()
            threading.Thread(target=self.handle, args=(text,), daemon=True).start()

    def handle(self, text):
        with self.turn:
            self.busy = True
            try:
                self.log_later("You", text)
                self.set_status("Thinking...")
                answer = self.brain.ask(text)
                self.log_later("Jarvis", answer)
                self.set_status("Speaking...")
                audio.speak(answer)
            except Exception as error:
                self.fail(error)
            finally:
                self.busy = False


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
