#!/usr/bin/env python3
"""Recolhe observações (estação de Arouca) e previsões (Aveiro e Porto) do IPMA."""

import json
import sqlite3
import urllib.request
from datetime import datetime

DB_PATH = "/mnt/dados/homelab/homelab.db"
ESTACAO_ID = "1210669"  # Estação IPMA de Arouca

LOCAIS_PREVISAO = {
    "Aveiro": 1010500,
    "Porto": 1131200,
}

URL_OBS = "https://api.ipma.pt/open-data/observation/meteorology/stations/observations.json"
URL_PREV = "https://api.ipma.pt/open-data/forecast/meteorology/cities/daily/{}.json"


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "homelab-collector"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def valor(v):
    """O IPMA usa -99 para leituras em falta."""
    if v is None or v == -99 or v == -99.0:
        return None
    return v


def criar_tabelas(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS meteo_observacoes (
            data_hora_utc TEXT PRIMARY KEY,
            temperatura REAL,
            humidade REAL,
            vento_kmh REAL,
            direcao_vento INTEGER,
            precipitacao REAL,
            pressao REAL,
            radiacao REAL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS meteo_previsoes (
            local TEXT NOT NULL,
            data_prevista TEXT NOT NULL,
            atualizada_em TEXT NOT NULL,
            temp_min REAL,
            temp_max REAL,
            prob_chuva REAL,
            direcao_vento TEXT,
            classe_vento INTEGER,
            tipo_tempo INTEGER,
            PRIMARY KEY (local, data_prevista, atualizada_em)
        )
    """)


def guardar_observacoes(conn):
    dados = get_json(URL_OBS)
    novas = 0
    for data_hora, estacoes in dados.items():
        obs = (estacoes or {}).get(ESTACAO_ID)
        if not obs:
            continue
        cur = conn.execute(
            "INSERT OR IGNORE INTO meteo_observacoes VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                data_hora,
                valor(obs.get("temperatura")),
                valor(obs.get("humidade")),
                valor(obs.get("intensidadeVentoKM")),
                valor(obs.get("idDireccVento")),
                valor(obs.get("precAcumulada")),
                valor(obs.get("pressao")),
                valor(obs.get("radiacao")),
            ),
        )
        novas += cur.rowcount
    return novas


def guardar_previsoes(conn, local, id_local):
    dados = get_json(URL_PREV.format(id_local))
    atualizada_em = dados.get("dataUpdate", datetime.now().isoformat(timespec="seconds"))
    novas = 0
    for dia in dados["data"]:
        cur = conn.execute(
            "INSERT OR IGNORE INTO meteo_previsoes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                local,
                dia["forecastDate"],
                atualizada_em,
                float(dia["tMin"]),
                float(dia["tMax"]),
                float(dia["precipitaProb"]),
                dia.get("predWindDir"),
                dia.get("classWindSpeed"),
                dia.get("idWeatherType"),
            ),
        )
        novas += cur.rowcount
    return novas


def main():
    conn = sqlite3.connect(DB_PATH)
    criar_tabelas(conn)
    obs = guardar_observacoes(conn)
    prev = {local: guardar_previsoes(conn, local, id_local)
            for local, id_local in LOCAIS_PREVISAO.items()}
    conn.commit()
    conn.close()
    print(f"{datetime.now().isoformat(timespec='seconds')} "
          f"observações novas: {obs}, previsões novas: {prev}")


if __name__ == "__main__":
    main()
