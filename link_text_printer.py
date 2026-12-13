"""Share text (or any link) and get a short URL.

Works the same way in Jupyter, IDLE and a normal command prompt.

Command line:
    python link_text_printer.py FILE          # upload FILE, print a short link
    python link_text_printer.py -             # read the text from stdin
    python link_text_printer.py --text "..."  # upload a literal string
    python link_text_printer.py --url URL     # just shorten an existing URL
    python link_text_printer.py --read URL    # print the text behind a link
    python link_text_printer.py LINK          # same as --read
    python link_text_printer.py links         # list tracked links + status
    python link_text_printer.py links --prune # forget expired/dead links
    python link_text_printer.py               # pick a file in a dialog (cmd/IDLE)

From Jupyter (or any Python code):
    from link_text_printer import share_text, share_file, shorten_url, print_link

    share_text("hello world")          # -> short link for the uploaded text
    share_file("notes.txt")            # -> short link for a file's contents
    shorten_url("https://example.com/very/long/url")   # -> short link
    print_link("https://tinyurl.com/abc123")           # -> prints the text

Every short link you create is recorded locally (see LINKS_FILE below), because
TinyURL's public API cannot list or delete anonymous links. Use the `links`
command to see which tracked links are still active or have expired.
"""

import json
import os
import random
import sys
from datetime import datetime, timezone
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
LINKS_FILE = Path.home() / ".link_text_printer_links.json"

WORDS = ["blue", "tiger", "river", "maple", "cloud", "panda", "stone", "amber",
         "falcon", "mango", "coral", "ember", "lotus", "comet", "olive", "zebra"]

__all__ = ["upload_text", "shorten_url", "share_text", "share_file",
           "read_link", "print_link", "load_links", "record_link",
           "check_link", "main"]


def _log(message):
    """Progress messages go to stderr so stdout stays just the links."""
    print(message, file=sys.stderr)


def in_notebook():
    """True when running inside a Jupyter/IPython kernel (not a plain shell)."""
    try:
        from IPython import get_ipython

        shell = get_ipython()
    except Exception:
        return False
    return shell is not None and shell.__class__.__name__ == "ZMQInteractiveShell"


def _looks_like_our_argv(argv):
    """True if argv[0] is this script, not an IPython kernel launcher."""
    if not argv:
        return False
    try:
        return Path(argv[0]).name.lower() == Path(__file__).name.lower()
    except Exception:
        return False


# --- local link tracking -------------------------------------------------
# TinyURL has no public API for listing or deleting anonymous links, so we
# keep our own list. Set LINK_TEXT_PRINTER_LINKS to use a different file.

def _links_path():
    return Path(os.environ.get("LINK_TEXT_PRINTER_LINKS", LINKS_FILE))


def load_links():
    """Return the list of recorded links (empty list if the file is missing)."""
    try:
        data = json.loads(_links_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def save_links(entries):
    path = _links_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(entries, indent=2), encoding="utf-8")
    except OSError as exc:
        _log(f"Could not save the link list ({path}): {exc}")


def record_link(short_url, target_url, source=None):
    """Record a created short link, replacing any earlier entry for it."""
    entries = [e for e in load_links() if e.get("short_url") != short_url]
    entries.append({
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "short_url": short_url,
        "target_url": target_url,
        "source": source,
    })
    save_links(entries)
    return entries


def check_link(short_url):
    """Return (status, resolved_url) for a tracked link.

    status is one of: active, expired, dead, unreachable.
    """
    try:
        r = requests.get(short_url, timeout=SHORT_TIMEOUT, headers=HEADERS,
                         stream=True, allow_redirects=True)
        code, final = r.status_code, r.url
        r.close()
    except Exception:
        return "unreachable", None

    if code in (404, 410):
        # Redirected somewhere that is gone -> the paste expired.
        if final.rstrip("/") == short_url.rstrip("/"):
            return "dead", None
        return "expired", final
    if code < 400:
        return "active", final
    return "unreachable", final


