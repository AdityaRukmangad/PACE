#!/usr/bin/env bash
# Report the tools this project needs, with versions. Exit 1 if a required one is missing.
# Required: Java 17+, Maven, uv (Python 3.11 env). Optional: Node (dashboard), pdflatex (paper).
set -u
fail=0
check() {  # name, required(1/0), version command
  if command -v "$1" >/dev/null 2>&1; then
    printf "  ok        %-9s %s\n" "$1" "$(eval "$3" 2>&1 | grep -v "^Picked up" | head -1)"
  elif [ "$2" = 1 ]; then
    printf "  MISSING   %-9s (required)\n" "$1"; fail=1
  else
    printf "  missing   %-9s (optional)\n" "$1"
  fi
}
check java 1 "java -version"
check mvn 1 "mvn -v"
check uv 1 "uv --version"
check node 0 "node --version"
check pdflatex 0 "pdflatex --version"
if command -v java >/dev/null 2>&1; then
  v=$(java -version 2>&1 | grep -v "^Picked up" | head -1 | sed -E 's/.*"([0-9]+).*/\1/')
  [ "${v:-0}" -ge 17 ] 2>/dev/null || { echo "  Java 17+ needed (found $v)"; fail=1; }
fi
[ -f "$HOME/.pace_salt" ] && echo "  salt file present (needed only to record Bluesky/Wikimedia)" \
  || echo "  no salt file (only needed to record new Bluesky/Wikimedia data)"
exit $fail
