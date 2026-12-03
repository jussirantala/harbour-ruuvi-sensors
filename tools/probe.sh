#!/bin/sh
# Unauthenticated probes of the Ruuvi Cloud API; nothing is written anywhere remote.
# Usage: tools/probe.sh > tools/probe-output.txt
B=https://network.ruuvi.com
echo "# $(date -Iseconds)"
for u in "$B/sensors" "$B/get?sensor=C6:A5:B9:E0:AD:06&limit=2" \
         "$B/verify?token=0000&email=probe.invalid@example.com" "https://testnet.ruuvi.com/sensors"; do
  echo; echo "\$ GET $u"
  curl -sS -m 20 -w '\n[HTTP %{http_code} in %{time_total}s]\n' "$u"
done
