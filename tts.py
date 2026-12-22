"""Turns a text file into an audio file. Runs in its own process."""
import config


def render(text_path, out_path):
    with open(text_path, encoding="utf-8") as f:
        text = f.read()
    try:
        import edge_tts          # natural online voice
        edge_tts.Communicate(text, config.VOICE, rate=config.RATE).save_sync(out_path)
    except Exception:
        offline(text, out_path)


def offline(text, out_path):
    import pyttsx3
    engine = pyttsx3.init()
    # British female voices that ship with Windows or macOS, if installed
    for voice in engine.getProperty("voices"):
        if any(n in voice.name.lower() for n in ("hazel", "susan", "kate", "serena")):
            engine.setProperty("voice", voice.id)
            break
    engine.save_to_file(text, out_path)
    engine.runAndWait()
