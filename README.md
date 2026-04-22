# Bezpečný vzdálený přístup k internímu IS

Systém umožňuje přístup k webové aplikaci běžící v interní síti z libovolného BYOD zařízení (mobil, tablet, PC) přes veřejný internet. Žádný příchozí port do interní sítě není otevřen — spojení vždy iniciuje interní systém směrem ven.

## Architektura

Řešení se skládá ze tří zón:

| Zóna | Umístění | Komponenty |
|------|----------|------------|
| **VPS (broker)** | Veřejný cloud | [WireGuard](https://www.wireguard.com/) server, [Rathole](https://github.com/rapiz1/rathole) server, [CoreDNS](https://coredns.io/), [Caddy](https://caddyserver.com/) |
| **Interní systém** | Privátní síť | Webová aplikace (IS), [Rathole](https://github.com/rapiz1/rathole) klient |
| **BYOD zařízení** | Kdekoli | [WireGuard](https://www.wireguard.com/) klient, webový prohlížeč |

### Datový tok

```
BYOD ──WireGuard (UDP 51820)──► VPS ◄──Rathole (TCP 2333)── Interní systém
  │                               │                              │
  │  https://is.home.arpa         │  Caddy (TLS terminace)       │  Web app
  └───────DNS (10.13.13.1)───────►│  CoreDNS (privátní zóna)     │  127.0.0.1:8000
                                  │  127.0.0.1:8000 ◄────────────┘
```

### Bezpečnostní vrstvy

1. **WireGuard VPN** — přístup k IS pouze přes šifrovaný tunel
2. **Noise Protocol** — rathole tunel šifrován (ChaChaPoly + Curve25519)
3. **Privátní DNS** — doména `is.home.arpa` dostupná jen uvnitř VPN
4. **Interní TLS** — Caddy s interní CA (`tls internal`)
5. **Kill switch** — zastavení rathole klienta okamžitě odpojí IS
6. **Žádný inbound** — interní síť neotevírá žádný příchozí port
7. **Izolace backendu** — rathole endpoint naslouchá na `127.0.0.1:8000` (localhost), není přístupný přes VPN ani internet — přístup k IS je možný výhradně přes Caddy s TLS

## Prerekvizity

### VPS (broker v cloudu)

- Linux server s veřejnou IP adresou
- Docker + Docker Compose
- Otevřené porty ve firewallu:
  - `UDP 51820` — WireGuard
  - `TCP 2333` — Rathole
  - `TCP 22` — SSH (správa)
- Blokované porty: `TCP 80`, `TCP 443`, `TCP 53` (nesmí být přístupné z internetu)

### Interní systém

- Webová aplikace běžící na `127.0.0.1:8000`
- Rathole klient (binárka nebo Docker kontejner)
- Odchozí přístup na `VPS_IP:2333` (TCP)

### BYOD zařízení

- Aplikace WireGuard ([Android](https://play.google.com/store/apps/details?id=com.wireguard.android) / [iOS](https://apps.apple.com/app/wireguard/id1441195209) / [Windows](https://www.wireguard.com/install/) / [macOS](https://apps.apple.com/app/wireguard/id1451685025))
- Webový prohlížeč

## Soubory v projektu

| Soubor | Účel | Umístění |
|--------|------|----------|
| `docker-compose.yml` | Definice všech kontejnerů na VPS | VPS |
| `rathole-server.toml` | Konfigurace Rathole serveru (Noise šifrování) | VPS |
| `coredns.config` | CoreDNS — privátní DNS zóna `home.arpa` | VPS |
| `caddy.config` | Caddy — TLS terminace a reverse proxy | VPS |
| `rathole-client.toml` | Konfigurace Rathole klienta | Interní systém |
| `rathole-key-generator.py` | Generátor X25519 klíčů pro Noise Protocol | Pomocný nástroj |

## Přehled IP adres

| IP adresa | Význam | Kde se nastavuje |
|-----------|--------|------------------|
| `<VPS_IP>` | Veřejná IP adresa VPS | `docker-compose.yml` (`SERVERURL`), `rathole-client.toml` (`remote_addr`) |
| `10.13.13.0/24` | Subnet WireGuard VPN sítě | `docker-compose.yml` (`INTERNAL_SUBNET`, `ALLOWEDIPS`) |
| `10.13.13.1` | IP adresa VPS uvnitř VPN (gateway) | `docker-compose.yml` (`PEERDNS`), `coredns.config` (`bind`, DNS záznam), `caddy.config` (`bind`) |
| `127.0.0.1:8000` | Webová aplikace (IS) na interním systému / Rathole endpoint na VPS | `rathole-client.toml` (`local_addr`), `rathole-server.toml` (`bind_addr` služby), `caddy.config` (`reverse_proxy`) — případně `host.docker.internal:8000` v Dockeru |
| `0.0.0.0:2333` | Rathole server — naslouchá na všech rozhraních | `rathole-server.toml` (`bind_addr` serveru) |
| `1.1.1.1`, `8.8.8.8` | Veřejné DNS servery (forward pro dotazy mimo `home.arpa`) | `coredns.config` (`forward`) |

### Konzistence IP adres mezi soubory

Při změně IP adresy je nutné ji aktualizovat ve **všech** souborech, kde se vyskytuje. Následující tabulka ukazuje, které adresy se musí shodovat:

| Změna | Soubory k úpravě |
|-------|-------------------|
| **Veřejná IP VPS** (`<VPS_IP>`) | `docker-compose.yml` → `SERVERURL`, `rathole-client.toml` → `remote_addr` |
| **VPN gateway** (`10.13.13.1`) | `docker-compose.yml` → `PEERDNS`, `coredns.config` → `bind` + DNS záznam (3×), `caddy.config` → `bind` |
| **VPN subnet** (`10.13.13.0/24`) | `docker-compose.yml` → `INTERNAL_SUBNET` + `ALLOWEDIPS` — musí odpovídat VPN gateway výše |
| **Port webové aplikace** (`:8000`) | `rathole-server.toml` → `bind_addr` služby (`127.0.0.1:8000`), `rathole-client.toml` → `local_addr`, `caddy.config` → `reverse_proxy` (`127.0.0.1:8000`) |
| **Port Rathole** (`:2333`) | `rathole-server.toml` → `bind_addr` serveru, `rathole-client.toml` → `remote_addr` |

---

## Nasazení krok za krokem

### 1) Příprava VPS

Přihlas se na VPS a vytvoř pracovní adresář:

```bash
mkdir -p ~/is-tunnel && cd ~/is-tunnel
```

### 2) Nahrání konfiguračních souborů

Nahraj na VPS tyto soubory:

```bash
# Z lokálního stroje (uprav cestu a uživatele)
scp docker-compose.yml rathole-server.toml coredns.config caddy.config user@VPS_IP:~/is-tunnel/
```

### 3) Úprava konfigurace

Konfigurační soubory obsahují zástupné hodnoty (placeholdery), které je nutné nahradit skutečnými údaji:

| Placeholder | Nahradit za | Soubory |
|-------------|-------------|---------|
| `<VPS_IP>` | Veřejná IP adresa tvého VPS | `docker-compose.yml`, `rathole-client.toml` |
| `<RATHOLE_TOKEN>` | Sdílený tajný token (libovolný řetězec nebo UUID) — musí být stejný na serveru i klientovi | `rathole-server.toml`, `rathole-client.toml` |
| `<SERVER_PRIVATE_KEY>` | Privátní klíč vygenerovaný v kroku 4 | `rathole-server.toml` |
| `<SERVER_PUBLIC_KEY>` | Veřejný klíč vygenerovaný v kroku 4 | `rathole-client.toml` |

Token lze vygenerovat například takto:

```bash
uuidgen   # Linux / macOS
# nebo libovolný bezpečný řetězec
```

### 4) Generování šifrovacích klíčů

Na stroji s Pythonem a knihovnou `cryptography`:

```bash
pip install cryptography
python rathole-key-generator.py
```

Výstup:

```
Private key: <BASE64_PRIVATE>
Public key:  <BASE64_PUBLIC>
```

- `Private key` → vlož do `rathole-server.toml` jako `local_private_key`
- `Public key` → vlož do `rathole-client.toml` jako `remote_public_key`

### 5) Spuštění kontejnerů na VPS

```bash
cd ~/is-tunnel

# 1. Spusť WireGuard (vytvoří konfiguraci peerů)
docker compose up -d wireguard

# 2. Zobraz QR kód pro BYOD zařízení
docker exec wireguard /app/show-peer mobil

# 3. Spusť zbylé služby
docker compose up -d coredns rathole caddy
```

### 6) Ověření služeb na VPS

```bash
sudo ss -ltnup | grep -E ':443|:53|:2333|:8000'
```

Očekávaný výstup:

| Adresa | Služba | Přístup |
|--------|--------|---------|
| `10.13.13.1:443` | Caddy | jen VPN |
| `10.13.13.1:53` | CoreDNS | jen VPN |
| `0.0.0.0:2333` | Rathole server | internet (pro klienta z interní sítě) |
| `127.0.0.1:8000` | Rathole endpoint | jen localhost (backend pro Caddy) |

### 7) Spuštění Rathole klienta v interní síti

#### Varianta A: Nativní binárka (doporučeno)

Stáhni [rathole](https://github.com/rapiz1/rathole/releases) a spusť:

```powershell
# Windows
.\rathole.exe --client rathole-client.toml
```

```bash
# Linux
./rathole --client rathole-client.toml
```

#### Varianta B: Docker kontejner

```bash
docker run -d --name rathole-client \
  --network host \
  -v ./rathole-client.toml:/app/config.toml:ro \
  rapiz1/rathole --client /app/config.toml
```

> **Pozor na Docker a `127.0.0.1`:** Pokud rathole klient běží v kontejneru, `127.0.0.1` ukazuje na loopback kontejneru, ne na hostitelský systém. Řešení:
> - Použij `network_mode: host` v Docker Compose, nebo
> - Změň `local_addr` na `host.docker.internal:8000` (Docker Desktop na Windows/macOS)

### 8) Export interní CA pro BYOD

Caddy s `tls internal` vytváří vlastní certifikační autoritu. Pro HTTPS bez varování je nutné ji jednorázově přidat do BYOD zařízení:

```bash
docker exec caddy cat /data/caddy/pki/authorities/local/root.crt > root.crt
```

Tento soubor `root.crt` přenes do BYOD zařízení a nainstaluj (viz sekce BYOD níže).

---

## Nastavení BYOD zařízení

### Android

#### WireGuard

1. Nainstaluj [WireGuard z Google Play](https://play.google.com/store/apps/details?id=com.wireguard.android)
2. Otevři aplikaci → **+** → **Skenovat z QR kódu**
3. Naskenuj QR kód z kroku 5
4. Ověř, že v sekci **Interface → DNS Servers** je `10.13.13.1`
5. Aktivuj tunel

#### Instalace interní CA (root.crt)

1. Přenes `root.crt` do telefonu (e-mail, cloud, USB...)
2. **Nastavení → Zabezpečení → Šifrování a přihlašovací údaje → Instalovat certifikát → Certifikát CA**
3. Vyber soubor `root.crt` a potvrď instalaci
4. Některé verze Androidu vyžadují nastavený zámek obrazovky

#### Řešení problémů na Androidu

| Problém | Příčina | Řešení |
|---------|---------|--------|
| `ERR_NAME_NOT_RESOLVED` | DNS dotazy jdou mimo VPN | **Nastavení → Síť → Soukromý DNS → Vypnuto**. Secure DNS (DoH/DoT) obchází VPN DNS |
| `ERR_NAME_NOT_RESOLVED` | DNS v profilu WireGuard chybí | Ověř že DNS = `10.13.13.1` v konfiguraci peeru |
| Varování „Síť může být monitorována" | Nainstalovaný uživatelský CA certifikát | Normální chování, ignoruj |
| `NET::ERR_CERT_AUTHORITY_INVALID` | CA certifikát nenainstalován nebo nedůvěryhodný | Znovu nainstaluj `root.crt` jako CA certifikát (ne jako „VPN a aplikace") |
| WireGuard se připojí, ale web nenačte | Tunel funguje, ale backend je odpojen | Ověř, že rathole klient v interní síti běží |
| Pomalé připojení | MTU kolize | V WireGuard profilu nastav MTU na `1280` |

### iOS (iPhone / iPad)

#### WireGuard

1. Nainstaluj [WireGuard z App Store](https://apps.apple.com/app/wireguard/id1441195209)
2. Otevři aplikaci → **Přidat tunel** → **Vytvořit z QR kódu**
3. Naskenuj QR kód
4. Povol přidání VPN konfigurace (systémový dialog)
5. Aktivuj tunel

#### Instalace interní CA (root.crt)

1. Přenes `root.crt` do zařízení (AirDrop, e-mail, iCloud...)
2. Otevři soubor → „Profil stažen" → **Nastavení → Obecné → VPN a správa zařízení → Stažený profil** → **Instalovat**
3. **Nastavení → Obecné → Informace → Nastavení důvěryhodnosti certifikátů** → zapni důvěryhodnost pro nainstalovaný root certifikát

> Na iOS je krok 3 povinný — bez něj systém certifikátu nedůvěřuje ani po instalaci.

#### Řešení problémů na iOS

| Problém | Příčina | Řešení |
|---------|---------|--------|
| `ERR_NAME_NOT_RESOLVED` | iCloud Private Relay / Omezit sledování IP | **Nastavení → Safari → Skrýt IP adresu → Vypnuto** a **Nastavení → Wi-Fi → (síť) → Omezit sledování IP → Vypnuto** |
| `ERR_NAME_NOT_RESOLVED` | Encrypted DNS profil od operátora | **Nastavení → Obecné → VPN a správa zařízení** → odstraň případné DNS profily |
| HTTPS varování i po instalaci CA | Nezapnutá důvěryhodnost | Krok 3 výše: **Nastavení důvěryhodnosti certifikátů** |
| WireGuard se odpojuje na pozadí | iOS agresivní správa baterie | V nastavení WireGuard povol „On-Demand" → pravidlo „Vždy" |

### Windows / macOS

#### WireGuard

1. Stáhni a nainstaluj [WireGuard](https://www.wireguard.com/install/)
2. **Přidat tunel** → importuj konfigurační soubor (exportuj z VPS: `~/is-tunnel/wg-config/peer_mobil/peer_mobil.conf`)
3. Aktivuj tunel

#### Instalace interní CA (root.crt)

**Windows:**
1. Dvakrát klikni na `root.crt`
2. **Nainstalovat certifikát** → **Aktuální uživatel** → **Umístit do úložiště: Důvěryhodné kořenové certifikační autority** → Dokončit

**macOS:**
1. Dvakrát klikni na `root.crt` → otevře se Klíčenka
2. Najdi certifikát → dvakrát klikni → **Důvěřovat → Vždy důvěřovat**

---

## Ověření funkčnosti

### Z BYOD zařízení (VPN zapnuta)

Otevři v prohlížeči: `https://is.home.arpa`

### Ověření izolace

1. **Vypni VPN** → `is.home.arpa` se nesmí vyřešit
2. **Z internetu mimo VPN:** `curl -vk https://VPS_IP` → spojení musí selhat
3. **Kill switch:** zastav rathole klienta v interní síti → web přestane fungovat, VPN zůstane aktivní

---

## Správa a údržba

### Přidání dalšího BYOD zařízení (peeru)

V `docker-compose.yml` změň `PEERS`:

```yaml
- PEERS=mobil,tablet,pc
```

Pak:

```bash
docker compose up -d wireguard --force-recreate
docker exec wireguard /app/show-peer tablet
```

Každý nový peer dostane vlastní QR kód a konfiguraci.

### Rychlé odpojení IS od internetu

```bash
# Na interním systému — zastav rathole klienta
# Okamžitě přeruší tunel, VPS nemá backend, web nefunguje

# Nativní binárka: Ctrl+C nebo ukončení procesu
# Docker:
docker stop rathole-client
```

### Aktualizace kontejnerů

```bash
cd ~/is-tunnel
docker compose pull
docker compose up -d
```

### Zobrazení logů

```bash
docker logs wireguard
docker logs rathole
docker logs coredns
docker logs caddy
```

---

## Řešení obecných problémů

| Problém | Diagnostika | Řešení |
|---------|-------------|--------|
| Rathole klient: `Connection refused 127.0.0.1:8000` | Web server neběží nebo rathole je v kontejneru | Spusť web server; u Dockeru použij `network_mode: host` nebo `host.docker.internal` |
| CoreDNS neodpovídá | `dig @10.13.13.1 is.home.arpa` z VPS | `docker compose restart coredns`; ověř že Corefile má `bind 10.13.13.1` |
| Caddy vrací 502 Bad Gateway | Backend (rathole endpoint) nedostupný | Ověř, že rathole klient běží a `ss -ltnup \| grep 8000` ukazuje `127.0.0.1:8000` |
| WireGuard se nepřipojí | Firewall blokuje UDP 51820 | Ověř pravidla firewallu / NSG na VPS |
| Noise handshake selže | Nesprávné klíče | Znovu vygeneruj klíče pomocí `rathole-key-generator.py` a aktualizuj oba TOML soubory |
