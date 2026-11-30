# The Last Firewall

Jeu de cybersécurité en Python/Tkinter, joué sur un **vrai serveur Windows** :
chaque mission réussie lance de vraies commandes (pare-feu, DNS, droits NTFS…)
et un poste de supervision montre en direct ce qui change sur le réseau.

Projet du groupe **ATRE** — CEJEF, Division technique (DIVTEC).
Utilisé aux portes ouvertes, puis comme **démo d'infrastructure pour les stages**.

![Infrastructure](docs/stage/infrastructure.png)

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

## Modifier le jeu

Tout le jeu est dans un seul fichier : **`serveur/the_last_firewall.py`**.
Il est découpé en parties numérotées (`#  1. CONFIGURATION`, `#  5. DONNEES DU JEU`…).
Pour trouver un réglage, ouvre le fichier et cherche son nom avec **Ctrl+F**.

### Les réglages simples (partie 1, en haut du fichier)

| Je veux changer… | Chercher | Exemple |
|---|---|---|
| La durée d'une partie | `DUREE` | `360` = 6 minutes |
| Le nombre de vies | `VIES_MAX` | `3` |
| Les points gagnés / perdus | `POINTS_MISSION`, `POINTS_PIEGE` | `100`, `50` |
| La difficulté du pare-feu | `NIVEAU_FIREWALL` | de `1` (facile) à `5` |
| Le mode Stress | `STRESS_DUREE_MIN`, `STRESS_PERTE_PAR_MANCHE` | durée minimum, secondes en moins par manche |
| Le texte des 3 modes sur l'accueil | `MODES` | |
| Démarrer en fenêtre au lieu du plein écran | `PLEIN_ECRAN` | `False` |
| Les adresses réseau du serveur | `IP_SERVEUR`, `PASSERELLE`, `DNS_ATTENDU`, `DNS_FAUX` | |

### Le contenu des missions (partie 5 « DONNEES DU JEU »)

| Mission | Chercher | Ce qu'on y trouve |
|---|---|---|
| Liste et noms des missions | `MISSIONS`, `NOM_MISSION` | l'ordre et le nom affiché |
| Pare-feu | `NIVEAUX_FIREWALL` | les règles à placer pour chaque niveau |
| Carte réseau (DNS) | `INDICES_DNS`, `MEMO_RESEAU` | les indices et le mémo de l'informaticien |
| Câblage | `NODES`, `CABLES_OK`, `INDICES_CABLES` | les appareils, les bons branchements, les indices |
| Nettoyer un PC (virus) | `FICHIERS_SAINS`, `DEGUISEMENTS_VIRUS`, `TELE_ID`, `TELE_MDP` | les fichiers du bureau, les noms du virus, les codes du post-it |
| Droits d'un dossier | `GROUPES`, `DROITS_ATTENDUS`, `INDICES_NTFS` | les utilisateurs et la bonne réponse |
| Portail d'applications | `APPS`, `INDICES_APPS`, `CONSEILS_APPS` | les 12 applis (`True` = utile, `False` = piège) |
| Fenêtres surprises (arnaques) | `PIEGES`, `VRAIS_POPUPS` | le texte des pop-ups |
| Textes d'explication avant chaque mission | `INTROS` | |
| Phrases drôles de l'écran d'accueil | `ASTUCES` | |
| Les 3 choix du vote de fin | `VOTES` | |

### L'apparence

| Je veux changer… | Chercher |
|---|---|
| Les couleurs | `class Theme` (partie 4) |
| L'image de fond de l'accueil | remplacer `serveur/fond_accueil.png` |
| L'écran d'une mission | `def _ecran_firewall`, `_ecran_carte`, `_ecran_composants`, `_ecran_distant`, `_ecran_ntfs`, `_ecran_apps` (partie 9) |

### Tester une modification

```
py the_last_firewall.py --demo
```
Le jeu se lance en version démo : on peut tout tester **sans rien modifier sur l'ordinateur**.
Une fois le fichier poussé sur GitHub, le `.exe` est refait automatiquement
(onglet **Actions** > « Fabriquer le .exe »).

Les adresses des machines affichées par le superviseur sont en haut de
**`client/superviseur.py`** (`MACHINES`, `IP_SAUVEGARDE`, `IP_NUC`).
