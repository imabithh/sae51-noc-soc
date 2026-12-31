# Configurations exportées du laboratoire

Configs réelles des outils, exportées du labo. Les secrets ont été
remplacés par des marqueurs `CHANGER_MOI_...` : il faut remettre les vraies
valeurs (de préférence via des variables d'environnement) avant usage.

## Contenu

- `wazuh/ossec.conf` : configuration du gestionnaire Wazuh. La clé
  d'enrôlement authd a été masquée.
- `wazuh/local_rules.xml` : règles personnalisées (dont les règles Windows
  ajoutées pour la SAÉ).
- `wazuh/docker-compose.yml` : pile Wazuh (manager, indexer, dashboard). Les
  mots de passe par défaut de Wazuh ont été masqués.
- `rcf/detecteur.json` : configuration du détecteur d'anomalies (Random Cut
  Forest), feature `operational_alert_count`, intervalle de 10 minutes.
- `rcf/moniteurs.json` : les deux moniteurs d'alerte. On y voit la différence
  d'index qui explique pourquoi le moniteur temps réel ne déclenchait pas
  (voir la documentation technique) : le moniteur de laboratoire lit un index
  ordinaire, le moniteur temps réel lit l'index système verrouillé.
- `gns3/SAE51-NOC-SOC.gns3` : la topologie du réseau (projet GNS3).
- `zabbix/media-type-SAE51-Orchestrator.yaml` : média webhook Zabbix qui prévient l'orchestrateur (jeton via macro).
- `zabbix/action-SAE51-incidents.md` : description de l'action Zabbix (non exportable en fichier).
- `pfsense/config.xml` : configuration pfSense (VLAN, règles, SNMP, syslog). Hash du mot de passe, communauté SNMP et clé privée du certificat masqués.
- `compose/glpi-mailpit.yaml` : GLPI, sa base MySQL et Mailpit (DOCKER-HOST), reconstruit depuis les conteneurs en service.

## À compléter

Ces exports se font depuis les interfaces web et ne sont pas encore inclus :

- `graylog/content-pack-sae51-soc.json` : content pack Graylog complet (inputs pfSense/Linux/Windows/Wazuh RCF, streams, pipelines, definitions d'evenements, notifications mail, dashboard SOC). Reimportable via System > Content Packs > Upload. Les mots de passe TLS sont masques par Graylog a l'export.
