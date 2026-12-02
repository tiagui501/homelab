#!/usr/bin/env python3
"""Faz um scan à rede local e regista os dispositivos ligados.

Precisa de correr como root (o arp-scan exige permissões de rede).
"""

import sqlite3
import subprocess
from datetime import datetime

DB_PATH = "/mnt/dados/homelab/homelab.db"
INTERFACE = "eth0"


def scan():
    resultado = subprocess.run(
        ["arp-scan", "--localnet", "--interface", INTERFACE, "--plain"],
        capture_output=True, text=True, timeout=60,
    )
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr.strip() or "arp-scan falhou")

    encontrados = {}
    for linha in resultado.stdout.splitlines():
        partes = linha.split("\t")
        if len(partes) < 2:
            continue
        ip, mac = partes[0].strip(), partes[1].strip().lower()
        fabricante = partes[2].strip() if len(partes) > 2 else None
        if mac not in encontrados:  # ignora respostas duplicadas
            encontrados[mac] = (ip, fabricante)
    return encontrados


def preparar_tabelas(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS dispositivos (
            mac TEXT PRIMARY KEY,
            nome TEXT,
            fabricante TEXT,
            ultimo_ip TEXT,
            primeiro_visto TEXT NOT NULL,
            ultimo_visto TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS presencas_rede (
            data_hora TEXT NOT NULL,
            mac TEXT NOT NULL REFERENCES dispositivos(mac),
            ip TEXT,
            PRIMARY KEY (data_hora, mac)
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_presencas_data ON presencas_rede(data_hora)"
    )


def main():
    agora = datetime.now().isoformat(timespec="seconds")
    encontrados = scan()

    conn = sqlite3.connect(DB_PATH)
    preparar_tabelas(conn)

    novos = 0
    for mac, (ip, fabricante) in encontrados.items():
        cur = conn.execute(
            "INSERT OR IGNORE INTO dispositivos "
            "(mac, fabricante, ultimo_ip, primeiro_visto, ultimo_visto) "
            "VALUES (?, ?, ?, ?, ?)",
            (mac, fabricante, ip, agora, agora),
        )
        novos += cur.rowcount
        conn.execute(
            "UPDATE dispositivos SET ultimo_ip = ?, ultimo_visto = ? WHERE mac = ?",
            (ip, agora, mac),
        )
        conn.execute(
            "INSERT OR IGNORE INTO presencas_rede (data_hora, mac, ip) VALUES (?, ?, ?)",
            (agora, mac, ip),
        )

    conn.commit()
    conn.close()
    print(f"{agora} dispositivos ligados: {len(encontrados)}, novos: {novos}")


if __name__ == "__main__":
    main()
