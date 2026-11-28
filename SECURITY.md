# Politique de sécurité / Security policy

*English version below.*

## Français

### Versions prises en charge

Seule la **dernière version publiée** de l'intégration reçoit des correctifs de sécurité. Mettez à jour via HACS.

### Signaler une vulnérabilité

Merci de la signaler **en privé** (pas d'issue publique) :

- via GitHub : onglet **Security** du dépôt → **Report a vulnerability** (Security Advisories); ou
- par courriel : `contact@rucherboreal.com`.

Indiquez la version de l'intégration et de Home Assistant, et les étapes pour reproduire. N'incluez jamais une vraie clé API : si vous en avez collé une par erreur, révoquez-la d'abord (Rucher Boréal → Paramètres → IA et API).

### Périmètre

Dans le périmètre : le code de ce dépôt (`custom_components/rucher_boreal`), son traitement de la clé API et des réponses du serveur, ses journaux et ses diagnostics, ainsi que la chaîne CI du dépôt. Hors périmètre : le service Rucher Boréal lui-même (signalez-le à la même adresse, mais il relève d'un autre code), Home Assistant, HACS.

### Ce que l'intégration stocke et envoie

- **Stockage** : la clé API (`rb_live_…`) est enregistrée dans la configuration de Home Assistant (`.storage/core.config_entries`), **non chiffrée**, comme pour toute intégration Home Assistant. Elle est incluse dans les **sauvegardes** de Home Assistant : utilisez des sauvegardes **chiffrées** et protégez l'accès au dossier de configuration.
- **Réseau** : la clé n'est envoyée qu'à `https://rucherboreal.com/api/mcp` (HTTPS uniquement, certificat vérifié, adresse non configurable, aucune redirection suivie). Rien d'autre n'est envoyé ailleurs.
- **Lecture seule** : l'intégration n'appelle que des outils de lecture (`list_apiaries`, `list_devices`, `list_missions`).
- **Aucune télémétrie** : aucune statistique d'usage, aucun rapport d'erreur, aucun service tiers.
- **Journaux et diagnostics** : la clé, les identifiants et les noms saisis par les utilisateurs n'y figurent pas.

## English

### Supported versions

Only the **latest released version** of the integration receives security fixes. Update through HACS.

### Reporting a vulnerability

Please report **privately** (no public issue):

- on GitHub: the repository **Security** tab → **Report a vulnerability** (Security Advisories); or
- by e-mail: `contact@rucherboreal.com`.

Include the integration and Home Assistant versions and steps to reproduce. Never include a real API key: if you pasted one by mistake, revoke it first (Rucher Boréal → Settings → AI and API).

### Scope

In scope: the code of this repository (`custom_components/rucher_boreal`), how it handles the API key and server responses, its logs and diagnostics, and the repository CI pipeline. Out of scope: the Rucher Boréal service itself (report it to the same address, but it is separate code), Home Assistant, HACS.

### What the integration stores and sends

- **Storage**: the API key (`rb_live_…`) is saved in the Home Assistant configuration (`.storage/core.config_entries`), **unencrypted**, like every Home Assistant integration. It is included in Home Assistant **backups**: use **encrypted** backups and protect access to the configuration folder.
- **Network**: the key is only sent to `https://rucherboreal.com/api/mcp` (HTTPS only, certificate verified, address not configurable, redirects never followed). Nothing is sent anywhere else.
- **Read-only**: the integration only calls read tools (`list_apiaries`, `list_devices`, `list_missions`).
- **No telemetry**: no usage statistics, no error reporting, no third-party service.
- **Logs and diagnostics**: the key, identifiers and user-written names never appear in them.
