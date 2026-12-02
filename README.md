# Discord-Quest-Auto-Completer-Beta

🌟 Discord Quest Auto-Completer Automated tool for scanning, accepting, and completing quests on Discord automatically.

# 📖 Discord Quest Auto-Completer - README (Simplified)

---

## 🌟 Discord Quest Auto-Completer

Automated tool for scanning, accepting, and completing quests on Discord automatically.

[![Python](https://img.shields.io/badge/Python-3.7+-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## 🚀 Features

| Feature | Description |
|---------|-------------|
| **Auto Scan** | Scans for new quests every `POLL_INTERVAL` seconds |
| **Auto Accept** | Enrolls in all available quests automatically |
| **Auto Complete** | Completes quests by sending progress/heartbeat to Discord API |
| **Rate Limit Handling** | Handles 429 rate limits with exponential backoff and retry |
| **Build Number Fetch** | Scrapes Discord web app for latest `client_build_number` |

---

## 📋 Requirements

- Python 3.7+
- `requests` library

```bash
pip install requests
```

---

## 🛠️ Installation & Usage

### Quick Start

1. **Get your Discord token** from [Discord Developer Portal](https://discord.com/developers/applications) → Bot tab → Reset Token

2. **Run the script:**

```bash
# Method 1: Pass token via command line
python quest_auto.py "YOUR_DISCORD_TOKEN"

# Method 2: Save token to .token file
echo "YOUR_DISCORD_TOKEN" > .token
python quest_auto.py

# Method 3: Interactive mode (asks for token)
python quest_auto.py
```

---

## ⚙️ Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `POLL_INTERVAL` | 60 | Seconds between quest scans |
| `HEARTBEAT_INTERVAL` | 30 | Seconds between heartbeat calls |
| `AUTO_ACCEPT` | True | Auto-enroll in all available quests |
| `LOG_PROGRESS` | True | Show progress logs |
| `DEBUG` | False | Verbose debug logging |

---

## 🏗️ Architecture Overview

### Key Components:

- **DiscordAPI** - Manages HTTP session with Discord API, handles authentication and rate limiting
- **QuestAutocompleter** - Main orchestrator class that controls the entire auto-complete logic
- **Quest Helpers** - Utility functions for extracting data from quest objects (supports both camelCase and snake_case)

### Workflow:

```
Start → Read token → Fetch build number → Validate token
  ↓
Main loop (every POLL_INTERVAL seconds):
  ├─ Fetch quest list
  ├─ Display summary
  ├─ Auto-accept unenrolled quests
  └─ For each completable quest:
       ├─ WATCH_VIDEO → Send video-progress
       ├─ PLAY_ON_DESKTOP/STREAM_ON_DESKTOP → Send heartbeat
       └─ PLAY_ACTIVITY → Send heartbeat
```

---

## 🎮 Supported Task Types

| Task Type | API Endpoint | Mechanism |
|-----------|--------------|-----------|
| `WATCH_VIDEO` / `WATCH_VIDEO_ON_MOBILE` | `/quests/{id}/video-progress` | Sends increasing timestamps, ~7s per request |
| `PLAY_ON_DESKTOP` / `STREAM_ON_DESKTOP` | `/quests/{id}/heartbeat` | Heartbeat every 30s with random `stream_key` |
| `PLAY_ACTIVITY` | `/quests/{id}/heartbeat` | Heartbeat every 30s with fixed `stream_key` |

---

## 📁 Project Structure

```
.
├── quest_auto.py          # Main script
├── .token                 # Discord token (optional)
├── README.md              # This file
└── LICENSE                # MIT License
```

---

## 🔧 Advanced Configuration

### Reduce rate limit issues:

- Increase `POLL_INTERVAL` to 90+ seconds
- Add small delay before each request: `time.sleep(0.1)`
- Use `min(HEARTBEAT_INTERVAL, 60)` to prevent excessive sleeping

---

## 🐛 Known Issues & Workarounds

| Issue | Solution |
|-------|----------|
| `403 Forbidden` on heartbeat | Increase `POLL_INTERVAL`, add small delay, use proxy if needed |
| Token expires quickly | Get new token from Developer Portal regularly |
| IP geoblocking | Use different network/proxy (if available) |

---

## 📄 License

MIT License - feel free to use this project in your own projects!

---

## 👤 Author

**itne04** - [GitHub Profile](https://github.com/itne04)

---

## 🎯 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## 📞 Support & Community

- [Discord Server](https://t.me/dothanh1110/88) - Join our community for support and discussions

---

## 🏷️ Tags

[`discord`](https://github.com/topics/discord), [`automation`](https://github.com/topics/automation), [`api-client`](https://github.com/topics/api-client), [`quest-completer`](https://github.com/topics/quest-completer)

---

**Enjoy automating your Discord quests! 🎉**
