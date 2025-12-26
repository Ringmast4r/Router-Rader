# RouterRadar

![GitHub repo size](https://img.shields.io/github/repo-size/Ringmast4r/Router-Rader)
![GitHub stars](https://img.shields.io/github/stars/Ringmast4r/Router-Rader?style=social)
![GitHub forks](https://img.shields.io/github/forks/Ringmast4r/Router-Rader?style=social)
![GitHub watchers](https://img.shields.io/github/watchers/Ringmast4r/Router-Rader?style=social)
![GitHub last commit](https://img.shields.io/github/last-commit/Ringmast4r/Router-Rader)
![License](https://img.shields.io/github/license/Ringmast4r/Router-Rader)
![Python](https://img.shields.io/badge/python-3.7+-blue.svg)
![Platform](https://img.shields.io/badge/platform-Windows-lightgrey)

**LanScope Network Monitor for Xfinity Routers**

A local network monitoring tool that scrapes your Xfinity router for real-time device data including signal strength, connection type, and online/offline status.

![RouterRadar Screenshot](screenshot.png)

## Features

- Real-time device monitoring from your Xfinity router
- Signal strength (RSSI) display for WiFi devices
- Online/offline device tracking
- Multiple color themes (Light, Dark Night, Midnight Blue, Cyber Green, Warm Sunset)
- ARP scan fallback when router data unavailable
- Local WiFi connection info display
- Device highlight feature for tracking specific devices
- Clean, responsive web interface
- JSON API endpoints for integration

## Requirements

- Python 3.7+
- Xfinity router (tested on Xfinity Gateway)
- Windows OS (uses `netsh` and `arp` commands)

## Quick Start

1. **Clone the repository**
   ```bash
   git clone https://github.com/Ringmast4r/Router-Rader.git
   cd Router-Rader
   ```

2. **Create your config file**
   ```bash
   cp config.example.json config.json
   ```

3. **Edit config.json with your router credentials**
   ```json
   {
       "router": {
           "ip": "10.0.0.1",
           "username": "admin",
           "password": "YOUR_ROUTER_PASSWORD"
       },
       "server": {
           "port": 2600,
           "host": "0.0.0.0"
       },
       "features": {
           "highlight_device_ip": "",
           "highlight_device_name": ""
       }
   }
   ```

4. **Run RouterRadar**
   ```bash
   python router_radar.py
   ```

5. **Open in browser**
   ```
   http://localhost:2600
   ```

## Configuration

| Setting | Description | Default |
|---------|-------------|---------|
| `router.ip` | Your router's IP address | `10.0.0.1` |
| `router.username` | Router admin username | `admin` |
| `router.password` | Router admin password | (required) |
| `server.port` | Web server port | `2600` |
| `server.host` | Server bind address | `0.0.0.0` |
| `features.highlight_device_ip` | IP to highlight in the list | (optional) |
| `features.highlight_device_name` | Device name to highlight | (optional) |

## API Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /` | Main dashboard |
| `GET /api/devices` | JSON list of all devices |
| `GET /api/status` | Connection status and uptime |

## Themes

RouterRadar includes 5 built-in themes:
- **Light** - Clean white theme
- **Dark Night** - Dark gray theme
- **Midnight Blue** - Navy blue theme
- **Cyber Green** - Matrix-style green
- **Warm Sunset** - Dark with warm accents

## Compatibility

Currently tested on:
- Xfinity Gateway (XB6, XB7, XB8)
- Windows 10/11

## Troubleshooting

**"Could not fetch router data"**
- Verify your router IP and credentials in `config.json`
- Make sure you can access your router admin page manually

**"config.json not found"**
- Copy `config.example.json` to `config.json`
- Edit with your router credentials

## License

MIT License with Attribution - See [LICENSE](LICENSE)

**You are free to use, modify, and distribute this software, but you must provide credit to the original author.**

## Credits

Created by [Ringmast4r](https://github.com/Ringmast4r)

---

If you find this useful, consider giving it a star!
