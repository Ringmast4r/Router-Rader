#!/usr/bin/env python3
"""
RouterRadar - Network Monitor for Xfinity Routers
Scrapes your Xfinity router for complete device data including signal strength.

Setup:
1. Copy config.example.json to config.json
2. Edit config.json with your router credentials
3. Run: python router_radar.py
4. Open: http://localhost:2600
"""

import subprocess
import re
import json
import os
import sys
import urllib.request
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime
from http.cookiejar import CookieJar

# Load configuration
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json')

def load_config():
    """Load configuration from config.json"""
    if not os.path.exists(CONFIG_FILE):
        print("=" * 60)
        print("  ERROR: config.json not found!")
        print("=" * 60)
        print("\n  To set up RouterRadar:")
        print("  1. Copy config.example.json to config.json")
        print("  2. Edit config.json with your router credentials")
        print("  3. Run this script again")
        print("\n  Example:")
        print("    cp config.example.json config.json")
        print("    # Then edit config.json with your settings")
        print("=" * 60)
        sys.exit(1)

    try:
        with open(CONFIG_FILE, 'r') as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        print(f"ERROR: Invalid JSON in config.json: {e}")
        sys.exit(1)

config = load_config()

# Router settings from config
ROUTER_IP = config.get('router', {}).get('ip', '10.0.0.1')
ROUTER_USER = config.get('router', {}).get('username', 'admin')
ROUTER_PASS = config.get('router', {}).get('password', '')

# Server settings
SERVER_PORT = config.get('server', {}).get('port', 2600)
SERVER_HOST = config.get('server', {}).get('host', '0.0.0.0')

# OUI Database for MAC vendor lookup
OUI_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'oui_database.txt')
oui_database = {}

def load_oui_database():
    """Load OUI database for MAC vendor lookup."""
    global oui_database
    try:
        if os.path.exists(OUI_DB_PATH):
            with open(OUI_DB_PATH, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#'):
                        parts = line.split('\t', 1)
                        if len(parts) == 2:
                            oui_database[parts[0].upper()] = parts[1]
            print(f"  OUI Database: {len(oui_database)} vendors loaded")
    except Exception as e:
        print(f"  OUI Database: Not loaded ({e})")

def lookup_vendor(mac_address):
    """Look up vendor from MAC address."""
    if not mac_address or mac_address == 'Unknown':
        return 'Unknown'
    mac_clean = mac_address.upper().replace(':', '').replace('-', '')[:6]
    return oui_database.get(mac_clean, 'Unknown')

load_oui_database()

# Feature settings - optional device to highlight
HIGHLIGHT_IP = config.get('features', {}).get('highlight_device_ip', '')
HIGHLIGHT_NAME = config.get('features', {}).get('highlight_device_name', '')

# Session tracking
device_history = {}
scan_results = []
router_devices = {'online': [], 'offline': []}
connection_status = {}
last_scan_time = None
last_router_fetch = None
session_start = datetime.now()

# Persistent session
router_opener = None
router_cookies = None

def get_router_session():
    """Get or create authenticated router session."""
    global router_opener, router_cookies

    if router_opener is None:
        router_cookies = CookieJar()
        router_opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(router_cookies)
        )

        # Login
        login_url = f"http://{ROUTER_IP}/check.jst"
        login_data = urllib.parse.urlencode({
            'username': ROUTER_USER,
            'password': ROUTER_PASS,
            'locale': 'false'
        }).encode()

        headers = {
            'Content-Type': 'application/x-www-form-urlencoded',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        }

        try:
            req = urllib.request.Request(login_url, data=login_data, headers=headers)
            router_opener.open(req, timeout=10)
        except Exception as e:
            print(f"  Login error: {e}")
            router_opener = None
            return None

    return router_opener

