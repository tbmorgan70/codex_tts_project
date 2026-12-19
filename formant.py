"""Launch Formant on loopback, optionally opening the system browser."""
import json
import sys
from threading import Thread
import time
import urllib.request
import webbrowser
import uvicorn

from studio.app import app, URL, PORT


def running():
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
                URL + "/api/health", timeout=.4) as response:
            return json.load(response).get("application") == "Formant"
    except (OSError, ValueError, AttributeError):
        return False


def open_when_ready():
    for _ in range(30):
        if running():
            webbrowser.open(URL)
            return
        time.sleep(.2)


if __name__ == "__main__":
    if "--stop" in sys.argv:
        if running():
            request = urllib.request.Request(URL + "/api/stop", data=b"", headers={"X-Formant":"1"})
            try:
                urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=3).close()
                print("Stopping Formant.")
            except urllib.error.HTTPError:
                sys.exit("Finish or cancel the current render in Formant before stopping it.")
        else:
            print("Formant is already stopped.")
    elif running():
        print("Formant is already running at " + URL)
        if "--open" in sys.argv:
            open_when_ready()
    else:
        if "--open" in sys.argv:
            Thread(target=open_when_ready, daemon=True).start()
        config = uvicorn.Config(app, host="127.0.0.1", port=PORT, access_log=False, proxy_headers=False)
        app.state.server = uvicorn.Server(config)
        app.state.server.run()
