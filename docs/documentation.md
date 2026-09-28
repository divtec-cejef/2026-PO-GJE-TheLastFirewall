# Documentation d'installation — Infrastructure TheLastFirewall

Documentation pas à pas permettant de reproduire l'infrastructure du projet : serveur Proxmox, VM Windows 11, VM Windows Server, VM Zabbix (Debian 12), VM MariaDB (Debian 13), et backups.

## Sommaire

1. [Préparation du serveur](#1-préparation-du-serveur)
2. [Installation de Proxmox VE](#2-installation-de-proxmox-ve)
3. [Création de la VM Windows 11](#3-création-de-la-vm-windows-11)
4. [Création de la VM Windows Server](#4-création-de-la-vm-windows-server)
5. [Création de la VM Zabbix (Debian 12)](#5-création-de-la-vm-zabbix-debian-12)
6. [Mise en place des backups](#6-mise-en-place-des-backups)
7. [Installation de MariaDB sur une VM séparée (Debian 13)](#7-installation-de-mariadb-sur-une-vm-séparée-debian-13)
<<<<<<< HEAD
8. [Création et test de l'environnement virtuel Python (venv)](#8-création-et-test-de-lenvironnement-virtuel-python-venv)
=======
>>>>>>> ab6f4d7a4af32b0da729cb3dbf03e32c304a23e4

---

## 1. Préparation du serveur

Matériel : **HPE ProLiant MicroServer Gen10 Plus v2**

1. Vérifier la version du **BIOS** et la mettre à jour si une version plus récente existe (site HPE Support > télécharger le firmware correspondant au modèle).
2. Vérifier le firmware de la **carte réseau** et le mettre à jour de la même façon si nécessaire.

## 2. Installation de Proxmox VE

1. Télécharger l'ISO Proxmox VE sur proxmox.com.
2. Créer une clé USB bootable avec l'ISO (Rufus ou balenaEtcher).
3. Démarrer le MicroServer sur la clé USB, suivre l'installeur graphique Proxmox (partitionnement du disque, mot de passe root, configuration réseau/IP fixe).
4. Une fois installé, accéder à l'interface web : `https://<IP_DU_SERVEUR>:8006`

---

## 3. Création de la VM Windows 11

### 3.1. Uploader les ISO nécessaires

1. `Datacenter > storage > ISO Images > Upload` : ajouter l'ISO Windows 11.
2. Ajouter aussi l'ISO VirtIO : https://fedorapeople.org/groups/virt/virtio-win/direct-downloads/stable-virtio/virtio-win.iso (drivers réseau/disque).

### 3.2. Créer la VM

1. Clic droit sur le nœud > **Create VM**.
2. **General** : nom de la VM.
3. **OS** : ISO Windows 11, Type = Microsoft Windows, Version = 11/2022. Cocher "Add additional drive for VirtIO" avec l'ISO VirtIO.
4. **System** (obligatoire pour Windows 11) :
   - Machine : `q35`
   - BIOS : `OVMF (UEFI)`
   - Cocher **Add TPM** (version 2.0)
   - Cocher **Qemu Agent**
   - Un disque EFI est ajouté automatiquement, ne pas le supprimer.
5. **Disks** : Bus/Device = `SATA` (simple, sans driver à charger) ou `VirtIO SCSI single` (plus performant, nécessite de charger un driver pendant l'install). Taille : 64 Go minimum.
6. **CPU** : 2-4 cores minimum.
7. **Memory** : 4096 Mo minimum, 8192 recommandé.
8. **Network** : Model = VirtIO (paravirtualized), bridge vmbr0.

### 3.3. Installer Windows 11

1. Démarrer la VM.
2. Si `SATA` a été choisi à l'étape 3.2.5, le disque est visible directement, passer à l'étape 3.
   Si `VirtIO` a été choisi : à l'écran "Où voulez-vous installer Windows ?" (aucun disque visible), cliquer **Charger un pilote** > **Parcourir** > lecteur VirtIO > `vioscsi` > `w11` (ou `w10` si absent) > `amd64`, sélectionner le driver, **Suivant**.
3. À l'écran de compte/connexion internet, pour installer avec un **compte local** (sans obliger un compte Microsoft) :
   - `Shift + F10` pour ouvrir l'invite de commande, taper `OOBE\BYPASSNRO`, la VM redémarre et l'option "Je n'ai pas de connexion Internet" réapparaît.
   - Alternative fiable : désactiver temporairement le réseau (`Hardware > net0 > Disable`) avant de lancer l'installeur, le réactiver après.
4. Terminer l'installation normalement (édition, licence, compte local, mot de passe).

---

## 4. Création de la VM Windows Server

1. Uploader l'ISO Windows Server dans `Datacenter > storage > ISO Images`.
2. **Create VM** : mêmes réglages que pour Windows 11 côté System (OVMF conseillé, TPM optionnel selon la version).
3. **Disks** : `SATA` ou `VirtIO SCSI single`, 40-60 Go minimum.
4. **CPU** : 2-4 cores. **Memory** : 4096-8192 Mo minimum.
5. **Network** : VirtIO, bridge vmbr0.
6. Démarrer et installer (charger le driver VirtIO si ce bus a été choisi, même procédure qu'à l'étape 3.3.2).
7. Une fois installé : configurer le nom de la machine, le mot de passe administrateur, l'IP fixe si besoin.

---

## 5. Création de la VM Zabbix (Debian 12)

### 5.1. Créer la VM sur Proxmox

| Paramètre | Valeur |
|---|---|
| Cores | 2 |
| Mémoire | 4096 Mo |
| Disque | 32 Go |
| Réseau | e1000, bridge vmbr0 |
| ISO | debian-12.0.0-amd64-netinst.iso |
| SCSI Controller | virtio-scsi-single |

### 5.2. Installer Debian 12 avec interface graphique

1. Démarrer la VM, choisir **Graphical install**.
2. Langue / pays / clavier : French (ou English) / Switzerland / Swiss French.
3. Hostname (ex: `zaabix`), domaine vide.
4. Mot de passe root + création d'un utilisateur standard.
5. Partitionnement : **Guided - use entire disk** > **All files in one partition**.
6. Analyse d'autres médias : **Non**.
7. Miroir : pays **Suisse**, miroir **deb.debian.org**.
8. Proxy HTTP : laisser vide.
9. Popularity-contest : **Non**.
10. **Sélection des logiciels** (étape clé) : cocher
    - environnement de bureau Debian
    - GNOME
    - serveur SSH
    - utilitaires usuels du système
11. Installer GRUB : **Oui**.
12. Redémarrer → écran de login GNOME.

### 5.3. Donner les droits sudo à l'utilisateur

L'utilisateur créé pendant l'installation n'est pas dans le groupe `sudo` par défaut, et GDM bloque la connexion directe en `root`.

```bash
# Sur l'écran de login : Ctrl+Alt+F3 pour un TTY texte
# Se connecter avec root + mot de passe root

usermod -aG sudo <nom_utilisateur>

# Ctrl+Alt+F1 pour revenir à l'interface graphique
```

> ⚠️ Le changement de groupe ne prend effet qu'après une **déconnexion complète** de la session graphique. Se déconnecter puis se reconnecter, ensuite `sudo -i` fonctionne.

Vérification : `groups <nom_utilisateur>` doit afficher `sudo`.

### 5.4. Installer Zabbix

```bash
sudo -i
apt update && apt upgrade -y
apt install wget -y

# Repo officiel Zabbix 7.0 pour Debian 12
wget https://repo.zabbix.com/zabbix/7.0/debian/pool/main/z/zabbix-release/zabbix-release_latest_7.0+debian12_all.deb
dpkg -i zabbix-release_latest_7.0+debian12_all.deb
apt update

# Zabbix + MariaDB (mysql-server n'existe pas nativement sur Debian 12)
apt install zabbix-server-mysql zabbix-frontend-php zabbix-apache-conf zabbix-sql-scripts zabbix-agent mariadb-server -y
```

### 5.5. Configurer la base de données

```bash
mysql -u root
```
```sql
CREATE DATABASE zabbix CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
CREATE USER 'zabbix'@'localhost' IDENTIFIED BY 'motdepasse';
GRANT ALL PRIVILEGES ON zabbix.* TO 'zabbix'@'localhost';
FLUSH PRIVILEGES;
exit;
```

Import du schéma (1 à 5 min selon les ressources) :
```bash
zcat /usr/share/zabbix-sql-scripts/mysql/server.sql.gz | mysql --default-character-set=utf8mb4 -uzabbix -p zabbix
```

Configurer le mot de passe :
```bash
nano /etc/zabbix/zabbix_server.conf
# chercher DBPassword= et retirer le "# " devant si commenté, mettre le mot de passe
```

> ⚠️ **Piège fréquent** : si la ligne reste `# DBPassword=...` (commentée), le service tourne (`active (running)`) mais le port 10051 n'écoute pas et l'interface web affiche "Le serveur Zabbix ne fonctionne pas". Vérifier avec `grep DBPassword /etc/zabbix/zabbix_server.conf` et `tail -30 /var/log/zabbix/zabbix_server.log` (erreur `Access denied ... using password: NO`).

Démarrer les services :
```bash
systemctl restart zabbix-server zabbix-agent apache2
systemctl enable zabbix-server zabbix-agent apache2
```

### 5.6. Passer le frontend web en français

```bash
apt install locales
dpkg-reconfigure locales
# cocher fr_FR.UTF-8 (pas de fr_CH disponible pour Zabbix), valider

apt install php-php-gettext -y
systemctl restart apache2
```
Recharger la page (Ctrl+Shift+R).

### 5.7. Terminer l'installation via le navigateur

`http://localhost/zabbix` (ou `http://<IP_VM>/zabbix` à distance) :

1. Langue : French
2. Vérification des prérequis
3. Connexion DB : `localhost`, port `0`, base `zabbix`, utilisateur `zabbix`, mot de passe défini en 5.5
4. Paramètres : nom du serveur (ex `ZABBIX`), fuseau horaire `Europe/Zurich`
5. Résumé pré-installation → valider
6. Installer

**Connexion par défaut** : `Admin` / `zabbix`

### 5.8. Accès à distance

```bash
ip a   # récupérer l'IP de la VM
```
Depuis un autre PC du réseau : `http://<IP_VM_ZABBIX>/zabbix`

Si ça ne marche pas, vérifier le pare-feu : `systemctl status ufw` puis `ufw allow 80/tcp` si actif.

### 5.9. Ajouter un hôte à surveiller (exemple Windows Server)

**Côté VM Windows :**
1. Télécharger **Zabbix agent 2** (pas l'agent simple) sur zabbix.com/download_agents, version 7.x, MSI 64-bit.
2. Installer : Host name (ex `WIN-SRV-01`), Zabbix server IP/DNS = IP de la VM ZABBIX, port `10050`, Server for active checks = IP de la VM ZABBIX.
3. Vérifier le service dans `services.msc`.
4. Autoriser le port dans le pare-feu Windows (PowerShell admin) :
```powershell
New-NetFirewallRule -DisplayName "Zabbix Agent" -Direction Inbound -Protocol TCP -LocalPort 10050 -Action Allow
```

**Test depuis la VM ZABBIX :**
```bash
apt install zabbix-get -y
zabbix_get -s <IP_WINDOWS> -p 10050 -k agent.ping   # doit retourner 1
```

**Côté interface web :**
1. `Collecte de données > Hôtes > Créer un hôte`
2. Nom = identique au Host name côté agent
3. Groupe d'hôtes dédié
4. Interface Agent, IP de la VM cible, port `10050`
5. Onglet **Modèles** : ajouter **Windows by Zabbix agent**
6. Vérifier dans `Surveillance > Hôtes` que l'indicateur ZBX passe vert

### 5.10. Monitoring réseau, firewall et ports en temps réel

Sur la VM Windows, dans `C:\Program Files\Zabbix Agent 2\zabbix_agent2.conf` :
```ini
UnsafeUserParameters=1
UserParameter=firewall.status,powershell -Command "(Get-NetFirewallProfile -Profile Domain).Enabled"
UserParameter=port.445.status,powershell -Command "if (Test-NetConnection -ComputerName localhost -Port 445 -InformationLevel Quiet) {1} else {0}"
```
(une ligne par port à surveiller, redémarrer le service après modification)

Dans Zabbix :
1. `Collecte de données > Hôtes > [hôte] > Éléments > Créer un élément` — Type Zabbix agent, clé `firewall.status` (ou `port.445.status`), intervalle `5s`-`10s`.
2. `Déclencheurs > Créer un déclencheur` : ex `last(/Windows-SRV-01/firewall.status)=0` → alerte "Firewall désactivé".
3. `Tableaux de bord` : dashboard avec widgets Graphique (trafic réseau), Dernières données (CPU/RAM), Problèmes (alertes en direct).

---

## 6. Mise en place des backups

> ⚠️ Contexte : un disque physique du MicroServer est déjà tombé en panne, causant une perte de données. La backup doit se faire sur un support **physiquement séparé**.

### 6.1. Backup locale sur disque externe (Proxmox VE)

#### 6.1.1. Préparer le disque externe

1. Brancher le disque/clé USB sur le MicroServer.
2. `Datacenter > [nœud] > Disks` : le disque doit apparaître (ex `/dev/sdb`).
3. Sélectionner le disque > **Wipe Disk** (efface tout dessus).
4. `Disks > Directory > Create : Directory` : sélectionner le disque, système de fichiers `ext4`, formatage et montage automatique (ex `/mnt/pve/backup-usb`).

#### 6.1.2. Ajouter le stockage de backup

`Datacenter > Storage > Add > Directory` :
- Nom : `backup-usb`
- Chemin : celui monté à l'étape 6.1.1
- Content : cocher **VZDump backup file**

#### 6.1.3. Planifier les backups

`Datacenter > Backup > Add` :
- Storage : `backup-usb`
- Sélection : VM à sauvegarder
- Schedule : ex tous les jours à 2h
- Mode : Snapshot
- Retention : définir un nombre max de sauvegardes gardées (ex 5 dernières)

#### 6.1.4. Tester

`Datacenter > Backup > [tâche] > Run now`, vérifier ensuite dans `backup-usb > Content` que le fichier de backup est bien apparu.

#### 6.1.5. Bonne pratique

Un disque USB branché en permanence reste vulnérable si le serveur tombe en panne complètement. Idéalement, le débrancher après la sauvegarde et le stocker ailleurs, ou faire tourner plusieurs disques en rotation.

### 6.2. Backup sur un second serveur — Proxmox Backup Server (PBS)

Pour une meilleure résilience (le serveur principal peut tomber en panne entièrement, alim/carte mère comprises), un second serveur identique (HPE ProLiant MicroServer Gen10 Plus v2) est dédié aux backups avec **Proxmox Backup Server (PBS)**.

#### 6.2.1. Configurer le RAID matériel avant l'installation

Le contrôleur de stockage HPE gère le RAID au niveau matériel. Sur ce second serveur équipé de 2 SSD + 2 HDD :

1. Au démarrage, entrer dans l'utilitaire de configuration du contrôleur (touche indiquée à l'écran POST HPE, souvent `F9`, ou une option dédiée type "Smart Storage Administrator").
2. Si un array existe déjà sur les SSD et doit être refait : dans **Array Configuration**, sélectionner l'array existant > **Delete Array** / **Delete Logical Drive** > confirmer.
   > ⚠️ Supprimer un array efface toutes les données dessus.
3. Créer un array sur les **2 SSD** en **RAID 1** (mirror) — destiné au disque système de PBS.
4. Créer un second array sur les **2 HDD** en **RAID 1** (mirror) — destiné au Datastore (stockage des sauvegardes).
5. Sauvegarder la configuration (souvent `F10` ou bouton *Save*), redémarrer. Deux volumes logiques doivent apparaître (au lieu de 4 disques physiques).

#### 6.2.2. Installer Proxmox Backup Server

1. Télécharger l'ISO **Proxmox Backup Server** (dernière version) sur proxmox.com/en/downloads.
2. Créer une clé USB bootable (Rufus ou balenaEtcher).
3. Démarrer le serveur sur la clé USB, suivre l'installeur graphique : sélectionner le volume RAID1 des SSD comme disque cible, définir le mot de passe root, configurer l'IP fixe (même plage que le Proxmox VE principal) et un **hostname différent** de celui du serveur principal (éviter les conflits réseau).
4. Redémarrer une fois l'installation terminée.

#### 6.2.3. Créer le Datastore

1. Accéder à l'interface web : `https://<IP_DU_PBS>:8007`, se connecter avec `root` + mot de passe défini à l'install.
2. Le volume RAID1 des 2 HDD doit apparaître dans **Administration > Storage/Disks**.
3. **Datastore > Add Datastore** : nom (ex `backup-proxmox`), pointer vers le volume RAID1 des HDD.

#### 6.2.4. Connecter le PBS au Proxmox VE principal

Sur le Proxmox VE principal : `Datacenter > Storage > Add > Proxmox Backup Server`
- Renseigner l'IP du PBS
- Datastore : nom créé à l'étape 6.2.3
- Identifiants : `root@pam` + mot de passe du PBS

#### 6.2.5. Planifier les backups vers le PBS

`Datacenter > Backup > Add` :
- Storage : le PBS ajouté à l'étape 6.2.4
- Sélection des VM à sauvegarder
- Schedule (ex quotidien)
- Mode : Snapshot

Les sauvegardes suivantes seront **incrémentales** automatiquement (plus rapides et plus légères qu'un vzdump classique sur disque local).

#### 6.2.6. Tester

`Datacenter > Backup > [tâche] > Run now`, vérifier dans PBS (`Datastore > Content`) que la sauvegarde apparaît bien.

---

## 7. Installation de MariaDB sur une VM séparée (Debian 13)

Architecture : MariaDB tourne sur sa propre VM (Debian 13), distincte de la VM Zabbix (Debian 12). Les deux VM sont créées sur le même Proxmox VE, chacune avec sa propre IP.

### 7.1. Installer MariaDB sur la VM Debian 13

```bash
sudo -i
apt update
apt install mariadb-server -y
mysql_secure_installation
```

Répondre aux questions :
- Mot de passe root actuel : Entrée (vide)
- Passer à l'authentification `unix_socket` : `n`
- Définir un mot de passe root : `Y` + saisir le mot de passe
- Supprimer les utilisateurs anonymes : `Y`
- Interdire la connexion root à distance : `Y`
- Supprimer la base de test : `Y`
- Recharger les privilèges : `Y`

Vérifier que le service tourne :
```bash
systemctl status mariadb
systemctl enable mariadb
```

### 7.2. Autoriser les connexions à distance

Par défaut, MariaDB n'écoute que sur `localhost`. Il faut l'ouvrir au réseau pour que la VM Zabbix (Debian 12) puisse s'y connecter :

```bash
nano /etc/mysql/mariadb.conf.d/50-server.cnf
# chercher la ligne bind-address = 127.0.0.1
# la remplacer par : bind-address = 0.0.0.0

systemctl restart mariadb
```

### 7.3. Créer la base de données avec accès distant

```bash
mysql -u root -p
```

```sql
CREATE DATABASE zabbix CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
CREATE USER 'zabbix'@'<IP_VM_ZABBIX>' IDENTIFIED BY 'motdepasse';
GRANT ALL PRIVILEGES ON zabbix.* TO 'zabbix'@'<IP_VM_ZABBIX>';
FLUSH PRIVILEGES;
exit;
```

> ⚠️ Remplacer `<IP_VM_ZABBIX>` par l'IP exacte de la VM Zabbix (Debian 12). Un `%` à la place autorise n'importe quelle IP (moins sécurisé, à éviter en prod).

### 7.4. Ouvrir le port 3306 dans le pare-feu (si actif)

```bash
systemctl status ufw
ufw allow from <IP_VM_ZABBIX> to any port 3306
```

### 7.5. Importer le schéma Zabbix (depuis la VM Zabbix)

Le fichier `server.sql.gz` reste sur la VM Zabbix (installé avec `zabbix-sql-scripts`), mais l'import cible la base distante sur la VM MariaDB :

```bash
zcat /usr/share/zabbix-sql-scripts/mysql/server.sql.gz | mysql --default-character-set=utf8mb4 -h <IP_VM_MARIADB> -uzabbix -p zabbix
```

### 7.6. Configurer zabbix_server.conf pour pointer vers la base distante

Sur la VM Zabbix (Debian 12) :

```bash
nano /etc/zabbix/zabbix_server.conf
```

Modifier/ajouter :

```ini
DBHost=<IP_VM_MARIADB>
DBPassword=motdepasse
```

(ne pas laisser `# ` devant les lignes)

```bash
systemctl restart zabbix-server
```

### 7.7. Tester la connexion depuis la VM Zabbix

```bash
mysql -h <IP_VM_MARIADB> -uzabbix -p zabbix -e "SHOW TABLES;"
```
Si la liste des tables s'affiche, la connexion entre les deux VM fonctionne.

<<<<<<< HEAD
> ⚠️ Sur Debian 13, le paquet est `mariadb-server` (pas `mysql-server`, absent des dépôts).

---

## 8. Création et test de l'environnement virtuel Python (venv)

### 8.1. Créer et tester l'environnement virtuel

#### 8.1.1. Ouvrir le terminal dans le dossier du projet

Naviguer vers le répertoire du projet :

```bash
cd /chemin/vers/votre/projet
```

#### 8.1.2. Créer l'environnement virtuel

Exécuter la commande `venv` en spécifiant le nom du dossier cible (généralement `venv` ou `.venv`) :

```bash
python3 -m venv venv
```

Sur Windows, utiliser `python -m venv venv`.

#### 8.1.3. Activer l'environnement

Selon le système d'exploitation, lancer la commande d'activation appropriée :

**macOS / Linux :**
```bash
source venv/bin/activate
```

**Windows (PowerShell) :**
```powershell
.\venv\Scripts\Activate.ps1
```

**Windows (Invite de commandes CMD) :**
```bat
venv\Scripts\activate.bat
```

> Vérification immédiate : le nom de l'environnement `(venv)` doit désormais apparaître au début de l'invite du terminal.

#### 8.1.4. Tester l'isolation de l'environnement

Installer un package de test (ex: `requests`) puis vérifier le chemin de l'exécutable Python :

```bash
# 1. Installer une bibliothèque de test
pip install requests

# 2. Vérifier que Python pointe bien vers le dossier du venv
which python      # macOS/Linux
where python      # Windows
```

Créer ensuite un fichier `test_env.py` pour tester l'importation :

```python
import sys
import requests

print("--- TEST VENV ---")
print(f"Exécutable Python : {sys.executable}")
print(f"Version de requests : {requests.__version__}")
```

Exécuter le script :

```bash
python test_env.py
```

#### 8.1.5. Désactiver l'environnement

Une fois le travail terminé, quitter l'environnement virtuel :

```bash
deactivate
```

### 8.2. Commandes essentielles de gestion

| Action | Commande |
|---|---|
| Lister les packages installés | `pip list` |
| Générer le fichier de dépendances | `pip freeze > requirements.txt` |
| Réinstaller les dépendances | `pip install -r requirements.txt` |
=======
> ⚠️ Sur Debian 13, le paquet est `mariadb-server` (pas `mysql-server`, absent des dépôts).
>>>>>>> ab6f4d7a4af32b0da729cb3dbf03e32c304a23e4
