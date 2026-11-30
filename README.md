# The Last Firewall

Jeu de cybersécurité en Python/Tkinter, joué sur un **vrai serveur Windows** :
chaque mission réussie lance de vraies commandes (pare-feu, DNS, droits NTFS…)
et un poste de supervision montre en direct ce qui change sur le réseau.

Projet du groupe **ATRE** — CEJEF, Division technique (DIVTEC).
Utilisé aux portes ouvertes, puis comme **démo d'infrastructure pour les stages**.

![Infrastructure](docs/stage/schema_infrastructure.png)

## Infrastructure

| Machine | Adresse | Rôle |
|---|---|---|
| Point d'accès | 192.168.100.1 | Internet, passerelle et DNS |
| Serveur Proxmox | 192.168.100.2 | fait tourner les 2 VM (https://192.168.100.2:8006) |
| Serveur de sauvegarde | 192.168.100.3 | Proxmox Backup : sauvegarde les VM |
| VM Windows Server | 192.168.100.51 | le jeu (`serveur/`) |
| VM Windows 11 Pro | 192.168.100.52 | superviseur réseau (`client/`) |
| NUC | 192.168.100.85 | poste du formateur, bureau à distance vers les 2 VM (`nuc/`) |

## Contenu du dépôt

```
serveur/   le jeu — à copier dans C:\TLF sur la VM Windows Server
client/    le superviseur réseau — à copier dans C:\TLF sur la VM Windows 11
nuc/       2 raccourcis Bureau à distance, à mettre sur le bureau du NUC
docs/
  stage/            fiche de démarrage (démo de 5 min) + schéma de l'infrastructure
  portes-ouvertes/  documentation du stand, fiche rapide et affiche
```

## Installation

Prérequis : Python 3 (avec Tkinter) sur les deux VM.

1. **VM serveur** : copier `serveur/` dans `C:\TLF`, puis lancer `installer_serveur.bat` (en administrateur).
2. **VM client** : copier `client/` dans `C:\TLF`, puis lancer `installer_client.bat`.
3. **NUC** : copier les deux fichiers `.rdp` de `nuc/` sur le bureau.

## Utilisation

| Où | Fichier | Ce que ça fait |
|---|---|---|
| VM serveur | `lancer.bat` | lance le jeu (demande les droits administrateur) |
| VM serveur | `restaurer_reseau.bat` | remet la configuration réseau si le jeu a été coupé |
| VM client | `lancer_superviseur.bat` | superviseur réseau (F11 : plein écran) |

Le pas à pas complet (allumer, démo, éteindre, dépannage) est dans
[`docs/stage/Fiche_demarrage_The_Last_Firewall.pdf`](docs/stage/Fiche_demarrage_The_Last_Firewall.pdf).

## Version .exe (démo)

`TheLastFirewall.exe` est une **version démo** du jeu : elle tourne sur n'importe quel PC Windows,
sans Python ni droits administrateur, et **ne modifie rien sur l'ordinateur** (aucune commande
Windows, aucun dossier créé, aucun port ouvert ; seuls `scores.json` et `avis.json` sont écrits
à côté du .exe). Le vrai jeu du serveur reste lancé par `serveur/lancer.bat`.

Deux façons de l'obtenir :

- **Automatique (GitHub)** : onglet **Actions** > « Fabriquer le .exe » > **Run workflow**.
  L'exe se télécharge dans le résultat du workflow (*Artifacts*). Il est aussi refait à chaque
  modification du dossier `serveur/`, et joint à une *Release* quand on pousse un tag `v1.0`.
- **Sur un PC Windows** avec Python : double-clic sur `serveur/creer_exe.bat`.

Pour tester la même démo avec le .py : `py the_last_firewall.py --demo`.

## Le jeu

6 missions, 3 modes (Classique 6 min, Libre sans chrono, Stress) :
pare-feu, carte réseau (DNS), câblage, nettoyer un PC (virus), droits d'un dossier,
portail d'applications. L'infrastructure se remet à zéro tout seul à la fin de chaque partie.
