# Keeping the Claude chats on QD connected (qd-watchdog)

Written 10/12/2026 after the 09/12 outage. Nothing here has been installed on QD yet. Everything is preview-only until it is run with `-Apply`.

## What went wrong on 09/12
From about 8:35 pm QD's DNS servers stopped answering. QD could not look up `api.anthropic.com` or `bridge.claudeusercontent.com` (events at 9:02, 9:15 and 9:27 pm). Every Claude chat on QD dropped as "computer unreachable". They did not reconnect by themselves when the network returned, so Remote Control stayed lost until QD was rebooted at 8:11 pm on 10/12 and the Claude app was restarted at 8:23 pm. The old chats still showed disconnected after that.

## Honest limits
No script can promise "never offline": the office internet, the router or Windows can still fail. What these scripts do is remove the cause we found, notice the next outage, and bring the app back without anyone being at QD. Whether restarting the Claude app also re-attaches the OLD chats (not just new ones) is NOT yet proven; the first real test of that is open.

## Three layers
1. **Prevent** (admin PowerShell on QD, preview first):
   - `Set-ReliableDns.ps1`: adds backup DNS servers (1.1.1.1 and 8.8.8.8) after the router's, so the router's DNS failing does not cut QD off. `-Undo -Apply` restores the original list.
   - `Set-NeverSleep.ps1`: no sleep or hibernate, no power saving on the network card.
   - Also worth checking by hand: Windows Update "active hours" and restart policy, and the red "Heat warning" in the tray.
2. **Detect and recover**: `Check-ClaudeLink.ps1` runs every 2 minutes (installed by `Install-ClaudeWatchdog.ps1`). It tests DNS and a connection to both hosts, logs to `C:\dr-staging\watchdog\watchdog-log.csv`, writes `ALERT.txt` when the link is down, flushes the DNS cache after a failure streak, and, with `-AutoRestart`, restarts the Claude app once when the link returns after an outage of at least 3 minutes. It never touches drawings, the NAS or settings.
3. **Watch from outside**: a scheduled check in the cloud that lists the chats and flags any that show disconnected for more than 30 minutes. Not set up: it needs Ross's yes (a recurring task that costs a little each run).

## Install on QD (when Ross says yes)
    cd C:\dr-staging\tools\qd-watchdog
    .\Set-ReliableDns.ps1                      (preview, then add -Apply)
    .\Set-NeverSleep.ps1                       (preview, then add -Apply)
    .\Install-ClaudeWatchdog.ps1               (preview, then: -Apply -AutoRestart)
Check later: `Get-Content C:\dr-staging\watchdog\watchdog-log.csv -Tail 20` and whether `ALERT.txt` exists.

## Tests
`python qd-watchdog/tests/test_watchdog.py <path to pwsh>`: link up, link down, recovery after 10 minutes with and without auto restart, and a 40 second blip (no restart). The DNS and power scripts are preview-tested only (they need Windows).
