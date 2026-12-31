import os
import re
import json
import hmac
import html
import sqlite3
import smtplib
import threading
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlencode
from urllib.request import Request, urlopen

TOKEN = os.environ["WEBHOOK_TOKEN"]
SOC_TOKEN = os.environ.get("SOC_TOKEN", "")
SOC_SIMULATION = os.environ.get("SOC_TICKET_SIMULATION", "0") == "1"
GLPI_URL = os.environ["GLPI_URL"].rstrip("/")
DB = "/data/events.sqlite3"
LOCK = threading.Lock()

os.makedirs("/data", exist_ok=True)

with sqlite3.connect(DB) as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS incidents (
            event_id TEXT PRIMARY KEY,
            host TEXT NOT NULL,
            ticket_id INTEGER NOT NULL,
            state TEXT NOT NULL
        )
    """)


def glpi_token():
    credentials = urlencode({
        "grant_type": "password",
        "client_id": os.environ["GLPI_CLIENT_ID"],
        "client_secret": os.environ["GLPI_CLIENT_SECRET"],
        "username": os.environ["GLPI_USERNAME"],
        "password": os.environ["GLPI_PASSWORD"],
        "scope": "api"
    }).encode()

    req = Request(
        GLPI_URL + "/api.php/token",
        data=credentials,
        headers={"Content-Type": "application/x-www-form-urlencoded"}
    )

    with urlopen(req, timeout=10) as response:
        return json.load(response)["access_token"]


def glpi_request(method, path, token, payload=None):
    headers = {
        "Authorization": "Bearer " + token,
        "Accept": "application/json"
    }

    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"

    req = Request(
        GLPI_URL + path,
        data=data,
        headers=headers,
        method=method
    )

    with urlopen(req, timeout=15) as response:
        body = response.read()
        return json.loads(body) if body else {}


def send_email(host, status, detail, ticket_id, operation):
    if status == "PROBLEM":
        subject = f"[SAE51] PROBLEME DETECTE - {host}"
        message = (
            "ALERTE : UN PROBLEME A ETE DETECTE\n\n"
            f"Equipement : {host}\n"
            f"Probleme : {detail}\n"
            f"Ticket GLPI : {ticket_id or 'aucun'}\n"
        )

    elif status == "RECOVERY":
        subject = f"[SAE51] PROBLEME RESOLU - {host}"
        message = (
            "RETOUR A LA NORMALE\n\n"
            f"Equipement : {host}\n"
            f"Probleme initial : {detail}\n"
            "Etat : Service retabli\n"
            f"Ticket GLPI : {ticket_id or 'aucun'}\n"
            f"Traitement GLPI : {operation}\n"
        )

    else:
        subject = f"[SAE51] TEST - {host}"
        message = f"Test NOC/SOC\nEquipement : {host}\n{detail}"

    msg = EmailMessage()
    msg["From"] = "noc@sae51.test"
    msg["To"] = "admin@sae51.test"
    msg["Subject"] = subject
    msg.set_content(message)

    with smtplib.SMTP(
        os.environ["SMTP_HOST"], 1025, timeout=5
    ) as smtp:
        smtp.send_message(msg)


def process_event(event):
    host = str(event.get("host", "inconnu"))[:200]
    status = str(event.get("status", "TEST")).upper()
    detail = str(event.get("event", "Alerte"))[:1000]
    event_id = str(event.get("event_id", "")).strip()

    ticket_id = None
    operation = "notification"

    if status in ("PROBLEM", "RECOVERY"):
        if not event_id.isdecimal() or event_id == "0":
            raise ValueError("Identifiant evenement Zabbix invalide")

        with LOCK:
            with sqlite3.connect(DB) as conn:
                row = conn.execute(
                    "SELECT ticket_id, state FROM incidents WHERE event_id=?",
                    (event_id,)
                ).fetchone()

                if status == "PROBLEM":
                    if row:
                        return {
                            "received": True,
                            "ticket_id": row[0],
                            "operation": "duplicate"
                        }

                    token = glpi_token()
                    result = glpi_request(
                        "POST",
                        "/api.php/v2.3/Assistance/Ticket",
                        token,
                        {
                            "name": f"[SAE51] {host} - {detail[:120]}",
                            "content": f"Incident Zabbix #{event_id} : {detail}",
                            "type": 1,
                            "urgency": 3
                        }
                    )

                    ticket_id = int(result["id"])
                    conn.execute(
                        "INSERT INTO incidents VALUES (?, ?, ?, ?)",
                        (event_id, host, ticket_id, "open")
                    )
                    operation = "ticket_created"

                elif row:
                    ticket_id = row[0]

                    if row[1] == "resolved":
                        return {
                            "received": True,
                            "ticket_id": ticket_id,
                            "operation": "duplicate"
                        }

                    token = glpi_token()
                    path = f"/api.php/v2.3/Assistance/Ticket/{ticket_id}"

                    glpi_request(
                        "PATCH", path, token, {"status": 5}
                    )

                    check = glpi_request("GET", path, token)
                    state = check.get("status", {})
                    state_id = (
                        state.get("id")
                        if isinstance(state, dict)
                        else state
                    )

                    if int(state_id or 0) != 5:
                        raise RuntimeError(
                            "GLPI ne confirme pas la resolution"
                        )

                    conn.execute(
                        "UPDATE incidents SET state=? WHERE event_id=?",
                        ("resolved", event_id)
                    )
                    operation = "ticket_resolved"

                else:
                    operation = "no_ticket_found"

    email_sent = False

    try:
        send_email(host, status, detail, ticket_id, operation)
        email_sent = True
    except Exception as error:
        print("Erreur SMTP:", repr(error), flush=True)

    return {
        "received": True,
        "ticket_id": ticket_id,
        "operation": operation,
        "email_sent": email_sent
    }


NO_ANALYSIS = (
    "Pas encore disponible. Elle sera ajoutee au ticket si Kaggle repond."
)


def value(event, key, digits=2):
    """Un nombre lisible : 6.759700413151031 devient 6.76."""
    if event.get(key) is None:
        return "inconnu"
    return f"{float(event[key]):.{digits}f}"


def soc_sections(message):
    """Le meme contenu, dans le meme ordre, pour le ticket et le mail."""
    event = message["event"]
    summary = []

    if event.get("simulation"):
        summary.append("ESSAI : aucun poste n'est a isoler.")

    summary.append(
        "Periode : " + str(message.get("period") or "voir Graylog")
    )
    line = "Alertes : " + value(event, "alert_count", 0)
    if event.get("expected_count") is not None:
        line += ", d'habitude environ " + value(event, "expected_count", 0)
    summary.append(line)

    figures = ["Identifiant : " + str(event.get("event_id"))]
    if event.get("anomaly_score") is not None:
        figures += [
            "Score d'anomalie : " + value(event, "anomaly_score"),
            "Seuil de ce score : " + value(event, "threshold"),
            "Degre : " + value(event, "anomaly_grade"),
            "Confiance du detecteur : " + value(event, "confidence")
        ]

    return [
        ("EN BREF", "\n".join(summary)),
        ("JOURNAUX DE LA PERIODE",
         message.get("logs") or "Ouvrir Wazuh sur la periode indiquee."),
        ("ANALYSE DE L'IA (hypotheses, a verifier)",
         message.get("analysis") or NO_ANALYSIS),
        ("A FAIRE PAR LE TECHNICIEN",
         "1. Verifier les journaux ci-dessus dans Wazuh ou Graylog.\n"
         "2. Ecrire dans le suivi : incident confirme ou fausse alerte.\n"
         "3. Donner la preuve, puis resoudre le ticket a la main."),
        ("DETAILS DU DETECTEUR RCF", "\n".join(figures))
    ]


def soc_ticket_content(message):
    """GLPI affiche du HTML : tout le texte est echappe."""
    return "".join(
        f"<p><strong>{html.escape(title)}</strong><br>"
        + html.escape(str(text)).replace("\n", "<br>") + "</p>"
        for title, text in soc_sections(message)
    )


def add_analysis(ticket_id, message):
    """Complete la description d'un ticket ouvert avant l'analyse."""
    glpi_request(
        "PATCH", f"/api.php/v2.3/Assistance/Ticket/{ticket_id}",
        glpi_token(), {"content": soc_ticket_content(message)}
    )


def send_soc_email(ticket_id, message):
    simulation = bool(message["event"].get("simulation"))
    msg = EmailMessage()
    msg["From"] = "noc@sae51.test"
    msg["To"] = "soc@sae51.test"
    msg["Subject"] = (
        "[SAE51-SOC]" + (" [SIMULATION]" if simulation else "")
        + f" Anomalie a qualifier - ticket {ticket_id}"
    )
    msg.set_content(
        f"Ticket GLPI : {ticket_id}\n\n" + "\n\n".join(
            f"{title}\n{text}" for title, text in soc_sections(message)
        )
    )

    with smtplib.SMTP(os.environ["SMTP_HOST"], 1025, timeout=5) as smtp:
        smtp.send_message(msg)


def process_soc(message):
    event = message.get("event")

    if not isinstance(event, dict):
        raise ValueError("Evenement absent")

    event_id = str(event.get("event_id", ""))

    if not re.fullmatch(r"[A-Za-z0-9_.:\-]{1,150}", event_id):
        raise ValueError("Identifiant d'anomalie invalide")

    simulation = bool(event.get("simulation"))

    if simulation and not SOC_SIMULATION:
        return {
            "received": True,
            "ticket_id": None,
            "operation": "simulation_ignored"
        }

    key = "rcf:" + event_id

    with LOCK:
        with sqlite3.connect(DB) as conn:
            row = conn.execute(
                "SELECT ticket_id FROM incidents WHERE event_id=?", (key,)
            ).fetchone()

            ticket_id = row[0] if row else None
            operation = "ticket_created"

            if row:
                operation = "duplicate"

                if message.get("followup") and message.get("analysis"):
                    add_analysis(ticket_id, message)
                    operation = "analysis_added"

            else:
                prefix = "[SAE51 SOC]" + (
                    " [SIMULATION]" if simulation else ""
                )
                result = glpi_request(
                    "POST", "/api.php/v2.3/Assistance/Ticket", glpi_token(),
                    {
                        "name": f"{prefix} Anomalie RCF - "
                                f"{value(event, 'alert_count', 0)} alertes",
                        "content": soc_ticket_content(message),
                        "type": 1,
                        "urgency": 2 if simulation else 4
                    }
                )
                ticket_id = int(result["id"])
                conn.execute(
                    "INSERT INTO incidents VALUES (?, ?, ?, ?)",
                    (key, "SOC", ticket_id, "open")
                )

    # Anomalie reelle avec analyse : c'est Graylog qui envoie le mail.
    # Graylog ignore les essais, donc leur mail part d'ici.
    if operation != "duplicate" and (
        simulation or not message.get("analysis")
    ):
        try:
            send_soc_email(ticket_id, message)
        except Exception as error:
            print("Erreur SMTP:", repr(error), flush=True)

    return {
        "received": True,
        "ticket_id": ticket_id,
        "operation": operation
    }


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, result):
        body = json.dumps(result).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            return self.reply(200, {"status": "ok"})
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        # Un jeton par source : Zabbix sur /event, le SOC sur /soc
        routes = {
            "/event": (TOKEN, process_event, 10000),
            "/soc": (SOC_TOKEN, process_soc, 30000),
        }

        if self.path not in routes:
            return self.reply(404, {"error": "not found"})

        token, action, limit = routes[self.path]

        if not token:
            return self.reply(503, {"error": "token not configured"})

        auth = self.headers.get("Authorization", "")
        if not hmac.compare_digest(
            auth.encode(), ("Bearer " + token).encode()
        ):
            return self.reply(401, {"error": "unauthorized"})

        try:
            length = int(self.headers.get("Content-Length", "0"))

            if not 0 < length <= limit:
                return self.reply(400, {"error": "invalid size"})

            event = json.loads(self.rfile.read(length))

            if not isinstance(event, dict):
                return self.reply(400, {"error": "invalid event"})

            result = action(event)
            self.reply(200, result)

        except ValueError as error:
            self.reply(400, {"error": str(error)})

        except Exception as error:
            print("Erreur traitement:", repr(error), flush=True)
            self.reply(502, {"error": "processing failed"})


ThreadingHTTPServer(
    ("0.0.0.0", 8090), Handler
).serve_forever()
