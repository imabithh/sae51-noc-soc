# SAE51 - Plateforme NOC/SOC sous GNS3

Code source de la SAÉ 5.1 (BUT 3 Réseaux et Télécommunications, IUT de Rouen, campus d'Elbeuf).

Plateforme de supervision et de détection : un réseau virtuel sous GNS3, supervisé par
Zabbix (NOC), avec une chaîne de sécurité (SOC) qui collecte les journaux (Wazuh, Graylog),
détecte les anomalies (Random Cut Forest), les fait analyser par une IA (Qwen via Kaggle),
et ouvre des tickets GLPI avec alerte par mail.

Le fonctionnement complet, les choix et les preuves sont détaillés dans la documentation
technique et la documentation utilisateur remises avec la SAÉ.

## Organisation

- `orchestrateur/` : reçoit les événements (pannes Zabbix et anomalies SOC), crée les tickets GLPI, envoie les mails.
- `rcf-api/` : reçoit les anomalies du détecteur et les met en file.
- `worker/` : traite la file, fait analyser par l'IA (Kaggle), publie vers Graylog.
  - `rcf-watch.py` : lit les résultats du détecteur avec le certificat admin et les envoie à l'API (remplace le moniteur OpenSearch).
  - `journaux.py` : lit les alertes Wazuh de la période et les anonymise avant l'envoi au modèle.
- `dashboard/` : tableau de bord web (lecture seule) qui réunit NOC, SOC et tickets.
- `setup/` : scripts de création des accès en lecture (Zabbix, Graylog, GLPI).
- `infra/` : démarrage automatique de GNS3, tunnels, affichage.
- `config/` : configurations réelles exportées du labo (Wazuh, détecteur et moniteurs RCF, topologie GNS3). Secrets masqués. Voir `config/README.md`.

## Sécurité

Aucun secret n'est versionné. Les jetons, mots de passe et clés sont lus depuis des
variables d'environnement ou des fichiers `.env` locaux, exclus par le `.gitignore`.
Les adresses et noms de machines sont ceux du laboratoire de la SAÉ.
