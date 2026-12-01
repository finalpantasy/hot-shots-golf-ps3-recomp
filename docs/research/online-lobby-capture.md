# Online lobby: what the game asks for after sign-in (2026-12-01)

Two copies of the 1.03 build were run against a local psnr server, signed in as
`golfhost` and `golfguest`, and driven to Online > Enter Lobby (muted, hidden
desktop). The runtime gave them a local stand-in NP ticket and ran in capture
mode, so no name was resolved and nothing left the machine.

## Runtime changes (patch 0080, `port/main.cpp`)

- `sceNpManagerRequestTicket2` answers at once with a local NP ticket 2.1
  (online id, account id derived from it, service id, 24 h expiry, zero
  signature). `GetTicket` and `GetTicketParam` read it back.
  `GetEntitlementById` grants the asked id once a ticket exists.
- `cellHttpUtilParseUri` now fills the real 28-byte `CellHttpUri` (five string
  EAs into the caller's pool, then the port) and answers the size query
  (no uri, no pool). Before, it returned 0x80711001 for that query and wrote a
  2.6 KB host struct over the guest's. That 0x80711001 was error **S-711001**
  on Enter Lobby. The cellHttpUtil error codes now use the SDK values.
- `PS3_NET_CAPTURE=1`: cellHttp, sys_net and cellNet refuse names and public
  addresses and log what would have been sent (loopback and private
  addresses still pass). With `PS3_NET_CAPTURE_DIR` each HTTP request is also
  written to a file.
- `port/main.cpp` still sets `PS3_HTTP_OFFLINE=1` by default, but no longer
  overrides a value already in the environment.

Tests: `tools/test_http_util_parse_uri.py`, `tools/test_np_manager_offline.py`
(both pass).

## What the game does on Enter Lobby

1. `sceNpManagerRequestTicket2(service "UP9000-NPUA80864_00", no cookie)`, then
   `GetTicket` (252 bytes). It checks
   `PSN/5555000000080000/online_play_ticket.edat` (present, OK).
2. `cellHttpUtilParseUri` and one request, identical on both copies:

   ```
   GET https://cmnap.scej-online.jp:18443/hsg6ps3/ss.info
   User-Agent: PS3Application libhttp/4.1.1-001 (U-UP9000-NPUA80864_00-EVERYBODYSGOLF06/0000001030)
   ```

   No body, no ticket and no cookie are sent with it.
3. With the request refused, the game shows "Connection to server failed.
   [S-710107]" (`CELL_HTTP_ERROR_CONNECTION_FAILED`, 0x80710107). No DNS
   lookup, socket, Matching2 call or psnr connection followed (psnr stats:
   0 connections).

## TLS and certificates

At boot the game calls `cellSslCertificateLoader(flags 0x7FBB7FFFFF)` (the
firmware's root CAs) and `cellHttpClientSetSslCallback` (callback at
0x00D65340). The HTTPS stack is the runtime's own, so a replacement server
does not need a certificate the game would accept: the runtime can point the
host at a local server and accept its certificate.

## What comes next (from the binary, not yet observed)

- `ss.info` is a key/value configuration. The keys next to its URL are
  `msg3`, `scerturl3`, `scertport3`, `gameurl3`, `realurl3`, `interval3`,
  `registscore_limithour3`, `finishboardlist_limitnum3` and `lang3`. Its exact
  syntax is not known yet; reading the parser is the next step.
- The lobby uses SCE-RT Medius ("rt_msg_client ReleaseVersion
  3.02.200801141700", the Medius status names, `rt_upnp`).
  `scerturl3`/`scertport3` are probably the Medius server address.
- A log upload URL also exists:
  `http://cmnap.scej-online.jp:18000/mingol5/mg5_log_server/mg5_upload_logdata.cgi`.

## Evidence

`work/verify-online/m4` (ParseUri fixed, HTTP still offline) and
`work/verify-online/m5` (capture). Each holds `{a,b}/run.log`, and `m5` also
holds `{a,b}/capture/http-1.txt`, `m*-server.log` and `m*-stats.json`.
`m5-sheet.png` shows the lobby menu, the info page and the S-710107 dialog.
