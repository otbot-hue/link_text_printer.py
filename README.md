# link-text-printer

Upload text (or just shorten an existing link) and get a short URL you can
paste anywhere. Works the same way in **Jupyter**, **IDLE** and a normal
**command prompt**.

## Requirements

- Python 3.9+
- [`requests`](https://pypi.org/project/requests/)
- `tkinter` — only for the file picker and result popup; included with the
  standard Windows Python installer

```bash
pip install requests
```

If [`truststore`](https://pypi.org/project/truststore/) is installed, it is
used automatically to fix certificate/store problems.

## Usage

### Command prompt / terminal

Pass a file and the short link is printed:

```bash
python link_text_printer.py my_notes.txt
```

Upload a literal string:

```bash
python link_text_printer.py --text "hello world"
```

Shorten a link you already have (nothing is uploaded):

```bash
python link_text_printer.py --url "https://example.com/very/long/url"
```

Print the text behind a link you were given:

```bash
python link_text_printer.py --read "https://tinyurl.com/riverpanda90"
python link_text_printer.py "https://tinyurl.com/riverpanda90"   # same thing
```

Read the text from a pipe instead of a file:

```bash
python link_text_printer.py -
cat my_notes.txt | python link_text_printer.py -
```

### List and clean up your links

TinyURL has **no public API to list or delete anonymous links**, so every link
this script creates is recorded locally in
`~/.link_text_printer_links.json` (override with the
`LINK_TEXT_PRINTER_LINKS` environment variable). List them and check which are
still live:

```bash
python link_text_printer.py links
```

```text
Tracked links (C:\Users\you\.link_text_printer_links.json):

  #  created (UTC)         status       short link
  1  2026-12-07 15:03:27   active       https://tinyurl.com/mangozebra14
     -> https://dpaste.com/5XGX3E37K.txt
  2  2026-12-07 15:03:40   expired      https://tinyurl.com/maplestone82
     -> https://dpaste.com/doesnotexist999.txt

Total: 2  (active: 1, expired: 1)
```

- `active` — the short link resolves and the pasted text still exists.
- `expired` — the short link works but the dpaste target expired/was removed.
- `dead` — the short alias itself does not exist (for example, a typo).
- `unreachable` — the network check failed.

Remove entries you no longer want from the local list:

```bash
python link_text_printer.py links --delete 2   # forget entry #2
python link_text_printer.py links --prune      # forget active=False entries
```

Other options:

```bash
python link_text_printer.py links --no-check   # list without network checks
python link_text_printer.py links --json       # machine-readable output
python link_text_printer.py links --add https://tinyurl.com/old1 https://tinyurl.com/old2
```

`--add` imports links you created before tracking was added; their targets are
discovered automatically when the list is checked.

**Important:** `--delete` and `--prune` only update your local list. The
TinyURL alias itself cannot be deleted through the public API. Anonymous
TinyURL links do not expire, but the dpaste text behind them expires after 30
days, which is why old links show up as `expired`. To truly manage/delete
TinyURL links you must create them while signed in to a TinyURL account and use
the TinyURL dashboard.

Run it with no arguments to pick a file in a dialog. In that mode the link is
also copied to your clipboard and shown in a message box, so it is not lost
when the window closes:

```bash
python link_text_printer.py
```

### IDLE

Open `link_text_printer.py` and press **F5** (Run → Run Module). With no
arguments it opens the same file picker, and the result appears in a message
box and on your clipboard.

### Jupyter

The script detects a notebook and will not try to open a desktop file dialog
(which would appear on the wrong machine for a remote kernel). Import the
functions instead:

```python
from link_text_printer import share_text, share_file, shorten_url, print_link

share_text("hello world")                            # upload a string
share_file("notes.txt")                              # upload a file's contents
shorten_url("https://example.com/very/long/url")     # shorten a link
print_link("https://tinyurl.com/riverpanda90")       # print the text behind a link
```

Each function returns the short link (or the text, for `print_link`), so the
last line of a cell displays it:

```python
link = share_text("notes for the team")
print(link)
```

To read a shared link back and print everything in it:

```python
print_link("https://tinyurl.com/riverpanda90")
```

`read_link(url)` does the same without printing and returns the text as a
string:

```python
text = read_link("https://tinyurl.com/riverpanda90")
len(text)
```

### JupyterLite / browser-only Jupyter

In JupyterLite (Pyodide) the notebook runs inside the browser, so direct
requests to `dpaste.com` and `tinyurl.com` are blocked by CORS and fail with
`TypeError: Failed to fetch`. `read_link` and `print_link` detect this and
automatically retry through `r.jina.ai`, which sends CORS headers and follows
the short link:

```python
from link_text_printer import print_link
print_link("https://tinyurl.com/mangozebra14")
```

If the module is not available on that device, the same thing works with plain
Python:

```python
import requests

url = "https://tinyurl.com/mangozebra14"
text = requests.get("https://r.jina.ai/" + url, timeout=60).text
text = text.split("Markdown Content:\n", 1)[-1]   # drop r.jina.ai's header
print(text)
```

Creating a new link from JupyterLite is not supported, because uploading to
dpaste is blocked by CORS too. Create links from a terminal, IDLE, or a
normal (server-backed) Jupyter, then read them here.

You can also run the file in a notebook cell with arguments:

```python
%run link_text_printer.py --text "hello world"
```

Example output:

```text
Shortened using tinyurl
Direct link: https://dpaste.com/75XL4TBTY.txt
Your short link: https://tinyurl.com/riverpanda90
```

Progress and errors go to standard error; the links go to standard output.

## How it works

1. `upload_text()` normalizes line endings, posts the text to the dpaste API
   with a 30-day expiry and the `text` syntax, and appends `.txt` so the link
   serves the raw text.
2. `shorten_url()` generates a readable alias such as `river_panda90` and
   tries, in order:
   - TinyURL with the custom alias
   - TinyURL with a random name
   - is.gd
   - v.gd

   TinyURL is preferred because it redirects straight to the file, while
   is.gd and v.gd show a warning page first. If a custom alias is taken or a
   service fails, the next one is tried; after three rounds the original link
   is returned.
3. In GUI mode the result is copied to the clipboard and shown in a message
   box. Errors are shown there too.
4. `read_link()` fetches a link directly; if the request is blocked (for
   example by CORS inside JupyterLite), it retries through `r.jina.ai` and
   strips the reader's header, so the original text is printed unchanged.

The reusable functions are:

| Function | Purpose |
| --- | --- |
| `share_text(text)` | Upload a string, return its short link |
| `share_file(path)` | Read a file, upload it, return its short link |
| `upload_text(text)` | Upload a string, return the raw dpaste URL |
| `shorten_url(url)` | Shorten any `http(s)` URL |
| `read_link(url)` | Fetch a (short) link and return the text |
| `print_link(url)` | Fetch a (short) link and print the text |
| `load_links()` | Return the locally tracked links |
| `record_link(short, target, source)` | Add or update a tracked link |
| `check_link(short)` | Return `(status, resolved_url)` for a link |

Pass `verbose=True` to `share_text`, `share_file` or `shorten_url` to see
which shortener was used.

## Exit codes

| Code | Meaning                                      |
| ---- | -------------------------------------------- |
| `0`  | Success                                      |
| `1`  | The file could not be read, the upload failed, or the link could not be fetched |
| `2`  | No file was selected in the dialog           |
| `3`  | No arguments were given inside Jupyter       |

## Notes

- Uploads are **public** and expire after 30 days. Do not share secrets.
- The uploaded text is stored as plain text; the `.txt` link returns it
  unchanged.
- A custom short name may already be taken. That is not an error: the script
  retries with a new alias, and falls back to a random TinyURL name or the
  original link.
- Inside Jupyter, `python link_text_printer.py` style arguments are ignored
  unless the file was started with `%run`; use the imported functions.
