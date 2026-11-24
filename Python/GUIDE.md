# CyberWar - Player Guide (Missions 1-4)

Run: `python main.py` (Mission 1) or `python main.py levels/mission_2.json`.
After a win, press **Enter on an empty prompt** to load the next mission (or retry after a loss).

## Core loop (every mission)
1. **Discover** a host: `ping`, `nmap`, `nslookup`, or IPs found in notes.
2. **Scan** it: `nmap <ip>` lists open ports. A host must be next to a bridged (green) node.
3. **Exploit** it: `run <script> <ip>` with a script matching an open port (`ssh_crack.exe` = port 22, `sql_inject.py` = 80/443). If it fails, run it again (small trace cost).
4. **Bridge** it: `connect <ip>` turns the node green and extends your chain.
5. **Repeat** until the objective (pulsing red) node is bridged. You win.

Node colours: grey = discovered/locked, amber = rooted (not bridged yet), green = bridged.
Terminal tips: Tab autocompletes commands/IPs, Up/Down = history, PageUp/PageDown = scroll.
Quick-bar buttons (bottom-left) pre-fill the prompt.

---

## Mission 1 - First Handshake (finish it)
Goal: bridge the file server `192.168.1.99`. No enemies, no trace pressure.

```
ping 192.168.1.1                 # gateway is reachable
nmap 192.168.1.1                 # ports 22, 53 open
run ssh_crack.exe 192.168.1.1    # wait for progress bar; retry if it fails
connect 192.168.1.1              # gateway bridged
cat notes.txt                    # reveals 192.168.1.45
nmap 192.168.1.45
run ssh_crack.exe 192.168.1.45
connect 192.168.1.45
notes                            # reveals 192.168.1.99
nmap 192.168.1.99
run ssh_crack.exe 192.168.1.99
connect 192.168.1.99             # objective bridged -> MISSION COMPLETE
```
Learns: ping, nmap, run, the bridge chain.

## Mission 2 - DNS Shadows
Goal: bridge `vault.megacorp.internal` (10.20.9.50). It's on a hidden subnet - only DNS and notes lead to it. Budget: $200 CR.

```
nmap 10.20.1.1                          # edge gateway (visible at start)
run ssh_crack.exe 10.20.1.1
connect 10.20.1.1
cat notes.txt                           # mentions www.megacorp.internal
nslookup www.megacorp.internal          # -> 10.20.1.20 revealed
nmap 10.20.1.20                         # only ports 80/443 -> ssh_crack won't work
buy sql_inject.py                       # $120
run sql_inject.py 10.20.1.20
connect 10.20.1.20
notes                                   # mentions vault name + subnet 10.20.2.0/24
nmap 10.20.2.0/24                       # sweep reveals db jump host 10.20.2.7
nmap 10.20.2.7
run ssh_crack.exe 10.20.2.7
connect 10.20.2.7
nslookup vault.megacorp.internal        # -> 10.20.9.50 revealed
nmap 10.20.9.50
run ssh_crack.exe 10.20.9.50
connect 10.20.9.50                      # MISSION COMPLETE
```
Learns: cat/notes, nslookup, subnet sweeps, fog-of-war subnets.
Avoid the decoy mail server (10.20.1.25) - it's a dead end.

## Mission 3 - Routing Through Fire
Goal: bridge the Hong Kong core `202.40.0.9` across Europe and Asia. **The Trace Timer is live**: trace creeps up on its own (watch the HUD), and every exploit adds more. At 100% you are disconnected. Budget: $350 CR, loot from bridged nodes adds more.

