"""Turns a text file into a wav file. Runs in its own process."""
import pyttsx3

import config


def render(text_path, wav_path):
    with open(text_path, encoding="utf-8") as f:
        text = f.read()
    engine = pyttsx3.init()
    voices = engine.getProperty("voices")
    if voices:
        engine.setProperty("voice", voices[config.VOICE % len(voices)].id)
    engine.setProperty("rate", config.RATE)
    engine.save_to_file(text, wav_path)
    engine.runAndWait()
