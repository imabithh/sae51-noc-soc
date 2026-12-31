# Action Zabbix : SAE51 - Incidents automatiques

Les actions Zabbix ne s'exportent pas en fichier. Voici la configuration,
relevée dans l'interface (Alerts > Actions > Trigger actions).

- **Nom** : SAE51 - Incidents automatiques
- **État** : activée

## Conditions
- Gravité du déclencheur supérieure ou égale à **Warning**
- Groupe d'hôtes parmi : Linux servers, Zabbix servers, Discovered hosts,
  Virtual machines, Hypervisors, Applications, Databases, Network devices,
  Windows servers

## Opérations
- Envoyer un message à l'utilisateur **Admin** via le média
  **SAE51-Orchestrator** (le webhook), qui appelle
  `http://192.168.20.10:8090/event` sur l'orchestrateur.

Le média webhook lui-même est dans `media-type-SAE51-Orchestrator.yaml`.
Le jeton est fourni par le macro `{$SAE51_WEBHOOK_TOKEN}`, à définir côté Zabbix.
