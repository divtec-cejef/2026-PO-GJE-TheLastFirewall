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
| Serveur de sauvegarde | — | Proxmox Backup : sauvegarde les VM |
| VM Windows Server | 192.168.100.51 | le jeu (`serveur/`) |
| VM Windows 11 Pro | 192.168.100.52 | superviseur + écran vitrine (`client/`) |
| NUC | — | poste du formateur, bureau à distance vers les 2 VM (`nuc/`) |

## Contenu du dépôt

```
serveur/   le jeu — à copier dans C:\TLF sur la VM Windows Server
client/    superviseur et écran vitrine — à copier dans C:\TLF sur la VM Windows 11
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
| VM serveur | `creer_exe.bat` | optionnel : fabrique `TheLastFirewall.exe` |
| VM client | `lancer_superviseur.bat` | superviseur technique (F11 : plein écran) |
| VM client | `lancer_supervision.bat` | écran vitrine animé |
| VM client | `lancer_supervision_demo.bat` | écran vitrine avec une partie simulée, sans serveur |

Le pas à pas complet (allumer, démo, éteindre, dépannage) est dans
[`docs/stage/Fiche_demarrage_The_Last_Firewall.pdf`](docs/stage/Fiche_demarrage_The_Last_Firewall.pdf).

## Le jeu

6 missions, 3 modes (Classique 6 min, Libre sans chrono, Stress) :
pare-feu, carte réseau (DNS), câblage, nettoyer un PC (virus), droits d'un dossier,
portail d'applications. Le serveur se remet à zéro tout seul à la fin de chaque partie.
