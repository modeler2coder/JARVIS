# Jarvis

A desktop voice assistant that can run commands on your computer, after you approve each one.

## Get the app
1. Open the **Actions** tab of this repository and click the newest **Build Jarvis** run.
2. Under **Artifacts**, download **Jarvis-Windows** or **Jarvis-macOS** and unzip it.
3. Open Jarvis. On first launch, paste your Anthropic API key (usage is paid).

The builds are unsigned. Windows: **More info > Run anyway**.
Mac: try to open it, then **System Settings > Privacy & Security > Open Anyway**.

## Run from source
    pip install -r requirements.txt
    python app.py

Settings are in `config.py` (a change means a new build). `python audio.py` lists devices and voices.
The API key is saved as plain text in `.jarvis_key` in your home folder. Never upload it.
