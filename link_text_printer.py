"""Upload a text file to dpaste and print a short link you can share.

Usage:
    python share_text.py FILE     # upload FILE and print the short link
    python share_text.py -        # read the text from stdin
    python share_text.py          # pick a file in a dialog (link is copied)
"""

import random
import re
import sys
from pathlib import Path

import requests

# --- SSL fix ---
try:
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass

TIMEOUT = 15  # seconds, for uploads
SHORT_TIMEOUT = 10  # seconds, per shortener attempt
HEADERS = {"User-Agent": "link-text-printer/1.0"}
EXPIRY_DAYS = 30

WORDS = ["blue", "tiger", "river", "maple", "cloud", "panda", "stone", "amber",
         "falcon", "mango", "coral", "ember", "lotus", "comet", "olive", "zebra"]


def upload_text(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    r = requests.post("https://dpaste.com/api/v2/",
                      data={"content": text, "expiry_days": EXPIRY_DAYS,
                            "syntax": "text"},
                      timeout=TIMEOUT, headers=HEADERS)
    r.raise_for_status()
    url = r.text.strip()
    if not url.startswith("http"):
        raise RuntimeError(f"dpaste returned an unexpected response: {url[:200]!r}")
    # dpaste returns the paste URL; .txt gives the raw text.
    return url if url.endswith(".txt") else url + ".txt"


def shorten(raw_url):
    """Return a short link for raw_url, or raw_url if every shortener fails."""

    # Each shortener is tried in order; the first one that works wins.
    def isgd(alias):
        s = requests.get("https://is.gd/create.php",
                         params={"format": "json", "url": raw_url,
                                 "shorturl": alias},
                         timeout=SHORT_TIMEOUT, headers=HEADERS).json()
        if "shorturl" not in s:
            raise RuntimeError(s.get("errormessage", "no shorturl in response"))
        return s["shorturl"]

    def vgd(alias):
        s = requests.get("https://v.gd/create.php",
                         params={"format": "json", "url": raw_url,
                                 "shorturl": alias},
                         timeout=SHORT_TIMEOUT, headers=HEADERS).json()
        if "shorturl" not in s:
            raise RuntimeError(s.get("errormessage", "no shorturl in response"))
        return s["shorturl"]

    def tinyurl(alias):
        r = requests.get("https://tinyurl.com/api-create.php",
                         # TinyURL does not accept underscores in aliases.
                         params={"url": raw_url, "alias": alias.replace("_", "")},
                         timeout=SHORT_TIMEOUT, headers=HEADERS)
        r.raise_for_status()
        link = r.text.strip()
        if not link.startswith("http"):
            raise RuntimeError(link[:200] or "empty response")
        return link

    def tinyurl_random():
        r = requests.get("https://tinyurl.com/api-create.php",
                         params={"url": raw_url},
                         timeout=SHORT_TIMEOUT, headers=HEADERS)
        r.raise_for_status()
        link = r.text.strip()
        if not link.startswith("http"):
            raise RuntimeError(link[:200] or "empty response")
        return link

    for attempt in range(3):
        alias = "_".join(random.sample(WORDS, 2)) + str(random.randint(10, 99))

        # TinyURL redirects straight to the file, while is.gd/v.gd show a
        # warning page first, so the direct shorteners are tried first.
        for name, fn in [("tinyurl", lambda: tinyurl(alias)),
                         ("tinyurl (random name)", tinyurl_random),
                         ("is.gd", lambda: isgd(alias)),
                         ("v.gd", lambda: vgd(alias))]:
            try:
                link = fn()
                if link.startswith("http"):
                    print(f"Shortened using {name}", file=sys.stderr)
                    return link
            except Exception as exc:
                print(f"{name} failed: {exc}; trying next...", file=sys.stderr)

        if attempt < 2:
            print("Trying again with a new alias...", file=sys.stderr)

    print("No shortener reachable. Using the dpaste link instead.", file=sys.stderr)
    return raw_url


def main(argv):
    args = argv[1:]
    if args and args[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0

    gui = not args
    root = None
    if gui:
        # --- File picker ---
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askopenfilename(
            title="Select your text file",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
        if not path:
            print("No file selected.")
            root.destroy()
            return 2
    else:
        path = args[0]

    def fail(message, code=1):
        """Report an error to the console and, in GUI mode, a message box."""
        print(message, file=sys.stderr)
        if root is not None:
            from tkinter import messagebox

            try:
                messagebox.showerror("share_text", message)
            except Exception:
                pass
        return code

    # --- Read the text ---
    try:
        if path == "-":
            text = sys.stdin.read()
        else:
            # Read bytes first so a BOM or odd encoding does not crash.
            text = Path(path).expanduser().read_bytes().decode(
                "utf-8-sig", errors="replace")
    except OSError as exc:
        return fail(f"Could not read {path}: {exc}")

    if not text.strip():
        return fail("The selection is empty; nothing to upload.")

    # --- Upload and shorten ---
    try:
        raw_url = upload_text(text)
    except requests.RequestException as exc:
        return fail(f"Could not upload the text: {exc}")
    except RuntimeError as exc:
        return fail(str(exc))

    print("Direct link:", raw_url)
    link = shorten(raw_url)
    print("Your short link:", link)

    if root is not None:
        from tkinter import messagebox

        try:
            root.clipboard_clear()
            root.clipboard_append(link)
            root.update()
            note = "\n\nThe link is also on your clipboard."
        except Exception:
            note = ""
        messagebox.showinfo("Short link", link + note)
        root.destroy()

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv))
    except KeyboardInterrupt:
        sys.exit(130)
    except BrokenPipeError:
        # The reader on the other end of a pipe went away; nothing to report.
        sys.exit(0)
