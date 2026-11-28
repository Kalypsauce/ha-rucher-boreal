# Rucher Boréal pour Home Assistant

Intégration Home Assistant (HACS) **en lecture seule** pour [Rucher Boréal](https://rucherboreal.com), le suivi de ruches : température et humidité des ruches, état des passerelles, missions à venir.

*English version below.*

## Français

### Ce que vous obtenez

- **Un appareil par rucher** : température et humidité moyennes (calculées sur les lectures récentes des capteurs dans les ruches, 6 h maximum), nombre de ruches, missions ouvertes aujourd'hui, passerelles en ligne.
- **Un appareil par passerelle** : connexion (en ligne, en retard ou éteinte), tension de la batterie, signal (WiFi en dBm ou cellulaire CSQ), capteurs entendus, dernière communication, version du micrologiciel.
- **Un appareil par capteur** (dans une ruche ou à l'extérieur) : température, humidité, batterie (V pour les capteurs BLE, % pour les capteurs tiers), RSSI (désactivé par défaut), dernière communication, liaison.
- **Un calendrier par rucher** : les missions de 7 jours avant aujourd'hui jusqu'à 60 jours après (les missions annulées sont exclues).

Les ruchers, passerelles et capteurs ajoutés ou retirés dans Rucher Boréal apparaissent ou disparaissent automatiquement dans Home Assistant.

### Prérequis

- Un **abonnement payant** Rucher Boréal : les clés API n'existent que pour les plans payants (le serveur le vérifie).
- Home Assistant 2025.6 ou plus récent.

### Créer la clé API (lecture seule)

1. Dans Rucher Boréal, ouvrez **Paramètres → IA et API**.
2. Créez une clé API en **lecture seule**. Cochez les zones **Capteurs** (`sensors`) et **Missions** (`missions`). Choisissez les ruchers à exposer et, au besoin, une date d'expiration.
3. Copiez la clé (`rb_live_` suivi de 43 caractères). Elle n'est affichée qu'une fois.

Sans la zone « Capteurs », les entités de capteurs ne sont pas créées; sans la zone « Missions », il n'y a ni calendrier ni compteur de missions. L'accès « IA » de votre compte doit aussi être activé dans Rucher Boréal.

### Installation avec HACS

1. HACS → menu ⋮ → **Dépôts personnalisés** → ajoutez `https://github.com/Kalypsauce/ha-rucher-boreal` avec la catégorie **Intégration**.
2. Cherchez « Rucher Boréal », téléchargez, puis redémarrez Home Assistant.
3. **Paramètres → Appareils et services → Ajouter une intégration → Rucher Boréal**, et collez la clé API.

L'adresse du serveur (`https://rucherboreal.com/api/mcp`) n'est pas configurable : la clé n'est jamais envoyée ailleurs.

### Options

- **Intervalle de mise à jour** : 10 minutes par défaut, 5 minutes au minimum.

### Limites d'appels

Le serveur limite chaque clé à **60 appels par minute et 2000 par jour**. L'intégration ménage ce budget : un seul appel par rucher à chaque mise à jour (la liste des appareils contient déjà les dernières lectures), les missions toutes les 30 minutes, la liste des ruchers toutes les heures (un nouveau rucher apparaît en moins d'une heure). Si vous avez beaucoup de ruchers, l'intervalle réel est augmenté automatiquement pour rester sous environ 1500 appels par jour (un avertissement est écrit dans le journal). Si la limite est atteinte, les dernières données sont conservées jusqu'à la prochaine mise à jour réussie.

Si la clé est révoquée, expirée ou si l'accès IA est désactivé, Home Assistant vous demande une nouvelle clé (réauthentification). Si aucun de vos ruchers n'a d'abonnement payant, une réparation « Abonnement payant requis » s'affiche.

### Confidentialité

L'intégration ne fait que **lire**. Aucune adresse MAC, aucun numéro de série, aucune position GPS ni aucun identifiant de carte SIM ne quitte le serveur. Les noms (ruchers, ruches, missions) sont ceux que vous avez saisis et ne servent qu'à nommer les appareils et les événements. La clé API est stockée dans la configuration de Home Assistant; elle est masquée dans les diagnostics. Aucune télémétrie : rien n'est envoyé ailleurs qu'à rucherboreal.com.

### Sécurité

- **Créez une clé dédiée à Home Assistant**, en **lecture seule** (toujours), limitée aux **ruchers nécessaires** et aux zones **Capteurs** (`sensors`) et **Missions** (`missions`) seulement, avec une **date d'expiration**.
- Si votre instance Home Assistant est compromise (ou si une sauvegarde fuit), **révoquez la clé** dans Rucher Boréal : **Paramètres → IA et API**.
- La clé exige un **abonnement payant**.
- Home Assistant affiche les **noms** de vos ruchers, ruches, capteurs et missions : toute personne qui a accès à votre Home Assistant les voit.
- La clé est enregistrée **en clair** dans `.storage/core.config_entries` de Home Assistant et se retrouve dans ses sauvegardes : utilisez des sauvegardes chiffrées.
- Le client n'utilise que HTTPS (certificat vérifié), ne suit aucune redirection, limite la taille des réponses à 1 Mio et nettoie les textes reçus (longueur, caractères de contrôle).

Voir [SECURITY.md](SECURITY.md) pour signaler une vulnérabilité.

### Hypothèses et limites connues

- Le compteur « missions ouvertes aujourd'hui » se base sur les missions de la fenêtre du calendrier (7 jours avant aujourd'hui et plus tard) : une mission en retard de plus de 7 jours n'est pas comptée.
- Le calendrier ne montre que cette fenêtre; une navigation hors fenêtre ne déclenche aucun appel supplémentaire.
- Les missions sans date de début n'apparaissent pas (le serveur filtre sur la date de début).

