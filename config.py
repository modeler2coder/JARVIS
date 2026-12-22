# Customize Jarvis here
MIC = None                  # input device number, None = default
SPEAKER = None              # output device number, None = default
VOICE = "en-GB-SoniaNeural" # British female
RATE = "+10%"               # speaking speed
STT_MODEL = "tiny.en"       # "base.en" is more accurate but slower
AI_MODEL = "qwen3:1.7b"     # "qwen3:4b" is smarter but slower
SENSITIVITY = 0.012         # lower = picks up quieter speech
WAKE_WORDS = ("jarvis", "jervis", "jarvus")
COLOR = "#38d9ff"           # wave colour
