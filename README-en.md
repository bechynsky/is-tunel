# Secure Remote Access to Internal IS

The system allows access to a web application running on an internal network from any BYOD device (phone, tablet, PC) over the public internet. No inbound port to the internal network is opened — the connection is always initiated by the internal system outward.

## Architecture

The solution consists of three zones:

| Zone | Location | Components |
|------|----------|------------|
| **VPS (broker)** | Public cloud | [WireGuard](https://www.wireguard.com/) server, [Rathole](https://github.com/rapiz1/rathole) server, [CoreDNS](https://coredns.io/), [Caddy](https://caddyserver.com/) |
| **Internal system** | Private network | Web application (IS), [Rathole](https://github.com/rapiz1/rathole) client |
| **BYOD device** | Anywhere | [WireGuard](https://www.wireguard.com/) client, web browser |

### Data Flow

```
BYOD ──WireGuard (UDP 51820)──► VPS ◄──Rathole (TCP 2333)── Internal system
  │                               │                              │
  │  https://is.home.arpa         │  Caddy (TLS termination)     │  Web app
  └───────DNS (10.13.13.1)───────►│  CoreDNS (private zone)      │  127.0.0.1:8000
                                  │  127.0.0.1:8000 ◄────────────┘
```

### Security Layers

1. **WireGuard VPN** — access to IS only through an encrypted tunnel
2. **Noise Protocol** — rathole tunnel encrypted (ChaChaPoly + Curve25519)
3. **Private DNS** — domain `is.home.arpa` accessible only within the VPN
4. **Internal TLS** — Caddy with internal CA (`tls internal`)
5. **Kill switch** — stopping the rathole client immediately disconnects the IS
6. **No inbound** — internal network does not open any inbound port
7. **Backend isolation** — rathole endpoint listens on `127.0.0.1:8000` (localhost), not accessible via VPN or internet — access to IS is only possible through Caddy with TLS

## Prerequisites

### VPS (cloud broker)

- Linux server with a public IP address
- Docker + Docker Compose
- Open firewall ports:
  - `UDP 51820` — WireGuard
  - `TCP 2333` — Rathole
  - `TCP 22` — SSH (management)
- Blocked ports: `TCP 80`, `TCP 443`, `TCP 53` (must not be accessible from the internet)

### Internal System

- Web application running on `127.0.0.1:8000`
- Rathole client (binary or Docker container)
- Outbound access to `VPS_IP:2333` (TCP)

### BYOD Device

- WireGuard app ([Android](https://play.google.com/store/apps/details?id=com.wireguard.android) / [iOS](https://apps.apple.com/app/wireguard/id1441195209) / [Windows](https://www.wireguard.com/install/) / [macOS](https://apps.apple.com/app/wireguard/id1451685025))
- Web browser

## Project Files

| File | Purpose | Location |
|------|---------|----------|
| `docker-compose.yml` | Definition of all containers on VPS | VPS |
| `rathole-server.toml` | Rathole server configuration (Noise encryption) | VPS |
| `coredns.config` | CoreDNS — private DNS zone `home.arpa` | VPS |
| `caddy.config` | Caddy — TLS termination and reverse proxy | VPS |
| `rathole-client.toml` | Rathole client configuration | Internal system |
| `rathole-key-generator.py` | X25519 key generator for Noise Protocol | Utility |

## IP Address Overview

| IP Address | Meaning | Where to configure |
|-----------|---------|-------------------|
| `<VPS_IP>` | Public IP address of the VPS | `docker-compose.yml` (`SERVERURL`), `rathole-client.toml` (`remote_addr`) |
| `10.13.13.0/24` | WireGuard VPN network subnet | `docker-compose.yml` (`INTERNAL_SUBNET`, `ALLOWEDIPS`) |
| `10.13.13.1` | VPS IP address within VPN (gateway) | `docker-compose.yml` (`PEERDNS`), `coredns.config` (`bind`, DNS record), `caddy.config` (`bind`) |
| `127.0.0.1:8000` | Web application (IS) on internal system / Rathole endpoint on VPS | `rathole-client.toml` (`local_addr`), `rathole-server.toml` (`bind_addr` of service), `caddy.config` (`reverse_proxy`) — or `host.docker.internal:8000` in Docker |
| `0.0.0.0:2333` | Rathole server — listens on all interfaces | `rathole-server.toml` (`bind_addr` of server) |
| `1.1.1.1`, `8.8.8.8` | Public DNS servers (forward for queries outside `home.arpa`) | `coredns.config` (`forward`) |

### IP Address Consistency Across Files

When changing an IP address, it must be updated in **all** files where it appears. The following table shows which addresses must match:

| Change | Files to update |
|--------|-----------------|
| **VPS public IP** (`<VPS_IP>`) | `docker-compose.yml` → `SERVERURL`, `rathole-client.toml` → `remote_addr` |
| **VPN gateway** (`10.13.13.1`) | `docker-compose.yml` → `PEERDNS`, `coredns.config` → `bind` + DNS record (3×), `caddy.config` → `bind` |
| **VPN subnet** (`10.13.13.0/24`) | `docker-compose.yml` → `INTERNAL_SUBNET` + `ALLOWEDIPS` — must match VPN gateway above |
| **Web application port** (`:8000`) | `rathole-server.toml` → `bind_addr` of service (`127.0.0.1:8000`), `rathole-client.toml` → `local_addr`, `caddy.config` → `reverse_proxy` (`127.0.0.1:8000`) |
| **Rathole port** (`:2333`) | `rathole-server.toml` → `bind_addr` of server, `rathole-client.toml` → `remote_addr` |

---

## Step-by-Step Deployment

### 1) VPS Preparation

Log in to the VPS and create a working directory:

```bash
mkdir -p ~/is-tunnel && cd ~/is-tunnel
```

### 2) Upload Configuration Files

Upload these files to the VPS:

```bash
# From local machine (adjust path and user)
scp docker-compose.yml rathole-server.toml coredns.config caddy.config user@VPS_IP:~/is-tunnel/
```

### 3) Edit Configuration

Configuration files contain placeholders that must be replaced with actual values:

| Placeholder | Replace with | Files |
|-------------|-------------|-------|
| `<VPS_IP>` | Public IP address of your VPS | `docker-compose.yml`, `rathole-client.toml` |
| `<RATHOLE_TOKEN>` | Shared secret token (any string or UUID) — must be the same on server and client | `rathole-server.toml`, `rathole-client.toml` |
| `<SERVER_PRIVATE_KEY>` | Private key generated in step 4 | `rathole-server.toml` |
| `<SERVER_PUBLIC_KEY>` | Public key generated in step 4 | `rathole-client.toml` |

A token can be generated for example like this:

```bash
uuidgen   # Linux / macOS
# or any secure string
```

### 4) Generate Encryption Keys

On a machine with Python and the `cryptography` library:

```bash
pip install cryptography
python rathole-key-generator.py
```

Output:

```
Private key: <BASE64_PRIVATE>
Public key:  <BASE64_PUBLIC>
```

- `Private key` → insert into `rathole-server.toml` as `local_private_key`
- `Public key` → insert into `rathole-client.toml` as `remote_public_key`

### 5) Start Containers on VPS

```bash
cd ~/is-tunnel

# 1. Start WireGuard (creates peer configuration)
docker compose up -d wireguard

# 2. Display QR code for BYOD device
docker exec wireguard /app/show-peer mobil

# 3. Start remaining services
docker compose up -d coredns rathole caddy
```

### 6) Verify Services on VPS

```bash
sudo ss -ltnup | grep -E ':443|:53|:2333|:8000'
```

Expected output:

| Address | Service | Access |
|---------|---------|--------|
| `10.13.13.1:443` | Caddy | VPN only |
| `10.13.13.1:53` | CoreDNS | VPN only |
| `0.0.0.0:2333` | Rathole server | internet (for client from internal network) |
| `127.0.0.1:8000` | Rathole endpoint | localhost only (backend for Caddy) |

### 7) Start Rathole Client on Internal Network

#### Option A: Native binary (recommended)

Download [rathole](https://github.com/rapiz1/rathole/releases) and run:

```powershell
# Windows
.\rathole.exe --client rathole-client.toml
```

```bash
# Linux
./rathole --client rathole-client.toml
```

#### Option B: Docker container

```bash
docker run -d --name rathole-client \
  --network host \
  -v ./rathole-client.toml:/app/config.toml:ro \
  rapiz1/rathole --client /app/config.toml
```

> **Note about Docker and `127.0.0.1`:** If the rathole client runs in a container, `127.0.0.1` points to the container's loopback, not the host system. Solutions:
> - Use `network_mode: host` in Docker Compose, or
> - Change `local_addr` to `host.docker.internal:8000` (Docker Desktop on Windows/macOS)

### 8) Export Internal CA for BYOD

Caddy with `tls internal` creates its own certificate authority. For HTTPS without warnings, it must be added to the BYOD device once:

```bash
docker exec caddy cat /data/caddy/pki/authorities/local/root.crt > root.crt
```

Transfer this `root.crt` file to the BYOD device and install it (see BYOD section below).

---

## BYOD Device Setup

### Android

#### WireGuard

1. Install [WireGuard from Google Play](https://play.google.com/store/apps/details?id=com.wireguard.android)
2. Open the app → **+** → **Scan from QR code**
3. Scan the QR code from step 5
4. Verify that **Interface → DNS Servers** is set to `10.13.13.1`
5. Activate the tunnel

#### Internal CA Installation (root.crt)

1. Transfer `root.crt` to the phone (email, cloud, USB...)
2. **Settings → Security → Encryption & credentials → Install certificate → CA certificate**
3. Select the `root.crt` file and confirm installation
4. Some Android versions require a screen lock to be set

#### Troubleshooting on Android

| Problem | Cause | Solution |
|---------|-------|----------|
| `ERR_NAME_NOT_RESOLVED` | DNS queries bypass VPN | **Settings → Network → Private DNS → Off**. Secure DNS (DoH/DoT) bypasses VPN DNS |
| `ERR_NAME_NOT_RESOLVED` | DNS missing in WireGuard profile | Verify that DNS = `10.13.13.1` in peer configuration |
| "Network may be monitored" warning | Installed user CA certificate | Normal behavior, ignore |
| `NET::ERR_CERT_AUTHORITY_INVALID` | CA certificate not installed or untrusted | Reinstall `root.crt` as CA certificate (not as "VPN and apps") |
| WireGuard connects but web doesn't load | Tunnel works but backend is disconnected | Verify that the rathole client on the internal network is running |
| Slow connection | MTU collision | Set MTU to `1280` in WireGuard profile |

### iOS (iPhone / iPad)

#### WireGuard

1. Install [WireGuard from App Store](https://apps.apple.com/app/wireguard/id1441195209)
2. Open the app → **Add a tunnel** → **Create from QR code**
3. Scan the QR code
4. Allow adding VPN configuration (system dialog)
5. Activate the tunnel

#### Internal CA Installation (root.crt)

1. Transfer `root.crt` to the device (AirDrop, email, iCloud...)
2. Open the file → "Profile Downloaded" → **Settings → General → VPN & Device Management → Downloaded Profile** → **Install**
3. **Settings → General → About → Certificate Trust Settings** → enable trust for the installed root certificate

> On iOS, step 3 is mandatory — without it, the system does not trust the certificate even after installation.

#### Troubleshooting on iOS

| Problem | Cause | Solution |
|---------|-------|----------|
| `ERR_NAME_NOT_RESOLVED` | iCloud Private Relay / Limit IP tracking | **Settings → Safari → Hide IP Address → Off** and **Settings → Wi-Fi → (network) → Limit IP Address Tracking → Off** |
| `ERR_NAME_NOT_RESOLVED` | Encrypted DNS profile from carrier | **Settings → General → VPN & Device Management** → remove any DNS profiles |
| HTTPS warning even after CA installation | Trust not enabled | Step 3 above: **Certificate Trust Settings** |
| WireGuard disconnects in background | iOS aggressive battery management | In WireGuard settings enable "On-Demand" → rule "Always" |

### Windows / macOS

#### WireGuard

1. Download and install [WireGuard](https://www.wireguard.com/install/)
2. **Add Tunnel** → import configuration file (export from VPS: `~/is-tunnel/wg-config/peer_mobil/peer_mobil.conf`)
3. Activate the tunnel

#### Internal CA Installation (root.crt)

**Windows:**
1. Double-click `root.crt`
2. **Install Certificate** → **Current User** → **Place in store: Trusted Root Certification Authorities** → Finish

**macOS:**
1. Double-click `root.crt` → Keychain Access opens
2. Find the certificate → double-click → **Trust → Always Trust**

---

## Verification

### From BYOD device (VPN enabled)

Open in browser: `https://is.home.arpa`

### Isolation Verification

1. **Disable VPN** → `is.home.arpa` must not resolve
2. **From internet outside VPN:** `curl -vk https://VPS_IP` → connection must fail
3. **Kill switch:** stop the rathole client on the internal network → web stops working, VPN stays active

---

## Management and Maintenance

### Adding Another BYOD Device (peer)

In `docker-compose.yml` change `PEERS`:

```yaml
- PEERS=mobil,tablet,pc
```

Then:

```bash
docker compose up -d wireguard --force-recreate
docker exec wireguard /app/show-peer tablet
```

Each new peer gets its own QR code and configuration.

### Quick IS Disconnection from Internet

```bash
# On the internal system — stop the rathole client
# Immediately breaks the tunnel, VPS has no backend, web stops working

# Native binary: Ctrl+C or terminate process
# Docker:
docker stop rathole-client
```

### Container Updates

```bash
cd ~/is-tunnel
docker compose pull
docker compose up -d
```

### View Logs

```bash
docker logs wireguard
docker logs rathole
docker logs coredns
docker logs caddy
```

---

## General Troubleshooting

| Problem | Diagnostics | Solution |
|---------|-------------|----------|
| Rathole client: `Connection refused 127.0.0.1:8000` | Web server not running or rathole is in a container | Start the web server; for Docker use `network_mode: host` or `host.docker.internal` |
| CoreDNS not responding | `dig @10.13.13.1 is.home.arpa` from VPS | `docker compose restart coredns`; verify Corefile has `bind 10.13.13.1` |
| Caddy returns 502 Bad Gateway | Backend (rathole endpoint) unavailable | Verify that rathole client is running and `ss -ltnup \| grep 8000` shows `127.0.0.1:8000` |
| WireGuard won't connect | Firewall blocking UDP 51820 | Check firewall / NSG rules on VPS |
| Noise handshake fails | Incorrect keys | Regenerate keys using `rathole-key-generator.py` and update both TOML files |
