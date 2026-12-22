"""Microphone, speech-to-text and speech output. `level` drives the wave display."""
import collections
import os
import subprocess
import sys
import tempfile

import numpy as np
import sounddevice as sd
import soundfile as sf

import config

HERE = os.path.dirname(os.path.abspath(__file__))
level = 0.0          # current loudness, 0..1
_stt = None


def _measure(block):
    global level
    level = min(1.0, float(np.sqrt(np.mean(block ** 2))) * 6)


def hear(stop):
    """Wait for someone to say something and return it, or None if `stop` is set."""
    global level
    size = 800                                   # 50 ms at 16 kHz
    before = collections.deque(maxlen=6)         # keeps the start of the first word
    speech, quiet, floor = [], 0, config.SENSITIVITY / 3
    with sd.InputStream(samplerate=16000, channels=1, dtype="float32",
                        device=config.MIC, blocksize=size) as stream:
        while not stop.is_set():
            block, _ = stream.read(size)
            loud = float(np.sqrt(np.mean(block ** 2)))
            _measure(block)
            talking = loud > max(config.SENSITIVITY, floor * 3)
            if not speech:
                before.append(block.copy())
                if talking:
                    speech = list(before)
                else:
                    floor = floor * 0.95 + loud * 0.05
                continue
            speech.append(block.copy())
            quiet = 0 if talking else quiet + 1
            if quiet >= 14 or len(speech) >= 300:  # 0.7 s pause, or 15 s long
                level = 0.0
                return np.concatenate(speech).flatten()
    level = 0.0
    return None


def load():
    global _stt
    if _stt is None:
        from faster_whisper import WhisperModel
        _stt = WhisperModel(config.STT_MODEL, compute_type="int8")


def transcribe(samples):
    load()
    segments, _ = _stt.transcribe(samples, vad_filter=True, beam_size=1,
                                  language="en", initial_prompt="Jarvis.")
    return " ".join(s.text.strip() for s in segments)


def speak(text):
    global level
    if not text.strip():
        return
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "reply.mp3")
        text_path = os.path.join(folder, "reply.txt")
        with open(text_path, "w", encoding="utf-8") as f:
            f.write(text)
        # separate process: the voice engine is unreliable off the main thread
        command = [sys.executable]
        if not getattr(sys, "frozen", False):
            command.append(os.path.join(HERE, "app.py"))
        subprocess.run(command + ["--tts", text_path, path], check=True, timeout=120)
        data, rate = sf.read(path, dtype="float32", always_2d=True)
    position = 0

    def callback(out, frames, time, status):
        nonlocal position
        block = data[position:position + frames]
        out[:len(block)] = block
        out[len(block):] = 0
        position += frames
        if len(block):
            _measure(block)
        if len(block) < frames:
            raise sd.CallbackStop

    with sd.OutputStream(samplerate=rate, channels=data.shape[1],
                         device=config.SPEAKER, callback=callback) as stream:
        while stream.active:
            sd.sleep(50)
    level = 0.0


if __name__ == "__main__":
    print(sd.query_devices())
