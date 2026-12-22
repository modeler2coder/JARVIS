"""The AI part: talks to Claude and runs approved commands."""
import platform
import subprocess

import anthropic

import config

TOOLS = [{
    "name": "run_command",
    "description": f"Run a shell command on the user's {platform.system()} computer.",
    "input_schema": {"type": "object",
                     "properties": {"command": {"type": "string"}},
                     "required": ["command"]},
}]


class Brain:
    def __init__(self, approve):
        self.approve = approve      # function(command) -> True/False
        self.history = []
        self.client = None

    def run(self, command):
        if not self.approve(command):
            return "User declined."
        try:
            r = subprocess.run(command, shell=True, capture_output=True,
                               stdin=subprocess.DEVNULL,
                               text=True, errors="replace", timeout=60)
        except subprocess.TimeoutExpired:
            return "Timed out."
        return (r.stdout + r.stderr)[-4000:] or f"Exit code {r.returncode}"

    def ask(self, text):
        if self.client is None:
            self.client = anthropic.Anthropic()
        checkpoint = len(self.history)
        self.history.append({"role": "user", "content": text})
        try:
            for _ in range(10):     # cap on tool rounds
                reply = self.client.messages.create(
                    model=config.AI_MODEL, max_tokens=2000,
                    system="You are Jarvis. Be brief; replies are spoken aloud.",
                    tools=TOOLS, messages=self.history)
                if not reply.content:
                    break
                self.history.append({"role": "assistant", "content": reply.content})
                calls = [b for b in reply.content if b.type == "tool_use"]
                if not calls:
                    return " ".join(b.text for b in reply.content if b.type == "text")
                self.history.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": c.id,
                     "content": self.run(c.input.get("command", ""))} for c in calls]})
        except Exception:
            del self.history[checkpoint:]
            raise
        del self.history[checkpoint:]
        return "Sorry, I couldn't finish that."
