# Router-Rader

![GitHub repo size](https://img.shields.io/github/repo-size/Ringmast4r/Router-Rader)
![GitHub stars](https://img.shields.io/github/stars/Ringmast4r/Router-Rader?style=social)
![GitHub forks](https://img.shields.io/github/forks/Ringmast4r/Router-Rader?style=social)
![License](https://img.shields.io/github/license/Ringmast4r/Router-Rader)
![Python](https://img.shields.io/badge/python-3.7+-blue.svg)

Network monitor for Xfinity routers. Shows connected devices, signal strength, MAC vendors, and more.

## Features

- Real-time device list from router
- MAC vendor lookup (86K+ manufacturers)
- Signal strength (RSSI) display
- Online/offline tracking
- Public IP detection
- Multiple themes

## Quick Start

```bash
git clone https://github.com/Ringmast4r/Router-Rader.git
cd Router-Rader
cp config.example.json config.json
# Edit config.json with your router password
python router_radar.py
# Open http://localhost:2600
```

## Config

```json
{
  "router": {
    "ip": "10.0.0.1",
    "username": "admin",
    "password": "YOUR_PASSWORD"
  }
}
```

## License

MIT with Attribution - credit required. See [LICENSE](LICENSE).

---
Created by [Ringmast4r](https://github.com/Ringmast4r)