def cmd_links(args):
    """Print tracked links and their status; optionally prune or delete."""
    entries = load_links()
    check = "--no-check" not in args
    prune = "--prune" in args
    as_json = "--json" in args
    if prune:
        check = True  # pruning without probing statuses would remove everything

    delete = None
    add = []
    for i, arg in enumerate(args):
        if arg in ("--delete", "-d") and i + 1 < len(args):
            try:
                delete = int(args[i + 1])
            except ValueError:
                _log("--delete needs a number, e.g. --delete 3")
                return 1
        elif arg in ("--add", "-a"):
            add = [a for a in args[i + 1:] if a.startswith(("http://", "https://"))]

    if add:
        for url in add:
            record_link(url, None, source="imported")
        entries = load_links()
        print(f"Added {len(add)} link(s) to the local list.")

    if delete is not None:
        if not 1 <= delete <= len(entries):
            _log(f"No link #{delete}; the list has {len(entries)} entry(ies).")
            return 1
        removed = entries.pop(delete - 1)
        save_links(entries)
        print(f"Removed #{delete} from the local list: {removed.get('short_url')}")
        print("Note: this only forgets the entry; the TinyURL alias itself "
              "cannot be deleted through the public API.")
        return 0

    rows = []
    for entry in entries:
        status, resolved = ("not checked", entry.get("target_url"))
        if check:
            status, resolved = check_link(entry["short_url"])
        rows.append({**entry, "status": status, "resolved": resolved})

    if as_json:
        print(json.dumps(rows, indent=2))
    else:
        if not rows:
            print(f"No tracked links yet. The list is kept at {_links_path()}")
            return 0

        print(f"Tracked links ({_links_path()}):\n")
        print(f"{'#':>3}  {'created (UTC)':<20}  {'status':<11}  short link")
        for i, row in enumerate(rows, 1):
            created = (row.get("created_at") or "")[:19].replace("T", " ")
            print(f"{i:>3}  {created:<20}  {row['status']:<11}  {row['short_url']}")
            target = row.get("target_url") or row.get("resolved")
            if target and target != row["short_url"]:
                print(f"     -> {target}")

    counts = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    summary = ", ".join(f"{k}: {v}" for k, v in sorted(counts.items()))
    if not as_json:
        print(f"\nTotal: {len(rows)}" + (f"  ({summary})" if summary else ""))

    if prune:
        keep = [entry for entry, row in zip(entries, rows)
                if row["status"] == "active"]
        removed = len(entries) - len(keep)
        save_links(keep)
        print(f"Pruned {removed} inactive link(s) from the local list.")
        print("Note: pruning only updates the local list; TinyURL aliases "
              "cannot be deleted through the public API.")

    return 0


def upload_text(text):
    """Upload text to dpaste and return the raw .txt URL."""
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


def shorten_url(raw_url, verbose=False):
    """Return a short link for raw_url, or raw_url if every shortener fails."""

    if not raw_url.startswith(("http://", "https://")):
        raise ValueError("shorten_url() needs a URL starting with http:// or https://")

    def report(message):
        if verbose:
            _log(message)

    # Each shortener is tried in order; the first one that works wins.
    def isgd(alias):
        params = {"format": "json", "url": raw_url}
        if alias:
            params["shorturl"] = alias
        s = requests.get("https://is.gd/create.php", params=params,
                         timeout=SHORT_TIMEOUT, headers=HEADERS).json()
        if "shorturl" not in s:
            raise RuntimeError(s.get("errormessage", "no shorturl in response"))
        return s["shorturl"]

    def vgd(alias):
        params = {"format": "json", "url": raw_url}
        if alias:
            params["shorturl"] = alias
        s = requests.get("https://v.gd/create.php", params=params,
                         timeout=SHORT_TIMEOUT, headers=HEADERS).json()
        if "shorturl" not in s:
            raise RuntimeError(s.get("errormessage", "no shorturl in response"))
        return s["shorturl"]

    def tinyurl(alias):
        params = {"url": raw_url}
        if alias:
            # TinyURL does not accept underscores in aliases.
            params["alias"] = alias.replace("_", "")
        r = requests.get("https://tinyurl.com/api-create.php", params=params,
                         timeout=SHORT_TIMEOUT, headers=HEADERS)
        r.raise_for_status()
        link = r.text.strip()
        if not link.startswith("http"):
            raise RuntimeError(link[:200] or "empty response")
        return link

    def tinyurl_random():
        return tinyurl(None)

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
                    report(f"Shortened using {name}")
                    return link
            except Exception as exc:
                report(f"{name} failed: {exc}; trying next...")

        if attempt < 2:
            report("Trying again with a new alias...")

    report("No shortener reachable. Using the original link instead.")
    return raw_url


def share_text(text, verbose=False, source=None):
    """Upload text and return a short link. Empty text raises ValueError."""
    if not text.strip():
        raise ValueError("The text is empty; nothing to upload.")
    raw_url = upload_text(text)
    if verbose:
        _log(f"Direct link: {raw_url}")
    link = shorten_url(raw_url, verbose=verbose)
    if link != raw_url:
        record_link(link, raw_url, source=source)
    return link


def share_file(path, verbose=False):
    """Read a file (UTF-8 with BOM tolerance) and return a short link."""
    text = Path(path).expanduser().read_bytes().decode("utf-8-sig",
                                                       errors="replace")
    return share_text(text, verbose=verbose, source=str(path))


def _strip_reader_wrapper(text):
    """Drop the header r.jina.ai adds around the page it fetched."""
    marker = "Markdown Content:\n"
    idx = text.find(marker)
    if text.startswith("Title:") and idx != -1:
        return text[idx + len(marker):]
    return text