def fetch_router_data():
    """Fetch device data directly from Xfinity router."""
    global router_devices, last_router_fetch, connection_status, router_opener

    try:
        opener = get_router_session()
        if not opener:
            return None

        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}

        # Fetch connected devices page
        devices_url = f"http://{ROUTER_IP}/connected_devices_computers.jst"
        req = urllib.request.Request(devices_url, headers=headers)

        try:
            response = opener.open(req, timeout=10)
            html = response.read().decode('utf-8', errors='ignore')

            if 'Please Login First' in html or 'Login' in html[:500]:
                # Session expired, re-login
                router_opener = None
                opener = get_router_session()
                if opener:
                    req = urllib.request.Request(devices_url, headers=headers)
                    response = opener.open(req, timeout=10)
                    html = response.read().decode('utf-8', errors='ignore')

            devices = parse_devices_html(html)
            if devices:
                last_router_fetch = datetime.now()
                router_devices = devices
        except Exception as e:
            print(f"  Devices fetch error: {e}")
            router_opener = None
            return None

        # Fetch connection status page
        try:
            status_url = f"http://{ROUTER_IP}/connection_status.jst"
            req = urllib.request.Request(status_url, headers=headers)
            response = opener.open(req, timeout=10)
            status_html = response.read().decode('utf-8', errors='ignore')
            connection_status = parse_connection_status(status_html)
        except Exception as e:
            print(f"  Status fetch error: {e}")

        return router_devices

    except Exception as e:
        print(f"  Router fetch error: {e}")
        router_opener = None
        return None

def parse_devices_html(html):
    """Parse connected devices HTML from Xfinity router."""
    devices = {'online': [], 'offline': []}

    # Find online table
    online_match = re.search(r'<table[^>]*summary="[^"]*[Oo]nline[^"]*"[^>]*>(.*?)</table>', html, re.DOTALL | re.IGNORECASE)
    online_section = online_match.group(1) if online_match else ""

    # Find offline table
    offline_match = re.search(r'<table[^>]*summary="[^"]*off ?line[^"]*"[^>]*>(.*?)</table>', html, re.DOTALL | re.IGNORECASE)
    offline_section = offline_match.group(1) if offline_match else ""

    # Parse online devices
    online_rows = re.findall(r"<tr[^>]*>.*?</tr>", online_section, re.DOTALL | re.IGNORECASE)

    for row in online_rows:
        if '<th' in row:
            continue

        name_match = re.search(r"<u>\s*([^<]+?)\s*</u>", row)
        if not name_match:
            continue

        name = name_match.group(1).strip()

        ip_match = re.search(r"IPv4 Address</b><br/></dd>(\d+\.\d+\.\d+\.\d+)", row)
        if not ip_match:
            ip_match = re.search(r">(\d+\.\d+\.\d+\.\d+)<", row)
        if not ip_match:
            continue

        ip = ip_match.group(1)
        if ip == ROUTER_IP:
            continue

        mac_match = re.search(r"MAC Address</b><br/></dd>([0-9A-Fa-f:]+)", row)
        if not mac_match:
            mac_match = re.search(r"([0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2})", row)
        mac = mac_match.group(1).upper() if mac_match else 'Unknown'

        rssi_match = re.search(r"<td headers='rssi-level'>\s*([^<]+?)\s*</td>", row)
        if not rssi_match:
            rssi_match = re.search(r"(-\d+)\s*dBm", row)
        rssi = rssi_match.group(1).strip() if rssi_match else 'N/A'
        if rssi == 'NA':
            rssi = 'N/A'

        conn_match = re.search(r"<span[^>]*id=['\"]?(2?4?_?G|5_G|6_G|ethcon)['\"]?[^>]*>([^<]+)</span>", row)
        if not conn_match:
            conn_match = re.search(r"(Wi-Fi [256]\.?4? ?GHz|Ethernet|Unknown)", row)
        connection = conn_match.group(2) if conn_match and conn_match.lastindex >= 2 else (conn_match.group(1) if conn_match else 'WiFi')

        devices['online'].append({
            'name': name,
            'ip': ip,
            'mac': mac,
            'signal': rssi,
            'connection': connection,
            'online': True
        })

    # Parse offline devices
    offline_rows = re.findall(r"<tr[^>]*>.*?</tr>", offline_section, re.DOTALL | re.IGNORECASE)

    for row in offline_rows:
        if '<th' in row:
            continue

        name_match = re.search(r"<u>\s*([^<]+?)\s*</u>", row)
        if not name_match:
            continue

        name = name_match.group(1).strip()

        ip_match = re.search(r"IPv4 Address</b><br/></dd>(\d+\.\d+\.\d+\.\d+)", row)
        if not ip_match:
            ip_match = re.search(r">(\d+\.\d+\.\d+\.\d+)<", row)
        if not ip_match:
            continue

        ip = ip_match.group(1)

        mac_match = re.search(r"MAC Address</b><br/></dd>([0-9A-Fa-f:]+)", row)
        if not mac_match:
            mac_match = re.search(r"([0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2})", row)
        mac = mac_match.group(1).upper() if mac_match else 'Unknown'

        conn_match = re.search(r"<span[^>]*>([^<]+)</span>", row)
        connection = conn_match.group(1) if conn_match else 'Unknown'

        devices['offline'].append({
            'name': name,
            'ip': ip,
            'mac': mac,
            'signal': 'N/A',
            'connection': connection,
            'online': False
        })

    return devices

