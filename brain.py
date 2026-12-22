"""The AI part: talks to a free local model in Ollama and runs approved commands."""
import json
import platform
import subprocess
import urllib.error
import urllib.request

import config

URL = "http://localhost:11434/api/chat"

SYSTEM = {"role": "system",
          "content": "You are Jarvis. Be brief; replies are spoken aloud."}
TOOLS = [{"type": "function", "function": {
    "name": "run_command",
    "description": f"Run a shell command on the user's {platform.system()} computer.",
    "parameters": {"type": "object",
                   "properties": {"command": {"type": "string"}},
                   "required": ["command"]},
}}]


def chat(messages):
    body = json.dumps({"model": config.AI_MODEL, "keep_alive": "30m", "messages": [SYSTEM] + messages,
                       "tools": TOOLS, "stream": False, "think": False}).encode()
    request = urllib.request.Request(URL, body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            return json.load(response)["message"]
    except urllib.error.HTTPError as error:
        raise RuntimeError(error.read().decode(errors="replace")) from None
    except urllib.error.URLError:
        raise RuntimeError("Can't reach Ollama. Is it installed and running?") from None


def warm_up():
    """Load the model now so the first answer is not slow."""
    chat([{"role": "user", "content": "hi"}])


class Brain:
    def __init__(self, approve):
        self.approve = approve      # function(command) -> True/False
        self.history = []

    def run(self, command):
        if not self.approve(command):
            return "User declined."
        try:
            r = subprocess.run(command, shell=True, capture_output=True,
                               stdin=subprocess.DEVNULL, text=True,
                               errors="replace", timeout=60)
        except subprocess.TimeoutExpired:
            return "Timed out."
        return (r.stdout + r.stderr)[-4000:] or f"Exit code {r.returncode}"

    def ask(self, text):
        checkpoint = len(self.history)
        self.history.append({"role": "user", "content": text})
        try:
            for _ in range(10):     # cap on tool rounds
                message = chat(self.history)
                self.history.append(message)
                calls = message.get("tool_calls")
                if not calls:
                    return message.get("content", "")
                for call in calls:
                    command = call["function"]["arguments"].get("command", "")
                    self.history.append({"role": "tool", "tool_name": "run_command",
                                         "content": self.run(command)})
        except Exception:
            del self.history[checkpoint:]
            raise
        del self.history[checkpoint:]
        return "Sorry, I couldn't finish that."
