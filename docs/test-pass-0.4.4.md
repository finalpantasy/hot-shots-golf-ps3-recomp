# v0.4.4 in-game test pass

Build under test: the released v0.4.4 install (main `ba35a9b`), both editions, game executables not rebuilt.
Run: 2026-12-02, off-screen on the hidden desktop, one game at a time, window captures by game PID only.

## Result

| # | Item | Verdict |
|---|------|---------|
| 1 | Ultimate Grind: earn rules, anti-farm, ticket target, 72/20/8 odds | **Partly passed.** Earn rules and anti-farm pass in game. Odds and the full session are not tested in game; the 140-ticket target is stale (the shipped odds give about 110). |
| 2 | VS first win gives +20 | **Blocked.** VS opens at 4 stars and I reached it, but I lost the one match I played (0 points, as the rules say). The +20 itself was not exercised. |
| 3 | Frame rate above 30 fps | **Blocked by CPU load.** The PC never dropped below 92% CPU, so the game reached only 22 to 24 fps. Per-step game speed is exact. |
| 4 | JP 1.27 slow motion | **Pass at the 30 fps setting.** Not tested at 60 or 120. |
| 5 | Golfer missing from swing frames at 1440p and 4K | **Pass.** The golfer is in every sampled swing frame at 720p, 1440p and 4K. 4K impact frames were not captured. |

## Conditions

- The PC was at 92 to 100% CPU for the whole pass (other sessions: Blender, rustc, link jobs). At BelowNormal the game ran 10 flips/s on average (stock is 31), so no run reached a swing inside 10 minutes. The project owner approved Normal priority and a 15-minute cap per run for this pass only. At Normal the game reaches the first swing in about 5 minutes.
- Test hooks used in every Grind run, so these are hook-driven, not natural play:
  - `HSG_UNLOCKS_TEST_ONEHOLE=1` ends each Challenge round after the first hole.
  - `HSG_UNLOCKS_TEST_PLACE=1` forces first place at round end.
  - Real scores were 6 to 12 strokes on a par 4, so the under-par bonuses (+2, +4) were not exercised.
- The Grind profile persisted across runs, so anti-farm state carried over.
- Swing input was frame-exact gauge presses (power and impact timers), not human timing.

## 1. Ultimate Grind

Fresh Ultimate save boots straight into Challenge 1-1. Every tier 0 event is 9 holes, so placement points are halved (1st pays 5, not 10).

Award log, in order (all runs on one profile; `progress` is points toward the next ticket, 12 per ticket):

| Run | Event | What it tested | Paid | Tickets / progress |
|-----|-------|----------------|------|--------------------|
| g2 | 1-1 first win | 5 placement + 10 first win | +15.00 | 1 / 3.00 |
| g3 | 1-1 again | repeat 50% | +2.50 | 1 / 5.50 |
| g4 | 1-1 again | repeat 25% | +1.25 | 1 / 6.75 |
| g5 | 1-1 again | repeat 10% | +0.50 | 1 / 7.25 |
| g6 | 1-1 again | repeat stays at 10% | +0.50 | 1 / 7.75 |
| g7 | 1-1 again | repeat stays at 10% | +0.50 | 1 / 8.25 |
| g7 | 1-2 first win | different event resets to 100%, first win +10 | +15.00 | 2 / 11.25 |
| g7 | 1-3 first win | same | +15.00 | 4 / 2.25 |
| g8 | 1-3 again | repeat 50% | +2.50 | 4 / 4.75 |
| g9 | 1-3 again | repeat 25% | +1.25 | 4 / 6.00 |
| g9 | 1-4 first win | same | +15.00 | 5 / 9.00 |
| g9 | VS vs Lani (1-VS) | lost the match | +0.00 | 5 / 9.00 |

- **Pass:** placement halving for 9-hole events, first win +10 once per event, repeat ladder 100/50/25/10%, reset on a different event, whole ticket carried from points (12 per ticket), no points for a lost VS match.
- **Pass:** results panel shows `Ticket Pts` and `Tickets` rows ([results](test-pass-0.4.4/grind-repeat-results.jpg)). The shop help bar shows `Capsule Machine (4 tickets)` ([shop](test-pass-0.4.4/grind-shop-ticket-hint.jpg)). The Challenge List shows the earned star ([list](test-pass-0.4.4/grind-challenge-list-1star.jpg)).
- **Not tested in game:** 72/20/8 odds, pity, capsule draws, the post-max 5,000 shop points per ticket, under-par bonuses, the tier-below 25% rule, tier 6 full pay. No draws were made (`draws 0` in the final store).
- **Stale note:** the 140-ticket target in the memory note `grind-ticket-economy` predates the odds change. `tools/grind_sim.py` with the shipped constants (12 points per ticket, odds 72/20/8, pity 25) gives a mean of 110.5 tickets to max all 15 rares (p10 90, p50 110, p90 131), 115.5 without pity. The 140 figure belongs to the old 65/25/10 odds at 10 points per ticket. `docs/PLAYING.md` already states 12 points, 72/20/8 and pity 25, so only the note needs correcting.
- One-time first-win points are 35 x 10 + 14 x 20 = 630, which is about 52 tickets at 12 per ticket (static, from `port/hsg_jp127_unlocks.cpp`).
- Observation: the in-game star bonus (1000 points) and rank bonus (1500) were paid again on every repeat win. That is stock game behavior as far as I can tell; it was not compared to the original.

