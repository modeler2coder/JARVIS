"""Microphone, speech-to-text and speech output. `level` drives the wave display."""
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
_chunks = []
_stream = None
_stt = None


def _measure(block):
    global level
    level = min(1.0, float(np.sqrt(np.mean(block ** 2))) * 6)


def start_recording():
    global _stream
    _chunks.clear()

    def callback(data, frames, time, status):
        _chunks.append(data.copy())
        _measure(data)

    _stream = sd.InputStream(samplerate=16000, channels=1, dtype="float32",
                             device=config.MIC, callback=callback)
    _stream.start()


def stop_recording():
    global _stream, level
    _stream.stop()
    _stream.close()
    _stream = None
    level = 0.0
    return np.concatenate(_chunks).flatten() if _chunks else np.zeros(0, "float32")


def transcribe(samples):
    global _stt
    if samples.size == 0:
        return ""
    if _stt is None:
        from faster_whisper import WhisperModel
        _stt = WhisperModel(config.STT_MODEL, compute_type="int8")
    segments, _ = _stt.transcribe(samples, vad_filter=True)
    return " ".join(s.text.strip() for s in segments)


def speak(text):
    global level
    if not text.strip():
        return
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "reply.wav")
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
    import pyttsx3
    print("AUDIO DEVICES\n", sd.query_devices())
    print("\nVOICES")
    for i, voice in enumerate(pyttsx3.init().getProperty("voices")):
        print(i, voice.name)
