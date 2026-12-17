# Your AI can now use your iPhone. Over Wi-Fi. No cable.

**A real iPhone, driven by Claude, Cursor or any MCP agent, while your Mac stays 100% yours.**
No cable. No iPhone Mirroring. No window stealing your screen. No jailbreak.

<p align="center">
  <a href="devloop.mp4"><img src="devloop.gif" width="720" alt="An agent finds a bug in an app on a real iPhone, patches it, rebuilds over Wi-Fi and re-tests"></a>
</p>
<p align="center"><sub><a href="devloop.mp4">Watch the MP4</a> · <a href="#more-clips">More clips</a> · <a href="#the-raw-take">The raw, unedited take</a></sub></p>

![Licence: MIT](https://img.shields.io/badge/licence-MIT-green)
![MCP server](https://img.shields.io/badge/MCP-server-blue)
![Platform: macOS to iOS](https://img.shields.io/badge/platform-macOS%20%E2%86%92%20iOS-lightgrey)
![No pip, no Node](https://img.shields.io/badge/pip%20%2F%20node-none-brightgreen)

**Two lines to plug it into Claude Code** (after the [one-time setup](#one-time-setup)):

```bash
git clone https://github.com/bervin-labs/iphone-mcp-wireless && cd iphone-mcp-wireless
claude mcp add iphone -- python3 "$PWD/mcp_server.py"
```

## Why this is wild

- **The phone on your desk becomes an agent's hands.** Taps, swipes, typing and app launches land on
  a physical iPhone, not a simulator.
- **Your Mac never notices.** Nothing comes to the front, the pointer never moves, the keyboard stays
  yours. Keep working while the agent works the phone.
- **No pip, no Node, no Appium server.** Two Python files, standard library only. You need Xcode's
  command-line tools and a one-time WebDriverAgent build (see setup).

We built it because iPhone Mirroring kept hijacking the Mac's screen every time an agent clicked.
So we went around it and talked to the phone directly.

## 60-second quick start

Already done the [one-time setup](#one-time-setup)? Then:

```bash
git clone https://github.com/bervin-labs/iphone-mcp-wireless && cd iphone-mcp-wireless
claude mcp add iphone -- python3 "$PWD/mcp_server.py"
```

Unlock your iPhone, then ask your agent:

> Start the iPhone agent, open Settings and tell me which iOS version I'm on.

That's it. The agent starts in 10 to 16 seconds and your phone starts moving by itself.

**Cursor** (`~/.cursor/mcp.json`) and **Claude Desktop** (`claude_desktop_config.json`):

```json
{ "mcpServers": { "iphone": { "command": "python3", "args": ["/full/path/to/iphone-mcp-wireless/mcp_server.py"] } } }
```

## How it compares

| | This | iPhone Mirroring + desktop automation | Cable tools (USB) | Cloud device farms |
|---|---|---|---|---|
| Real iPhone on your desk | Yes | Yes | Yes | Rented phone |
| Works without a cable | Yes | Yes | No | Yes |
| Leaves your Mac screen alone | Yes | No, takes the screen each click | Yes | Yes |
| Built for AI agents (MCP) | Yes | Depends | Mostly no | Mostly no |
| Cost | Free, MIT | Free | Free | Paid per minute |

## More clips

<p align="center">
  <a href="no-cable.mp4"><img src="no-cable.gif" width="720" alt="NO CABLE: an agent drives a real iPhone over Wi-Fi while the Mac stays untouched"></a>
</p>

## The raw take

<p align="center">
  <a href="demo.mp4"><img src="demo.gif" width="720" alt="An agent switches a real iPhone to Dark Mode, opens Calculator and works out 128 × 42 over Wi-Fi"></a>
</p>
<p align="center"><sub>One take on a real iPhone at 1× speed, recorded from the phone's own screen stream. Status bar cropped. <a href="demo.mp4">Watch the MP4</a>.</sub></p>


## What you can build

1. **The data-entry job no app lets you import.** We used this to add 154 dictionary entries to an
   app with no bulk import: two text fields and a button each, about 4 seconds an entry, then read
   every one back to check it.
2. **A QA tester that never gets bored.** Have an agent walk your own app's sign-up, checkout or
   settings flow on a real device and report what broke.
3. **Phone setup on autopilot.** Turn a written checklist of settings into a phone that is
   configured the same way every time.
4. **Bug reproduction from a ticket.** Hand the agent the steps from a bug report and let it try
   them on real hardware.
5. **Screens for your docs.** Walk a flow and capture each screen as you go.

## How it works

```mermaid
flowchart LR
    A["AI agent<br/>Claude Code, Cursor, Claude Desktop"] -- "MCP over stdio" --> B["mcp_server.py"]
    B --> C["iphone.py<br/>one keep-alive HTTP session"]
    C -- "WebDriver API over Wi-Fi<br/>port 8100" --> D["WebDriverAgent<br/>running on the iPhone"]
    E["xcodebuild<br/>test-without-building"] -. "starts the agent over the<br/>CoreDevice wireless link" .-> D
    D --> F["Real taps, swipes<br/>and typing"]
```

1. Apple's own `xcodebuild test-without-building` starts
   [WebDriverAgent](https://github.com/appium/WebDriverAgent), Appium's open-source UI-test agent,
   on the phone. It travels over the CoreDevice wireless link that Xcode already uses for wireless
   debugging.
2. The agent serves the WebDriver API on the phone, port 8100.
3. `iphone.py` talks to it over one keep-alive HTTP connection with speed settings on.
   `mcp_server.py` hands that to any MCP client over stdio.

Nothing here is a hack. It is Apple's UI-testing framework and Appium's agent, wired together so an
AI can use them without a cable and without touching your Mac's screen. Xcode.app never needs to
be open.

## One-time setup

1. **Developer Mode** on the iPhone: Settings › Privacy & Security › Developer Mode.
2. **Pair once.** Connect the phone by cable, trust the Mac, then unplug. From then on
   `xcrun devicectl list devices` shows it as `available (paired)` whenever it is on the same Wi-Fi.
3. **Build WebDriverAgent once**, signed with your own Apple developer team, into `./wda`:

   ```bash
   git clone https://github.com/appium/WebDriverAgent wda/WebDriverAgent
   cd wda/WebDriverAgent
   xcodebuild build-for-testing -project WebDriverAgent.xcodeproj -scheme WebDriverAgentRunner \
     -destination 'generic/platform=iOS' -derivedDataPath ../dd \
     DEVELOPMENT_TEAM=<your team id> CODE_SIGN_STYLE=Automatic -allowProvisioningUpdates
   ```

   Xcode.app does not need to be open. A free Apple ID works, but its signing expires after 7 days.
4. On the phone, trust your developer certificate (Settings › General › VPN & Device Management)
   the first time.

## Tools (MCP)

| Tool | What it does |
|---|---|
| `start_agent` | Start the agent over Wi-Fi (10 to 16 s). The phone must be unlocked. |
| `stop_agent` | Stop it. |
| `status` | Agent ready, phone locked or not, app in front. |
| `launch_app` | Open an app by bundle id. |
| `ui_tree` | The screen's controls as text: cheaper than a screenshot for finding things. |
| `find_element` | A control by accessibility id, label or predicate, with its frame. |
| `tap` / `tap_element` | Tap a point (in points) or a control. |
| `swipe` | Swipe between two points. |
| `type_text` | Type a string into the focused field, in one call. |
| `screenshot` | The phone screen as an image. |

## CLI

No agent? Drive it by hand:

```bash
python3 iphone.py start              # prints the agent URL
python3 iphone.py status
python3 iphone.py launch com.apple.Preferences
python3 iphone.py tapid "General"
python3 iphone.py type "hello"
python3 iphone.py source             # the control tree, no screenshot
python3 iphone.py bench              # timings, Settings app only
python3 iphone.py stop
```

Environment: `IPHONE_UDID` (default: the first paired iPhone that is reachable), `WDA_DIR`
(default `./wda`), `IPHONE_URL` (skip discovery), `IPHONE_SLOW=1` (WebDriverAgent defaults, to compare).

## Speed: typing 2x faster, taps a third faster

Real numbers, not vibes. Measured on 17 Dec 2026 on an iPhone 17 Pro Max (iOS 27.2.1) over home
Wi-Fi; median of 3 runs. "Defaults" is WebDriverAgent with its stock settings and calls; "tuned" is
this driver.

| Operation | Defaults | Tuned |
|---|---|---|
| Type 20 characters | 826 ms | **429 ms** |
| Tap | 813 to 1038 ms | **530 ms** |
| Screenshot | 207 to 219 ms | **64 to 171 ms** |
| Open an app by bundle id | 38 ms | **23 to 27 ms** |
| Agent start (prebuilt) | | 10 to 16 s |
| Find a control by accessibility id | 263 ms | 378 ms |
| Read the control tree | 478 ms | 512 to 743 ms |

Yes, the last two rows got no faster. We left them in.

Through the MCP server (one stdio round trip each, same phone): `status` 277 ms, `tap` 521 ms,
`type_text` 324 ms, `ui_tree` 730 ms, `screenshot` 207 ms, `launch_app` 78 ms to 1.2 s.

What made the difference:
- One `/wda/keys` call per string with `maxTypingFrequency` raised to 120 halved typing time.
- A single W3C `/actions` tap instead of `/wda/tap` cut a tap by about 300 ms.
- No waiting for the app to go idle or for animations (`waitForIdleTimeout` 0, `animationCoolOffTimeout` 0).
- One keep-alive connection and one session, reused across calls.
- Finding controls in the accessibility tree instead of from screenshots.
- Starting from the prebuilt test bundle, so there is no build at start.

Batching taps does not help: each extra tap in one call still costs about 390 ms, the floor of
Apple's UI-testing framework.

## Limits (the honest part)

- **The phone's real screen moves while the agent works.** A phone has no background window. Don't
  use it at the same time, and run one job at a time.
- **The phone must be unlocked when the agent starts.** Set Auto-Lock to Never for long jobs: if it
  locks mid-job, the agent stops.
- **Same local network only.** Tailscale or the internet won't do: the CoreDevice link is found over
  the local network.
- **If the phone's Wi-Fi address does not answer** (some routers block device-to-device traffic), use the
  phone's CoreDevice tunnel address instead, for example `http://[fdcf:49e9:db3b::1]:8100`. It still runs
  over the same Wi-Fi link with no cable. Set it as `IPHONE_URL`; `iphone.py` accepts
  bracketed IPv6 addresses. Tested on one setup only.
- **Passcode and Face ID prompts are yours to answer.** The agent cannot and should not.
- **Tested on one setup so far:** one Mac, one iPhone 17 Pro Max on iOS 27.2.1. Other phones and
  iOS versions are untested. Reports welcome.

## FAQ

**Is it safe?**
Everything stays on your local network: the Mac talks straight to the phone, and nothing goes
through a server of ours, because there isn't one. But be clear-eyed: an agent with these tools can
tap anything you can tap. Watch it, give it narrow jobs, and stop the agent when the job is done.

**Does it need a jailbreak?**
No. It uses Apple's own UI-testing framework and Developer Mode, the same route Xcode uses to run
UI tests on a device.

**Does it need a Mac?**
Yes. `xcodebuild` and `devicectl` start the agent, and both are macOS only. You need Xcode
installed, though the app itself never has to be open.

**Which iOS versions?**
Tested on iOS 27.2.1 only. It relies on the CoreDevice wireless link, so older iOS versions that
lack it will not work; we have not mapped the exact cut-off.

**Do I need a paid Apple developer account?**
No. A free Apple ID signs the agent, but that signing expires after 7 days and you rebuild.

**Why not iPhone Mirroring?**
Mirroring only accepts input when its window is in front with the real pointer on it. An agent
using it takes over your Mac's screen on every click. This talks to the phone instead.

**How is this different from Appium?**
It is built on Appium's WebDriverAgent, and Appium can also reach a phone over Wi-Fi. This is the
small, agent-ready version: an MCP server, a tuned driver and no server to run.

## Credit

Standing on the shoulders of [Appium WebDriverAgent](https://github.com/appium/WebDriverAgent)
(BSD-3-Clause) and Apple's `xcodebuild` and `devicectl`. They did the hard part.

## Licence

MIT. See [LICENSE](LICENSE).

If this saved you a cable, a star helps the next person find it.