```
nmap 185.10.1.1                         # Frankfurt gateway (visible at start)
run ssh_crack.exe 185.10.1.1
connect 185.10.1.1                      # +$40 loot
cat notes.txt                           # core router IP; "traceroute it"
traceroute 202.40.0.9                   # reveals all 6 hops: Frankfurt, Vienna, Istanbul, Dubai, Mumbai, Hong Kong
buy sql_inject.py                       # $120 - Vienna and Dubai are web/HTTPS only
buy proxy_bounce.sh                     # $100 - use when trace gets high
nmap 185.10.2.1                         # Vienna (80/443)
run sql_inject.py 185.10.2.1
connect 185.10.2.1
nmap 193.20.1.1                         # Istanbul (22) -> ssh_crack.exe
run ssh_crack.exe 193.20.1.1
connect 193.20.1.1
nmap 195.30.1.1                         # Dubai (443) -> sql_inject.py
run sql_inject.py 195.30.1.1
connect 195.30.1.1
run proxy_bounce.sh                     # trace -15% (anytime trace climbs; 8s cooldown)
nmap 203.50.1.1                         # Mumbai (22)
run ssh_crack.exe 203.50.1.1
connect 203.50.1.1
nmap 202.40.0.9                         # Hong Kong (22)
run ssh_crack.exe 202.40.0.9
connect 202.40.0.9                      # MISSION COMPLETE
```
Avoid the decoys (Paris `185.10.9.1`, Moscow `193.20.9.1`): the traceroute shows the real path.
Learns: traceroute, the trace timer, proxy_bounce.

## Mission 4 - Active Countermeasures
Goal: bridge the vault `vault.megacorp.internal` (172.16.9.50). A red **SysAdmin** agent roams the network. If it sits on a bridged node for 5 seconds it **severs** that bridge (+5% trace), and anything downstream is orphaned and must be re-bridged. A blue **support daemon** periodically cuts trace by 4% and pings hidden neighbours. Budget: $450 CR plus loot.

Key tools:
- `nmap <ip>` warns when a SysAdmin is on that host.
- `run ice_breaker.exe <ip>` ($140) stuns the SysAdmin on that node for 10s (needs it to be there).
- `zero_day_payload.bin` ($300) gives +40% success and works on the hardened firewall `172.16.5.1` (high trace cost).
- The terminal prints `[!] ALERT` when the SysAdmin reaches one of your bridges - react within 5s.

```
nslookup vault.megacorp.internal        # -> 172.16.9.50
buy zero_day_payload.bin                # $300 (for the firewall)
buy ice_breaker.exe                     # $140
nmap 172.16.0.1
run ssh_crack.exe 172.16.0.1
connect 172.16.0.1                      # +$60 loot
traceroute 172.16.9.50                  # reveals the hops
# Two routes: Berlin web (172.16.1.20, needs sql_inject.py) or Paris backup (172.16.3.9, ssh) - the Paris route is cheaper:
nmap 172.16.3.9
run ssh_crack.exe 172.16.3.9
connect 172.16.3.9                      # +$120 loot
nmap 172.16.2.5                         # Prague hub (22) - the SysAdmin starts here
run ssh_crack.exe 172.16.2.5
connect 172.16.2.5
nmap 172.16.5.1                         # firewall (443 only)
run zero_day_payload.bin 172.16.5.1
connect 172.16.5.1
nmap 172.16.9.50
run ssh_crack.exe 172.16.9.50
connect 172.16.9.50                     # MISSION COMPLETE
```
If a bridge is severed: re-run `run <script> <ip>` then `connect <ip>` on the dropped node. When an `[!] ALERT` appears, `run ice_breaker.exe <that ip>` to stall the agent. Use `buy proxy_bounce.sh` ($100, from loot) if trace gets high.
Learns: agent threats, mid-mission purchases, the black market.

## Command reference
`help` `ping <ip>` `nmap <ip|a.b.c.0/24>` `traceroute <ip>` `nslookup <domain>` `cat <file>` `notes` `ls` `connect <ip>` `bridge <ip>` `run <script> [ip]` `shop` `buy <item>` `scripts` `clear`
Upgrades via `buy`: `cpu` (faster scripts), `ram` (more parallel jobs), `nic` (less trace), `miner` (passive $CR).
If Trace hits 100% or the timer hits 00:00, you're disconnected.
