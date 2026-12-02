"""Mede a velocidade da internet e guarda numa base de dados SQLite."""

import json
import sqlite3
import subprocess
from datetime import datetime

DB_PATH = "/mnt/dados/homelab/homelab.db"


def medir():
    resultado = subprocess.run(
        ["speedtest-cli", "--json", "--secure"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr.strip() or "speedtest falhou")
    dados = json.loads(resultado.stdout)
    return {
        "download_mbps": round(dados["download"] / 1_000_000, 2),
        "upload_mbps": round(dados["upload"] / 1_000_000, 2),
        "ping_ms": round(dados["ping"], 1),
        "servidor": f'{dados["server"]["sponsor"]} ({dados["server"]["name"]})',
    }


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS velocidade_internet (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data_hora TEXT NOT NULL,
            sucesso INTEGER NOT NULL,
            download_mbps REAL,
            upload_mbps REAL,
            ping_ms REAL,
            servidor TEXT,
            erro TEXT
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_velocidade_data "
        "ON velocidade_internet(data_hora)"
    )

    agora = datetime.now().isoformat(timespec="seconds")
    try:
        m = medir()
        linha = (agora, 1, m["download_mbps"], m["upload_mbps"],
                 m["ping_ms"], m["servidor"], None)
    except Exception as e:
        linha = (agora, 0, None, None, None, None, str(e)[:200])

    conn.execute(
        "INSERT INTO velocidade_internet (data_hora, sucesso, download_mbps, "
        "upload_mbps, ping_ms, servidor, erro) VALUES (?, ?, ?, ?, ?, ?, ?)",
        linha,
    )
    conn.commit()
    conn.close()
    print("Guardado:", linha)


if __name__ == "__main__":
    main()
