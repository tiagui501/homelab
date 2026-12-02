#!/usr/bin/env python3
"""Verifica o estado do homelab e envia alertas para o Telegram.

Só envia mensagem quando um problema começa ou quando fica resolvido.
Uso: alerts.py            -> verificação normal
     alerts.py --teste    -> envia uma mensagem de teste
"""

import os
import sqlite3
import sys
import urllib.parse
import urllib.request
from datetime import datetime

DB_PATH = "/mnt/dados/homelab/homelab.db"
ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")

LIMITE_TEMP_CPU = 70        # °C
LIMITE_DOWNLOAD = 20        # Mbps
LIMITE_PEN = 85             # % ocupada
MINUTOS_SEM_DADOS = 15

NOMES = {
    "pi_sem_dados": "o coletor do Pi voltou a guardar dados",
    "cpu_quente": "temperatura do CPU normal",
    "pen_cheia": "espaço na pen normal",
    "subtensao": "sem falhas de energia desde o último arranque",
    "internet_em_baixo": "a internet voltou",
    "internet_lenta": "velocidade da internet normal",
}


def ler_env(path):
    env = {}
    try:
        with open(path) as f:
            for linha in f:
                linha = linha.strip()
                if linha and not linha.startswith("#") and "=" in linha:
                    chave, valor = linha.split("=", 1)
                    env[chave.strip()] = valor.strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return env


def enviar_telegram(token, chat_id, texto):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    dados = urllib.parse.urlencode({"chat_id": chat_id, "text": texto}).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data=dados), timeout=30) as resp:
        resp.read()


def preparar_tabelas(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS alertas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data_hora TEXT NOT NULL,
            chave TEXT NOT NULL,
            tipo TEXT NOT NULL,
            mensagem TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS alertas_estado (
            chave TEXT PRIMARY KEY,
            ativo INTEGER NOT NULL,
            desde TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS alertas_meta (
            chave TEXT PRIMARY KEY,
            valor TEXT
        )
    """)


def consulta(conn, sql, params=()):
    try:
        return conn.execute(sql, params).fetchall()
    except sqlite3.OperationalError:
        return []  # tabela ainda não existe


def verificar(conn):
    agora = datetime.now()
    resultados = {}

    pi = consulta(conn, """
        SELECT data_hora, temp_cpu, disco_pen_pct, subtensao_desde_arranque
        FROM leituras_pi ORDER BY data_hora DESC LIMIT 1
    """)
    if pi:
        data_hora, temp, pen, sub = pi[0]
        minutos = (agora - datetime.fromisoformat(data_hora)).total_seconds() / 60
        resultados["pi_sem_dados"] = (
            minutos > MINUTOS_SEM_DADOS,
            f"O Pi não guarda leituras há {minutos:.0f} minutos.",
        )
        resultados["cpu_quente"] = (
            temp is not None and temp >= LIMITE_TEMP_CPU,
            f"CPU do Pi a {temp} °C.",
        )
        resultados["pen_cheia"] = (
            pen is not None and pen >= LIMITE_PEN,
            f"Pen de dados com {pen}% ocupada.",
        )
        resultados["subtensao"] = (
            sub == 1,
            "Houve falta de energia no Pi desde o último arranque (verifica a fonte/cabo).",
        )

    net = consulta(conn, """
        SELECT sucesso, download_mbps, erro
        FROM velocidade_internet ORDER BY data_hora DESC LIMIT 1
    """)
    if net:
        sucesso, download, erro = net[0]
        resultados["internet_em_baixo"] = (
            sucesso == 0,
            f"O último teste de internet falhou: {erro}",
        )
        resultados["internet_lenta"] = (
            sucesso == 1 and download is not None and download < LIMITE_DOWNLOAD,
            f"Internet lenta: {download} Mbps de download.",
        )

    return resultados


def main():
    env = ler_env(ENV_PATH)
    token = env.get("TELEGRAM_BOT_TOKEN")
    chat_id = env.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        raise SystemExit("Falta TELEGRAM_BOT_TOKEN ou TELEGRAM_CHAT_ID no .env")

    if "--teste" in sys.argv:
        enviar_telegram(token, chat_id, "✅ Alertas do homelab configurados.")
        print("Mensagem de teste enviada.")
        return

    agora = datetime.now().isoformat(timespec="seconds")
    conn = sqlite3.connect(DB_PATH)
    preparar_tabelas(conn)

    estado = {chave: (ativo, desde) for chave, ativo, desde
              in conn.execute("SELECT chave, ativo, desde FROM alertas_estado")}
    mensagens = []

    for chave, (ativo, texto) in verificar(conn).items():
        antes, desde = estado.get(chave, (0, agora))
        if ativo and not antes:
            mensagens.append(f"🔴 {texto}")
            conn.execute("INSERT INTO alertas (data_hora, chave, tipo, mensagem) "
                         "VALUES (?, ?, 'inicio', ?)", (agora, chave, texto))
            desde = agora
        elif not ativo and antes:
            texto_ok = f"✅ Resolvido: {NOMES.get(chave, chave)}."
            mensagens.append(texto_ok)
            conn.execute("INSERT INTO alertas (data_hora, chave, tipo, mensagem) "
                         "VALUES (?, ?, 'resolvido', ?)", (agora, chave, texto_ok))
            desde = agora
        conn.execute("INSERT OR REPLACE INTO alertas_estado (chave, ativo, desde) "
                     "VALUES (?, ?, ?)", (chave, int(ativo), desde))

    ultima = conn.execute(
        "SELECT valor FROM alertas_meta WHERE chave = 'ultima_verificacao'"
    ).fetchone()
    if ultima:  # na primeira execução não avisa dos aparelhos que já existem
        novos = consulta(conn, """
            SELECT mac, fabricante, ultimo_ip FROM dispositivos
            WHERE primeiro_visto > ? ORDER BY primeiro_visto
        """, (ultima[0],))
        for mac, fabricante, ip in novos:
            texto = f"🆕 Aparelho novo na rede: {fabricante or 'desconhecido'} ({ip}, {mac})"
            mensagens.append(texto)
            conn.execute("INSERT INTO alertas (data_hora, chave, tipo, mensagem) "
                         "VALUES (?, 'dispositivo_novo', 'info', ?)", (agora, texto))
    conn.execute("INSERT OR REPLACE INTO alertas_meta (chave, valor) "
                 "VALUES ('ultima_verificacao', ?)", (agora,))

    if mensagens:
        # Se o envio falhar, nada é gravado e tenta outra vez na próxima execução
        enviar_telegram(token, chat_id, "🏠 Homelab\n\n" + "\n".join(mensagens))
    conn.commit()
    conn.close()
    print(f"{agora} verificação feita, mensagens enviadas: {len(mensagens)}")


if __name__ == "__main__":
    main()