## 2. VS first win +20

The VS card (Lani, Hole Shuffle) opened after the fourth tournament win (4 stars), as designed. The match ended as a Close Defeat, 1 down ([screenshot](test-pass-0.4.4/vs-lani-close-defeat.jpg)), and paid 0 points. The log line is `award: vs tier=0 event=5 ... +0.00 points`. A won VS match needs another run; Cosplay needs 4 crowns and was not reachable.

## 3. Frame rate above 30 fps (blocked)

Course stretch at the 30 fps logic rate, US 1.03, vsync on for 60 and off for 120. `tick fps` is the host frame rate, not the game speed.

| Run | Priority | tick fps | p50 frame | p99 frame | 1% low | clock per step x30 | system CPU |
|-----|----------|----------|-----------|-----------|--------|--------------------|-----------|
| HSG_FPS=60 | BelowNormal | 5.8 | 103 ms | 1493 ms | n/a | 0.995 | 100% |
| HSG_FPS=120 | BelowNormal | 9.8 | 66.6 ms | 875 ms | n/a | 0.999 | 99.9% |
| HSG_FPS=60 | Normal | 21.8 | 46.0 ms | 81.1 ms | 12.3 | 0.9996 | 92% |
| HSG_FPS=120 | Normal | 23.8 | 38.6 ms | 80.7 ms | 12.4 | 0.9989 | 97% |

- Game speed per logic step is exact in every run (clock and phase per step within 0.5% of stock). The renderer only produces in-between frames when the host holds 30 steps a second, and it never did, so the in-between route fell back to stock cadence (`frames_per_step` 1.0 and 1.04).
- A clean 60 or 120 fps number needs the PC otherwise idle. I could not get that.

## 4. JP 1.27 slow motion

Ultimate, `HSG_FPS=30`, course steps from runs g3, g4 and g5 (2,198 to 3,526 steps each):

- 99.0 to 99.3% of steps advance the renderer clock at stock speed (0.95 to 1.05 x).
- 0.6 to 0.9% of steps have a frozen clock, at shot transitions (the clock resets). That is not slow motion.
- The game's own slow-motion flag was 0 in every frame.
- Logic ran at 26.7 to 27.9 steps per second of wall time because the host was loaded. That is the PC, not the game clock.
- Not tested: 60 and 120 fps on Ultimate (run cap and CPU load).

## 5. Swing frames at 720p, 1440p and 4K

Same scripted tee shot, burst capture of every frame around the swing, patch 0049 (depth remap) in the build.

- 720p (240 frames, flips 7440 to 7679): golfer present in all 16 sampled frames ([sheet](test-pass-0.4.4/swing-720p-sheet.jpg)).
- 1440p (240 frames, 2560x1440): golfer present in all 16 sampled frames ([sheet](test-pass-0.4.4/swing-1440p-sheet.jpg)). A per-frame difference against the 720p run, downscaled, has no spike from flip 7470 on.
- 4K (120 frames, flips 7480 to 7599, 3840x2160): golfer present in all 15 sampled frames from address to the top of the backswing ([sheet](test-pass-0.4.4/swing-4k-sheet.jpg)). The burst ended before the impact frames, so those were not checked at 4K.
- **Inverted-color flash:** at flips 7615 to 7643 (29 frames, about 1 second) the whole frame is color-inverted at both 720p and 1440p, with the golfer still drawn. The span and frame count match at both sizes, so it does not depend on resolution. It looks like the game's impact effect, but I did not compare it against a reference (RPCS3 or an earlier build). Worth a look from whoever owns the renderer.

## Harness and cleanup notes

- Harness, run folders and logs are under `A:\hsg-wt\rel-v044\t` (outside the repo). The install copy is `A:\hsg-wt\rel-v044\run`; the original unzipped install is untouched.
- One of my game processes (the g2 run) survived its own cleanup for 35 minutes and blocked the run queue; I killed it by PID. All other games exited. No game process is running now.
- Menu route in Ultimate after a round: prize screens, then `To Shop / To Challenge Menu` (down, X), or if the shop opens, Circle returns to the clubhouse, X on Challenge, Right moves the event card, X selects.
- A shop purchase (5,000 points, a color set) happened on the test profile during a menu misfire in run g8. It only affects the throwaway test save.

## Follow-ups

1. Correct the 140-ticket figure in the `grind-ticket-economy` memory note (about 110 with the shipped odds).
2. Run the 72/20/8 capsule check (`HSG_CAPSULE_ODDS_SELFTEST`, `HSG_TICKET_AUTODRAW`, `tools/grind_sim.py --check-log`) and a won VS match when the PC is quiet.
3. Re-measure 60 and 120 fps on an idle PC, US and Ultimate.
4. Capture the 4K impact frames (flips 7600 to 7700).