def read_link(url, verbose=False):
    """Fetch the text behind a (short) link and return it as a string.

    Browsers (JupyterLite / Pyodide) block cross-origin requests to dpaste and
    TinyURL, so if the direct fetch fails we retry through r.jina.ai, which
    sends CORS headers and follows the short link for us.
    """
    if not url.startswith(("http://", "https://")):
        raise ValueError("read_link() needs a URL starting with http:// or https://")

    try:
        r = requests.get(url, timeout=TIMEOUT, headers=HEADERS)
        r.raise_for_status()
        # Our uploads are UTF-8; fall back to UTF-8 when the server omits a charset.
        if not r.encoding:
            r.encoding = "utf-8"
        if verbose:
            _log(f"Read {len(r.content)} bytes from {r.url}")
        return r.text
    except requests.HTTPError:
        # A real HTTP error (404, 429, ...): the link itself is the problem.
        raise
    except Exception as exc:
        if verbose:
            _log(f"Direct fetch failed ({exc}); trying r.jina.ai ...")
        r = requests.get("https://r.jina.ai/" + url, timeout=TIMEOUT * 2,
                         headers=HEADERS)
        r.raise_for_status()
        if not r.encoding:
            r.encoding = "utf-8"
        if verbose:
            _log(f"Read {len(r.content)} bytes via r.jina.ai")
        return _strip_reader_wrapper(r.text)


def print_link(url, verbose=False):
    """Fetch the text behind a (short) link, print it, and return it."""
    text = read_link(url, verbose=verbose)
    print(text, end="" if text.endswith("\n") else "\n")
    return text


def main(argv=None):
    argv = sys.argv if argv is None else argv
    args = list(argv[1:])

    if args and args[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0

    # --- List tracked links ---
    if args and args[0] in ("links", "list", "--links"):
        return cmd_links(args[1:])

    # --- Shorten an existing URL, without uploading anything ---
    if args and args[0] == "--url":
        if len(args) < 2:
            _log("--url needs a URL, e.g. --url https://example.com/long")
            return 1
        try:
            link = shorten_url(args[1], verbose=True)
        except ValueError as exc:
            _log(str(exc))
            return 1
        print("Your short link:", link)
        if link != args[1]:
            record_link(link, args[1], source="url")
        return 0

    # --- Print the text behind an existing (short) link ---
    if args and (args[0] == "--read" or
                 args[0].startswith(("http://", "https://"))):
        if args[0] == "--read":
            if len(args) < 2:
                _log("--read needs a URL, e.g. --read https://tinyurl.com/abc123")
                return 1
            url = args[1]
        else:
            url = args[0]
        try:
            print_link(url, verbose=True)
        except (ValueError, requests.RequestException) as exc:
            _log(f"Could not read {url}: {exc}")
            return 1
        return 0

    gui = False
    root = None

    def fail(message, code=1):
        """Report an error to the console and, in GUI mode, a message box."""
        _log(message)
        if root is not None:
            from tkinter import messagebox

            try:
                messagebox.showerror("link-text-printer", message)
            except Exception:
                pass
        return code

    # --- Get the text to upload ---
    if args and args[0] == "--text":
        text = " ".join(args[1:])
    elif args:
        path = args[0]
        try:
            if path == "-":
                if in_notebook():
                    _log("stdin is not available in Jupyter; use share_text().")
                    return 1
                text = sys.stdin.read()
            else:
                # Read bytes first so a BOM or odd encoding does not crash.
                text = Path(path).expanduser().read_bytes().decode(
                    "utf-8-sig", errors="replace")
        except OSError as exc:
            return fail(f"Could not read {path}: {exc}")
    else:
        # No arguments: a file dialog only makes sense outside a notebook.
        if in_notebook():
            _log(
                "Jupyter detected. Import the functions instead:\n"
                "    from link_text_printer import (share_text, share_file,\n"
                "                                   shorten_url, print_link)\n"
                "    share_text('hello world')\n"
                "    share_file('notes.txt')\n"
                "    shorten_url('https://example.com/long/url')\n"
                "    print_link('https://tinyurl.com/abc123')\n"
                "Or run it from a terminal: python link_text_printer.py FILE"
            )
            return 3

        import tkinter as tk
        from tkinter import filedialog

        gui = True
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
        try:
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
    link = shorten_url(raw_url, verbose=True)
    print("Your short link:", link)
    if link != raw_url:
        if args and args[0] == "--text":
            source = "text"
        elif args and args[0] == "-":
            source = "stdin"
        else:
            source = str(path)
        record_link(link, raw_url, source=source)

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
    # When a notebook runs this file, sys.argv belongs to the kernel, so only
    # treat it as a command line when argv[0] is actually this script.
    if in_notebook() and not _looks_like_our_argv(sys.argv):
        _log(
            "Jupyter detected. Use the functions instead:\n"
            "    from link_text_printer import (share_text, share_file,\n"
            "                                   shorten_url, print_link)"
        )
    else:
        try:
            raise SystemExit(main(sys.argv))
        except KeyboardInterrupt:
            sys.exit(130)
        except BrokenPipeError:
            # The reader on the other end of a pipe went away; nothing to report.
            sys.exit(0)