def parse_connection_status(html):
    """Parse connection status HTML from router."""
    status = {}

    patterns = {
        'lan_ip': r'IP Address \(IPv4\):</td>\s*<td[^>]*>([^<]+)',
        'subnet': r'Subnet mask:</td>\s*<td[^>]*>([^<]+)',
        'dhcp_enabled': r'DHCPv4 Server:</td>\s*<td[^>]*>([^<]+)',
        'dhcp_lease': r'DHCPv4 Lease Time:</td>\s*<td[^>]*>([^<]+)',
        'ipv6_gateway': r'Global Gateway Address \(IPv6\):</td>\s*<td[^>]*>([^<]+)',
        'ipv6_prefix': r'Delegated prefix \(IPv6\):</td>\s*<td[^>]*>([^<]+)',
        'clients': r'No of Clients Connected:</td>\s*<td[^>]*>(\d+)',
        'wan_status': r'WAN Network Status:</td>\s*<td[^>]*>([^<]+)',
        'wan_ipv4': r'WAN IP Address \(IPv4\):</td>\s*<td[^>]*>([^<]+)',
        'wan_ipv6': r'WAN IP Address \(IPv6\):</td>\s*<td[^>]*>([^<]+)',
        'internet_status': r'Internet:</td>\s*<td[^>]*>([^<]+)',
    }

    for key, pattern in patterns.items():
        match = re.search(pattern, html, re.IGNORECASE)
        if match:
            status[key] = match.group(1).strip()

    if 'wan_ipv4' not in status:
        match = re.search(r'(\d+\.\d+\.\d+\.\d+)', html)
        if match and not match.group(1).startswith('10.'):
            status['wan_ipv4'] = match.group(1)

    return status

def run_arp_scan():
    """Run ARP scan as backup/supplement."""
    global scan_results, last_scan_time, device_history
    try:
        result = subprocess.run(['arp', '-a'], capture_output=True, text=True, timeout=10)
        devices = []
        current_time = datetime.now()

        for line in result.stdout.strip().split('\n'):
            match = re.search(r'(\d+\.\d+\.\d+\.\d+)\s+([0-9a-f-]{17})\s+(\w+)', line, re.IGNORECASE)
            if match:
                ip, mac = match.group(1), match.group(2).upper()
                if ip.endswith('.255') or ip.startswith('224.') or ip.startswith('239.'):
                    continue

                is_new = ip not in device_history
                if ip not in device_history:
                    device_history[ip] = {'first_seen': current_time, 'mac': mac}
                device_history[ip]['last_seen'] = current_time

                devices.append({
                    'ip': ip,
                    'mac': mac.replace('-', ':'),
                    'is_new': is_new,
                    'first_seen': device_history[ip]['first_seen'].strftime('%H:%M:%S'),
                })

        devices.sort(key=lambda x: [int(p) for p in x['ip'].split('.')])
        scan_results = devices
        last_scan_time = current_time
    except Exception as e:
        print(f"  ARP scan error: {e}")
    return scan_results

def get_wifi_info():
    """Get local WiFi connection info."""
    try:
        result = subprocess.run(['netsh', 'wlan', 'show', 'interfaces'],
                              capture_output=True, text=True, timeout=5)
        info = {}
        for line in result.stdout.split('\n'):
            if ':' in line:
                key, val = line.split(':', 1)
                info[key.strip()] = val.strip()
        return {
            'ssid': info.get('SSID', 'N/A'),
            'signal': info.get('Signal', 'N/A'),
            'speed': info.get('Receive rate (Mbps)', info.get('Transmit rate (Mbps)', 'N/A')),
            'channel': info.get('Channel', 'N/A'),
            'band': info.get('Radio type', 'N/A'),
        }
    except:
        return None

def get_local_ip():
    """Get local machine's IP address."""
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect((ROUTER_IP, 80))
        local_ip = s.getsockname()[0]
        s.close()
        return local_ip
    except:
        return "Unknown"

