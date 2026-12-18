# Recording W2 and W3 ([YOU], TASKS T0.3)

Run on an always-on machine with this repo and `uv sync` done. The cloud sandbox cannot do this:
it is temporary and cannot reach the stream hosts.

## One-time setup
```bash
python -c "import secrets; print(secrets.token_hex(32))" > ~/.pace_salt && chmod 600 ~/.pace_salt
```
Keep this salt for the whole study and never commit it. Hashes made with a different salt do not
match, and the recorders refuse to resume a recording with another salt.

## Start (e.g. in two tmux windows)
```bash
PACE_UA_CONTACT=<email-or-url> uv run python -m ingest.wiki_recorder --salt-file ~/.pace_salt --hours 168 --out data/raw/wiki
```
```bash
uv run python -m ingest.bsky_recorder --salt-file ~/.pace_salt --hours 48 --out data/raw/bsky
```
Restarting the same command resumes (Last-Event-ID / Jetstream cursor). Files rotate hourly.

## After recording
```bash
uv run python -m ingest.recorded_prepare W2 data/raw/wiki --key wiki --finalize-parts
```
```bash
uv run python -m ingest.recorded_prepare W3 data/raw/bsky --key like_subject --finalize-parts
```
Run once per candidate key for Gate G0 (`wiki_title`, `hashtag`). Copy `data/traces/*` to the
analysis machine; never commit them.