---

## English

Read-only Home Assistant (HACS) integration for [Rucher Boréal](https://rucherboreal.com), a hive-monitoring service: hive temperature and humidity, gateway health and upcoming missions.

### What you get

- **One device per apiary**: average temperature and humidity (from fresh in-hive readings, at most 6 h old), hive count, open missions today, gateways online.
- **One device per gateway**: connectivity (online, late or powered off), battery voltage, signal (WiFi dBm or cellular CSQ), nodes heard, last seen, firmware version.
- **One device per sensor node** (in a hive or outdoor): temperature, humidity, battery (V for BLE nodes, % for third-party sensors), RSSI (disabled by default), last seen, link.
- **One calendar per apiary**: missions from 7 days ago to 60 days ahead (cancelled missions excluded).

New or removed apiaries, gateways and nodes appear or disappear automatically.

### Requirements

- A **paid Rucher Boréal plan**: API keys only exist for paid plans (enforced by the server).
- Home Assistant 2025.6 or newer.

### Create a read-only API key

1. In Rucher Boréal open **Settings → AI and API**.
2. Create a **read-only** API key with the areas **Sensors** (`sensors`) and **Missions** (`missions`). Pick the apiaries to expose and, optionally, an expiry.
3. Copy the key (`rb_live_` followed by 43 characters). It is shown once.

Without the sensors area no sensor entities are created; without the missions area there is no calendar and no mission counter. AI access must also be switched on for your account.

### Install with HACS

1. HACS → ⋮ menu → **Custom repositories** → add `https://github.com/Kalypsauce/ha-rucher-boreal` as category **Integration**.
2. Search for "Rucher Boréal", download, restart Home Assistant.
3. **Settings → Devices & services → Add integration → Rucher Boréal**, paste the API key.

The server address (`https://rucherboreal.com/api/mcp`) is not configurable: the key is never sent anywhere else.

### Options

- **Update interval**: 10 minutes by default, 5 minutes minimum.

### Rate limits

The server allows **60 calls per minute and 2000 per day** per key. The integration budgets them: one call per apiary per update (the device list already carries the latest readings), missions every 30 minutes, the apiary list every hour (a new apiary shows up within the hour). With many apiaries the effective interval is raised automatically to stay under about 1500 calls per day (a warning is logged). When the limit is hit the last data is kept until the next successful update.

A revoked or expired key, or AI access switched off, triggers a reauthentication request. If none of your apiaries is on a paid plan a "Paid plan required" repair issue is raised.

### Privacy

The integration only **reads**. No MAC address, serial number, GPS position or SIM identifier leaves the server. Names (apiaries, hives, missions) are what you typed in Rucher Boréal and are only used to name devices and events. The API key lives in the Home Assistant config entry and is redacted from diagnostics. No telemetry: nothing is sent anywhere except rucherboreal.com.

### Security

- **Create a dedicated key for Home Assistant**, **read-only** (always), limited to the **apiaries you need** and to the **Sensors** (`sensors`) and **Missions** (`missions`) areas only, with an **expiry date**.
- If your Home Assistant instance is compromised (or a backup leaks), **revoke the key** in Rucher Boréal: **Settings → AI and API**.
- The key requires a **paid plan**.
- Home Assistant shows the **names** of your apiaries, hives, sensors and missions: anyone with access to your Home Assistant sees them.
- The key is stored **unencrypted** in Home Assistant's `.storage/core.config_entries` and ends up in its backups: use encrypted backups.
- The client only uses HTTPS (certificate verified), never follows redirects, caps responses at 1 MiB and sanitises received text (length, control characters).

See [SECURITY.md](SECURITY.md) to report a vulnerability.

### Known limitations

- "Open missions today" uses the calendar window (from 7 days ago): a mission overdue by more than 7 days is not counted.
- The calendar only shows that window; browsing outside it makes no extra API call.
- Missions without a start date are not listed (the server filters on start date).

### Development

```bash
pip install -r requirements_test.txt
pytest            # pure tests run anywhere; tests/ha needs Linux or macOS (Home Assistant imports fcntl)
```

Licence: MIT.
