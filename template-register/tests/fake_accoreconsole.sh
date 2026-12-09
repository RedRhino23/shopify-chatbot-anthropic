#!/bin/sh
# fake accoreconsole: args /product ACM /i "copy" /s "scr" /l en-US ; succeeds only when the script variant matches FAKE_ACCEPT
copy=""; scr=""
while [ $# -gt 0 ]; do case "$1" in /i) copy="$2"; shift;; /s) scr="$2"; shift;; esac; shift; done
copy=$(echo "$copy" | tr -d '"'); scr=$(echo "$scr" | tr -d '"')
out=$(grep -m1 '^"' "$scr" | tr -d '"'); [ -z "$out" ] && exit 0
case "${FAKE_ACCEPT:-plain}" in
  plain) grep -q '^V$' "$scr" || grep -q SAVEAS "$scr" || cp "$copy" "$out";;
  ver) grep -q '^V$' "$scr" && cp "$copy" "$out";;
  saveas) grep -q SAVEAS "$scr" && cp "$copy" "$out";;
  none) :;;
esac
exit 0
