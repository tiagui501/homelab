# homelab

A self-hosted monitoring and data-collection platform running on a **Raspberry Pi 3**.
It collects system metrics, internet performance, weather data and network activity,
stores everything in SQLite and visualises it in a Grafana dashboard.

The goal is twofold: run a reliable home server, and build a personal dataset for
data analysis (time series, forecasting, anomaly detection).

![Dashboard](docs/dashboard.png)

## Architecture

```mermaid
flowchart LR
    subgraph Pi["Raspberry Pi 3 (Raspberry Pi OS, 64-bit)"]
        cron["cron"] --> c1["pi_stats.py<br/>every 5 min"]
        cron --> c2["internet_speed.py<br/>hourly"]
        cron --> c3["weather.py<br/>hourly"]
        cron --> c4["network_devices.py<br/>every 5 min"]
        c1 & c2 & c3 & c4 --> db[("SQLite<br/>homelab.db")]
        db --> grafana["Grafana<br/>(Docker)"]
    end
    ipma["IPMA Open Data API"] --> c3
    speedtest["Speedtest servers"] --> c2
    lan["Local network (ARP)"] --> c4
    grafana --> user["Browser / Tailscale"]
```

## Collectors

| Collector | Frequency | Data |
|---|---|---|
| `pi_stats.py` | 5 min | CPU temperature, load, RAM, disk usage, uptime, power/undervoltage status |
| `internet_speed.py` | 1 h | Download, upload, ping (fixed server for comparable results); failures are logged |
| `weather.py` | 1 h | Hourly observations from an IPMA weather station + daily forecasts for two cities |
| `network_devices.py` | 5 min | Devices on the local network (ARP scan) and presence over time |

All collectors use only the Python standard library and write to a single SQLite database.
Every reading is timestamped, so the database grows into a time-series dataset.

## Data model

| Table | Description |
|---|---|
| `leituras_pi` | System metrics snapshots |
| `velocidade_internet` | Speed test results, including failed tests |
| `meteo_observacoes` | Hourly weather observations (UTC) |
| `meteo_previsoes` | Daily forecasts, versioned by update time (allows forecast-vs-actual analysis) |
| `dispositivos` | Known network devices |
| `presencas_rede` | Which devices were online at each scan |

## Tech stack

- **Hardware:** Raspberry Pi 3 Model B, USB drive for data (keeps writes off the SD card)
- **OS:** Raspberry Pi OS (Debian 12, 64-bit), headless
- **Languages:** Python 3, SQL
- **Storage:** SQLite
- **Visualisation:** Grafana OSS in Docker, with the SQLite datasource plugin
- **Remote access:** Tailscale (no ports exposed to the internet)

## Project structure

```
homelab/
├── collectors/
│   ├── pi_stats.py
│   ├── internet_speed.py
│   ├── weather.py
│   └── network_devices.py
├── grafana/
│   └── homelab-dashboard.json
├── docker-compose.yml
└── README.md
```

## Setup

1. Mount a USB drive at `/mnt/dados` and create `/mnt/dados/homelab`.
2. Install dependencies:
   ```bash
   sudo apt install -y python3 sqlite3 speedtest-cli arp-scan
   ```
3. Add the collectors to cron (`crontab -e`; `network_devices.py` goes in the root crontab):
   ```
   */5 * * * * /usr/bin/python3 ~/homelab/collectors/pi_stats.py
   7 * * * *   /usr/bin/python3 ~/homelab/collectors/internet_speed.py
   20 * * * *  /usr/bin/python3 ~/homelab/collectors/weather.py
   */5 * * * * /usr/bin/python3 ~/homelab/collectors/network_devices.py
   ```
4. Create a `.env` file with `GRAFANA_ADMIN_PASSWORD=...` and start Grafana:
   ```bash
   docker compose up -d
   ```
5. In Grafana, add the SQLite datasource (`/data/homelab.db`) and import
   `grafana/homelab-dashboard.json`.

## Roadmap

- [x] Telegram alerts (high temperature, internet down, undervoltage)
- [ ] Data analysis notebook (internet speed by hour, IPMA forecast accuracy)
- [ ] Automated backups of the database
- [ ] Self-hosted services (Vaultwarden, Uptime Kuma)

## Lessons learned

- A Raspberry Pi 3 is sensitive to power supply quality: undervoltage caused a USB drive
  to disconnect under load. Power status is now monitored.
- Ethernet instead of Wi-Fi tripled the measured internet speed (≈30 → ≈92 Mbps, close to
  the Pi 3's 100 Mbps port limit).
- Secrets stay in `.env` (git-ignored); the database never leaves the Pi.# homelab
Home server on a Raspberry Pi 3: data collection, monitoring dashboard and self-hosted services