def get_hostname():
    """Get local machine's hostname."""
    try:
        import socket
        return socket.gethostname()
    except:
        return "Unknown"

def get_public_ip():
    """Get public IP from external service."""
    try:
        req = urllib.request.Request('https://api.ipify.org', headers={'User-Agent': 'Mozilla/5.0'})
        response = urllib.request.urlopen(req, timeout=5)
        return response.read().decode('utf-8').strip()
    except:
        return None

def generate_html():
    global router_devices, connection_status

    # Try to fetch from router
    router_data = fetch_router_data()
    if router_data:
        router_devices = router_data

    # Also run ARP scan as backup
    run_arp_scan()

    # Get WiFi info
    wifi_info = get_wifi_info()
    local_ip = get_local_ip()
    hostname = get_hostname()

    # Get public IP - try router first, fallback to external service
    public_ip = connection_status.get('wan_ipv4')
    if not public_ip or public_ip == 'Fetching...':
        public_ip = get_public_ip() or 'Unavailable'

    scan_time = last_scan_time.strftime('%Y-%m-%d %H:%M:%S') if last_scan_time else 'Never'
    router_time = last_router_fetch.strftime('%H:%M:%S') if last_router_fetch else 'N/A'
    uptime = str(datetime.now() - session_start).split('.')[0]

    # Build device lookup from ALL router data
    router_online = router_devices.get('online', [])
    router_offline = router_devices.get('offline', [])

    device_info = {}
    for d in router_offline:
        if d.get('ip'):
            device_info[d['ip']] = d
    for d in router_online:
        if d.get('ip'):
            device_info[d['ip']] = d

    router_all = list(device_info.values())
    debug_info = f"Router: {len(router_online)} online, {len(router_offline)} offline"

    # ARP tells us who's currently reachable
    arp_ips = {d['ip'] for d in scan_results if d['ip'] != ROUTER_IP}

    # Categorize devices based on ARP scan
    online_devices = []
    offline_devices = []

    for ip, dev in device_info.items():
        if ip == ROUTER_IP:
            continue
        dev_copy = dict(dev)
        if ip in arp_ips:
            dev_copy['is_new'] = False
            online_devices.append(dev_copy)
        else:
            offline_devices.append(dev_copy)

    for d in online_devices:
        d['is_new'] = d['ip'] in device_history and (datetime.now() - device_history.get(d['ip'], {}).get('first_seen', datetime.now())).total_seconds() < 300

    new_count = sum(1 for d in online_devices if d.get('is_new', False))

    # Check for highlighted device (optional feature)
    highlight_online = False
    highlight_device = None
    if HIGHLIGHT_IP:
        highlight_online = any(d['ip'] == HIGHLIGHT_IP for d in online_devices)
        highlight_device = next((d for d in online_devices if d['ip'] == HIGHLIGHT_IP), None)
    elif HIGHLIGHT_NAME:
        highlight_device = next((d for d in online_devices if HIGHLIGHT_NAME.lower() in d.get('name', '').lower()), None)
        highlight_online = highlight_device is not None

    # Build online rows
    online_rows = ""
    for d in online_devices:
        if d['ip'] == ROUTER_IP:
            continue
        status_class = 'status-new' if d.get('is_new') else 'status-online'
        status_text = 'NEW!' if d.get('is_new') else 'Online'

        # Check if this is the highlighted device
        is_highlighted = (HIGHLIGHT_IP and d['ip'] == HIGHLIGHT_IP) or (HIGHLIGHT_NAME and HIGHLIGHT_NAME.lower() in d.get('name', '').lower())
        row_class = 'highlight-device' if is_highlighted else ''

        signal = d.get('signal', 'N/A')
        signal_class = ''
        if signal != 'N/A' and 'dBm' in str(signal):
            try:
                val = int(str(signal).replace(' dBm', '').replace('dBm', ''))
                signal_class = 'rssi-strong' if val >= -50 else 'rssi-medium' if val >= -65 else 'rssi-weak'
            except:
                pass

        vendor = lookup_vendor(d.get('mac', ''))
        online_rows += f'''<tr class="{row_class}">
            <td><strong>{d.get('name', 'Unknown')}</strong></td>
            <td><a href="http://{d['ip']}" target="_blank">{d['ip']}</a></td>
            <td>{d.get('mac', 'Unknown')}</td>
            <td class="vendor-cell">{vendor}</td>
            <td>{d.get('connection', 'WiFi')}</td>
            <td class="{signal_class}">{signal}</td>
            <td><span class="status {status_class}">{status_text}</span></td>
        </tr>'''

    # Build offline rows
    offline_rows = ""
    for d in offline_devices:
        vendor = lookup_vendor(d.get('mac', ''))
        offline_rows += f'''<tr>
            <td><strong>{d.get('name', 'Unknown')}</strong></td>
            <td><a href="http://{d['ip']}" target="_blank">{d['ip']}</a></td>
            <td>{d.get('mac', 'Unknown')}</td>
            <td class="vendor-cell">{vendor}</td>
            <td><span class="status status-offline">Offline</span></td>
        </tr>'''

    # Highlighted device status box (optional)
    highlight_status = ""
    if HIGHLIGHT_IP or HIGHLIGHT_NAME:
        device_label = HIGHLIGHT_NAME if HIGHLIGHT_NAME else f"Device {HIGHLIGHT_IP}"
        if highlight_online and highlight_device:
            highlight_status = f'''<div class="highlight-box highlight-online"><h3>{device_label}: ONLINE</h3>
                <p><span class="prefix">&gt;</span> IP: <strong><a href="http://{highlight_device['ip']}" target="_blank">{highlight_device['ip']}</a></strong></p>
                <p class="highlight-link"><a href="http://{highlight_device['ip']}" target="_blank">Open Device Dashboard</a></p></div>'''
        else:
            highlight_status = f'''<div class="highlight-box"><h3>{device_label}: OFFLINE</h3>
                <p><span class="prefix">&gt;</span> Last Known IP: <strong>{HIGHLIGHT_IP if HIGHLIGHT_IP else 'Unknown'}</strong></p></div>'''

    # WiFi info box
    wifi_box = ""
    if wifi_info:
        wifi_box = f'''<div class="card">
            <h3>Your WiFi Connection</h3>
            <table>
                <tr><td><strong>Network</strong></td><td>{wifi_info.get('ssid', 'N/A')}</td></tr>
                <tr><td><strong>Signal</strong></td><td>{wifi_info.get('signal', 'N/A')}</td></tr>
                <tr><td><strong>Speed</strong></td><td>{wifi_info.get('speed', 'N/A')} Mbps</td></tr>
                <tr><td><strong>Channel</strong></td><td>{wifi_info.get('channel', 'N/A')}</td></tr>
                <tr><td><strong>Band</strong></td><td>{wifi_info.get('band', 'N/A')}</td></tr>
            </table>
        </div>'''

    html = f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>RouterRadar - Network Monitor</title>
    <style>
        :root {{
            --bg-primary: #FFFFFF; --bg-card: #F9F9F9; --bg-alt: #F5F5F5; --bg-highlight: #000000;
            --text-primary: #000000; --text-secondary: #333333; --text-muted: #666666; --text-on-highlight: #FFFFFF;
            --border-primary: #000000; --border-subtle: #DDDDDD; --accent: #000000;
            --status-online: #000000; --status-new: #FFD700; --status-offline-bg: #F5F5F5; --status-offline-text: #666666;
            --highlight-bg: #FFFACD; --highlight-online-bg: #228B22; --link-color: #000000;
        }}
        [data-theme="dark-night"] {{
            --bg-primary: #0a0a0a; --bg-card: #171717; --bg-alt: #262626; --bg-highlight: #262626;
            --text-primary: #d4d4d4; --text-secondary: #a3a3a3; --text-muted: #737373; --text-on-highlight: #FFFFFF;
            --border-primary: #262626; --border-subtle: #404040; --accent: #737373;
            --status-online: #d4d4d4; --status-new: #FFD700; --status-offline-bg: #171717; --status-offline-text: #737373;
            --highlight-bg: #2a2a1a; --highlight-online-bg: #1a3a1a; --link-color: #d4d4d4;
        }}
        [data-theme="midnight-blue"] {{
            --bg-primary: #0d1b2a; --bg-card: #1b263b; --bg-alt: #1b263b; --bg-highlight: #415a77;
            --text-primary: #e0e1dd; --text-secondary: #778da9; --text-muted: #415a77; --text-on-highlight: #e0e1dd;
            --border-primary: #415a77; --border-subtle: #1b263b; --accent: #778da9;
            --status-online: #e0e1dd; --status-new: #FFD700; --status-offline-bg: #1b263b; --status-offline-text: #778da9;
            --highlight-bg: #1b263b; --highlight-online-bg: #1a3a1a; --link-color: #778da9;
        }}
        [data-theme="cyber-green"] {{
            --bg-primary: #0a0a0a; --bg-card: #111111; --bg-alt: #1a1a1a; --bg-highlight: #001a00;
            --text-primary: #00ff00; --text-secondary: #00cc00; --text-muted: #008800; --text-on-highlight: #00ff00;
            --border-primary: #00ff00; --border-subtle: #004400; --accent: #00ff00;
            --status-online: #00ff00; --status-new: #FFD700; --status-offline-bg: #111111; --status-offline-text: #008800;
            --highlight-bg: #002200; --highlight-online-bg: #003300; --link-color: #00ff00;
        }}
        [data-theme="warm-sunset"] {{
            --bg-primary: #1a1a2e; --bg-card: #16213e; --bg-alt: #0f3460; --bg-highlight: #e94560;
            --text-primary: #eee2dc; --text-secondary: #bab2b5; --text-muted: #8e7f7f; --text-on-highlight: #ffffff;
            --border-primary: #e94560; --border-subtle: #0f3460; --accent: #e94560;
            --status-online: #eee2dc; --status-new: #FFD700; --status-offline-bg: #16213e; --status-offline-text: #8e7f7f;
            --highlight-bg: #16213e; --highlight-online-bg: #1a3a1a; --link-color: #e94560;
        }}
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: 'Courier New', monospace; font-size: 13px; line-height: 1.6; background: var(--bg-primary); color: var(--text-primary); padding: 40px; max-width: 1200px; margin: 0 auto; transition: all 0.3s; }}
        a {{ color: var(--link-color); text-decoration: none; }} a:hover {{ text-decoration: underline; }}
        .theme-toggle {{ position: fixed; top: 20px; right: 20px; z-index: 1000; }}
        .theme-toggle select {{ font-family: 'Courier New', monospace; font-size: 11px; padding: 8px 12px; background: var(--bg-highlight); color: var(--text-on-highlight); border: 2px solid var(--border-primary); cursor: pointer; text-transform: uppercase; }}
        header {{ text-align: center; border-bottom: 3px solid var(--border-primary); padding-bottom: 30px; margin-bottom: 40px; }}
        h1 {{ font-size: 28px; text-transform: uppercase; letter-spacing: 3px; margin-bottom: 10px; }}
        .live-indicator {{ display: inline-block; width: 12px; height: 12px; background: #00FF00; border-radius: 50%; margin-right: 10px; animation: pulse 1s infinite; border: 2px solid var(--border-primary); }}
        @keyframes pulse {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.5; }} }}
        .subtitle {{ font-size: 14px; text-transform: uppercase; letter-spacing: 2px; color: var(--text-secondary); }}
        .timestamp {{ font-size: 11px; text-transform: uppercase; letter-spacing: 1px; margin-top: 15px; color: var(--text-muted); }}
        .data-source {{ font-size: 10px; color: var(--text-muted); margin-top: 5px; }}
        h2 {{ font-size: 16px; text-transform: uppercase; letter-spacing: 2px; border-bottom: 2px solid var(--border-primary); padding-bottom: 10px; margin: 40px 0 20px 0; }}
        .stats-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 20px; margin: 30px 0; }}
        .stat-box {{ border: 2px solid var(--border-primary); padding: 20px; text-align: center; background: var(--bg-card); }}
        .stat-number {{ font-size: 28px; font-weight: bold; }}
        .stat-label {{ font-size: 11px; text-transform: uppercase; color: var(--text-muted); margin-top: 5px; }}
        .highlight-box {{ background: var(--bg-highlight); color: var(--text-on-highlight); padding: 20px 25px; margin: 25px 0; border: 2px solid var(--border-primary); }}
        .highlight-box h3 {{ border-bottom: 1px solid var(--border-subtle); padding-bottom: 10px; margin-bottom: 15px; font-size: 14px; text-transform: uppercase; letter-spacing: 1px; }}
        .highlight-box p {{ margin: 8px 0; }} .highlight-box .prefix {{ opacity: 0.6; }}
        .highlight-box a {{ color: var(--text-on-highlight); text-decoration: underline; }}
        .highlight-box.highlight-online {{ background: var(--highlight-online-bg); }}
        .highlight-link {{ margin-top: 15px; padding-top: 10px; border-top: 1px solid var(--border-subtle); }}
        table {{ width: 100%; border-collapse: collapse; margin: 20px 0 30px 0; font-size: 12px; }}
        th {{ background: var(--bg-highlight); color: var(--text-on-highlight); text-transform: uppercase; font-size: 11px; letter-spacing: 1px; padding: 12px; border: 1px solid var(--border-primary); text-align: left; }}
        td {{ border: 1px solid var(--border-primary); padding: 10px 12px; vertical-align: top; background: var(--bg-card); }}
        tr:nth-child(even) td {{ background: var(--bg-alt); }}
        .card {{ border: 2px solid var(--border-primary); padding: 20px; margin: 20px 0; background: var(--bg-card); }}
        .card h3 {{ font-size: 14px; text-transform: uppercase; letter-spacing: 1px; margin-bottom: 15px; padding-bottom: 10px; border-bottom: 1px solid var(--border-subtle); }}
        .card table {{ margin: 0; }}
        .status {{ display: inline-block; padding: 3px 8px; font-size: 10px; text-transform: uppercase; letter-spacing: 1px; }}
        .status-online {{ background: var(--status-online); color: var(--bg-primary); }}
        .status-offline {{ background: var(--status-offline-bg); border: 1px solid var(--border-subtle); color: var(--status-offline-text); }}
        .status-new {{ background: var(--status-new); color: #000; font-weight: bold; }}
        .highlight-device td {{ background: var(--highlight-bg) !important; border-left: 4px solid var(--accent) !important; }}
        .rssi-strong {{ color: #00AA00; font-weight: bold; }}
        .rssi-medium {{ color: #AAAA00; }}
        .rssi-weak {{ color: #AA0000; }}
        .vendor-cell {{ font-size: 11px; color: var(--text-secondary); max-width: 150px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
        footer {{ border-top: 2px solid var(--border-primary); padding-top: 20px; margin-top: 40px; text-align: center; font-size: 11px; color: var(--text-muted); }}
        .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; }}
    </style>
</head>
<body>
    <div class="theme-toggle">
        <select id="themeSelect" onchange="changeTheme(this.value)">
            <option value="light">Light</option>
            <option value="dark-night">Dark Night</option>
            <option value="midnight-blue">Midnight Blue</option>
            <option value="cyber-green">Cyber Green</option>
            <option value="warm-sunset">Warm Sunset</option>
        </select>
    </div>
    <header>
        <h1><span class="live-indicator"></span>RouterRadar</h1>
        <div class="subtitle">LanScope Network Monitor</div>
        <div class="timestamp">Last Update: {scan_time} | Uptime: {uptime}</div>
        <div class="data-source">Router Data: {router_time} | ARP Scan: {last_scan_time.strftime('%H:%M:%S') if last_scan_time else 'N/A'} | {debug_info}</div>
    </header>

    <h2>Gateway Information</h2>
    <div class="highlight-box">
        <h3>Router Gateway</h3>
        <p><span class="prefix">&gt;</span> Gateway: <strong><a href="http://{ROUTER_IP}" target="_blank">{ROUTER_IP}</a></strong></p>
        <p><span class="prefix">&gt;</span> Your PC: <strong>{local_ip} ({hostname})</strong></p>
        <p><span class="prefix">&gt;</span> Network: <strong>{'.'.join(ROUTER_IP.split('.')[:3])}.0/24</strong></p>
        <p><span class="prefix">&gt;</span> WAN IP (Public): <strong>{public_ip}</strong></p>
        <p><span class="prefix">&gt;</span> Internet: <strong>{connection_status.get('internet_status', connection_status.get('wan_status', 'Active'))}</strong></p>
        <p><span class="prefix">&gt;</span> Clients Connected: <strong>{connection_status.get('clients', len(online_devices))}</strong></p>
        <p><span class="prefix">&gt;</span> Admin: <a href="http://{ROUTER_IP}" target="_blank">http://{ROUTER_IP}</a></p>
    </div>

    <h2>Network Statistics</h2>
    <div class="stats-grid">
        <div class="stat-box"><div class="stat-number">{len(online_devices)}</div><div class="stat-label">Online</div></div>
        <div class="stat-box"><div class="stat-number">{len(offline_devices)}</div><div class="stat-label">Offline</div></div>
        <div class="stat-box"><div class="stat-number">{len(router_all)}</div><div class="stat-label">Known Devices</div></div>
        <div class="stat-box"><div class="stat-number">{new_count}</div><div class="stat-label">New</div></div>
        <div class="stat-box"><div class="stat-number">{len(device_history)}</div><div class="stat-label">Tracked</div></div>
    </div>

    {highlight_status}

    <h2>Online Devices ({len(online_devices)})</h2>
    <table>
        <thead><tr><th>Host Name</th><th>IP Address</th><th>MAC Address</th><th>Vendor</th><th>Connection</th><th>Signal</th><th>Status</th></tr></thead>
        <tbody>{online_rows if online_rows else '<tr><td colspan="7">No devices detected...</td></tr>'}</tbody>
    </table>

    <h2>Offline Devices ({len(offline_devices)})</h2>
    <table>
        <thead><tr><th>Host Name</th><th>IP Address</th><th>MAC Address</th><th>Vendor</th><th>Status</th></tr></thead>
        <tbody>{offline_rows if offline_rows else '<tr><td colspan="5">All devices online!</td></tr>'}</tbody>
    </table>

    <h2>Network Details</h2>
    <div class="grid-2">
        {wifi_box}
        <div class="card">
            <h3>Quick Links</h3>
            <table>
                <tr><td><a href="http://{ROUTER_IP}" target="_blank">Router Admin</a></td><td>{ROUTER_IP}</td></tr>
            </table>
        </div>
    </div>

    <footer>
        <p>ROUTERRADAR | LanScope Network Monitor</p>
        <p>localhost:{SERVER_PORT} | <a href="https://github.com/Ringmast4r/Router-Rader" target="_blank">GitHub</a></p>
    </footer>

    <script>
        function changeTheme(theme) {{
            if (theme === 'light') {{ document.body.removeAttribute('data-theme'); }}
            else {{ document.body.setAttribute('data-theme', theme); }}
            localStorage.setItem('routerradar-theme', theme);
        }}
        const savedTheme = localStorage.getItem('routerradar-theme') || 'dark-night';
        document.getElementById('themeSelect').value = savedTheme;
        changeTheme(savedTheme);
    </script>
</body>
</html>'''
    return html

class RouterRadarHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ['/', '/index.html']:
            self.send_response(200)
            self.send_header('Content-type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(generate_html().encode('utf-8'))
        elif self.path == '/api/devices':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps({
                'online': router_devices.get('online', []),
                'offline': router_devices.get('offline', []),
                'timestamp': datetime.now().isoformat()
            }, default=str).encode())
        elif self.path == '/api/status':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps({
                'connection': connection_status,
                'uptime': str(datetime.now() - session_start).split('.')[0],
                'last_router_fetch': last_router_fetch.isoformat() if last_router_fetch else None,
                'last_arp_scan': last_scan_time.isoformat() if last_scan_time else None
            }, default=str).encode())
        elif self.path == '/favicon.ico':
            self.send_response(200)
            self.send_header('Content-type', 'image/x-icon')
            self.end_headers()
            ico_data = b'\x00\x00\x01\x00\x01\x00\x01\x01\x00\x00\x01\x00\x18\x00\x30\x00\x00\x00\x16\x00\x00\x00\x28\x00\x00\x00\x01\x00\x00\x00\x02\x00\x00\x00\x01\x00\x18\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00'
            self.wfile.write(ico_data)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        print(f"  [{datetime.now().strftime('%H:%M:%S')}] {args[0]}")

def main():
    server = HTTPServer((SERVER_HOST, SERVER_PORT), RouterRadarHandler)
    print("=" * 60)
    print("   ROUTERRADAR - Network Monitor for Xfinity Routers")
    print("=" * 60)
    print(f"\n  Server: http://localhost:{SERVER_PORT}")
    print(f"  Router: http://{ROUTER_IP}")
    print("\n  Press Ctrl+C to stop")
    print("=" * 60)

    # Initial fetch
    print("\n  Fetching router data...")
    router_data = fetch_router_data()
    if router_data:
        print(f"  Router: {len(router_data.get('online', []))} online, {len(router_data.get('offline', []))} offline")
    else:
        print("  Router: Could not fetch (will use ARP scan only)")

    run_arp_scan()
    print(f"  ARP: {len(scan_results)} devices")
    print("\n  Requests:")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n\nRouterRadar stopped.")

if __name__ == '__main__':
    main()
