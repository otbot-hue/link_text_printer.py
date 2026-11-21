# link-text-printer

Upload a text file to [dpaste](https://dpaste.com/) and get a short link you
can paste anywhere.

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

Pass a file and the short link is printed:

```bash
python share_text.py my_notes.txt
```

Read the text from a pipe instead of a file:

```bash
python share_text.py -
cat my_notes.txt | python share_text.py -
```

Run it without arguments to pick a file in a dialog. In that mode the link is
also copied to your clipboard and shown in a message box, so it is not lost
when the window closes:

```bash
python share_text.py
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
2. `shorten()` generates a readable alias such as `river_panda90` and tries,
   in order:
   - TinyURL with the custom alias
   - TinyURL with a random name
   - is.gd
   - v.gd

   TinyURL is preferred because it redirects straight to the file, while
   is.gd and v.gd show a warning page first. If a custom alias is taken or a
   service fails, the next one is tried; after three rounds the direct dpaste
   link is returned.
3. In GUI mode the result is copied to the clipboard and shown in a message
   box. Errors are shown there too.

## Exit codes

| Code | Meaning                                      |
| ---- | -------------------------------------------- |
| `0`  | Success                                      |
| `1`  | The file could not be read or the upload failed |
| `2`  | No file was selected in the dialog           |

## Notes

- Uploads are **public** and expire after 30 days. Do not share secrets.
- The uploaded text is stored as plain text; the `.txt` link returns it
  unchanged.
- A custom short name may already be taken. That is not an error: the script
  retries with a new alias, and falls back to a random TinyURL name or the
  dpaste link.
