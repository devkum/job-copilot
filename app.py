"""
app.py: starts Job Copilot. Double-click start.bat, or run:

    python app.py

It starts a small web server on this PC and opens the app in your browser. Keep the black window open while you use
the app. Closing it stops the app.
"""

import socket
import threading
import webbrowser

import uvicorn

import config

ADDRESS = f"http://localhost:{config.PORT}"


def already_running() -> bool:
    with socket.socket() as door:
        return door.connect_ex(("127.0.0.1", config.PORT)) == 0


def main() -> None:
    if already_running():
        print(f"Something is already running at {ADDRESS}, probably Job Copilot in another window.\n"
              "To start it again, for example after an update, close that window first.")
        webbrowser.open(ADDRESS)
        return
    print(f"Job Copilot is starting at {ADDRESS}\nClose this window to stop it.")
    threading.Timer(1.5, webbrowser.open, [ADDRESS]).start()
    # 127.0.0.1 is this PC itself. Other devices on your network can't open the app.
    uvicorn.run("api.server:app", host="127.0.0.1", port=config.PORT, log_level="warning")


if __name__ == "__main__":
    main()
