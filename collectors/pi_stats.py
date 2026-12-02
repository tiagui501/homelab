#!/usr/bin/env python3
"""Recolhe o estado do Raspberry Pi e guarda numa base de dados SQLite."""

import os
import shutil
import sqlite3
import subprocess
from datetime import datetime

DB_PATH = "/mnt/dados/homelab/homelab.db"

COLUNAS_EXTRA = {
    "throttled": "INTEGER",
    "subtensao_agora": "INTEGER",
    "subtensao_desde_arranque": "INTEGER",
}


def cpu_temp():
    with open("/sys/class/thermal/thermal_zone0/temp") as f:
        return int(f.read().strip()) / 1000


def ram_percent():
    info = {}
    with open("/proc/meminfo") as f:
        for line in f:
            key, value = line.split(":")
            info[key] = int(value.split()[0])
    used = info["MemTotal"] - info["MemAvailable"]
    return used / info["MemTotal"] * 100


def disk_percent(path):
    usage = shutil.disk_usage(path)
    return usage.used / usage.total * 100


def uptime_hours():
    with open("/proc/uptime") as f:
        return float(f.read().split()[0]) / 3600


def estado_energia():
    """Lê o estado de energia do Pi (vcgencmd get_throttled).

    Bit 0  = subtensão agora
    Bit 16 = houve subtensão desde o arranque
    """
    try:
        saida = subprocess.run(
            ["vcgencmd", "get_throttled"],
            capture_output=True, text=True, timeout=10,
        ).stdout.strip()
        valor = int(saida.split("=")[1], 16)
        return valor, valor & 0x1, (valor >> 16) & 0x1
    except Exception:
        return None, None, None


def preparar_tabela(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS leituras_pi (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data_hora TEXT NOT NULL,
            temp_cpu REAL,
            carga_cpu REAL,
            ram_pct REAL,
            disco_sd_pct REAL,
            disco_pen_pct REAL,
            uptime_h REAL
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_leituras_pi_data ON leituras_pi(data_hora)"
    )
    existentes = {linha[1] for linha in conn.execute("PRAGMA table_info(leituras_pi)")}
    for coluna, tipo in COLUNAS_EXTRA.items():
        if coluna not in existentes:
            conn.execute(f"ALTER TABLE leituras_pi ADD COLUMN {coluna} {tipo}")


def main():
    conn = sqlite3.connect(DB_PATH)
    preparar_tabela(conn)

    throttled, sub_agora, sub_arranque = estado_energia()
    linha = (
        datetime.now().isoformat(timespec="seconds"),
        round(cpu_temp(), 1),
        round(os.getloadavg()[0], 2),
        round(ram_percent(), 1),
        round(disk_percent("/"), 1),
        round(disk_percent("/mnt/dados"), 1),
        round(uptime_hours(), 2),
        throttled,
        sub_agora,
        sub_arranque,
    )
    conn.execute(
        "INSERT INTO leituras_pi (data_hora, temp_cpu, carga_cpu, ram_pct, "
        "disco_sd_pct, disco_pen_pct, uptime_h, throttled, subtensao_agora, "
        "subtensao_desde_arranque) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        linha,
    )
    conn.commit()
    conn.close()
    print("Guardado:", linha)


if __name__ == "__main__":
    main()
