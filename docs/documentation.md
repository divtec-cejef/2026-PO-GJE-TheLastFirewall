# The Last Firewall

## 1. Présentation du projet

**The Last Firewall** est un projet réalisé dans le cadre du projet 2026-PO-GJE.  
Le but du projet est de créer un jeu pédagogique autour de l'informatique, du réseau, de l'administration système et de la cybersécurité.

Le joueur est placé dans une situation où il doit résoudre différents problèmes informatiques à travers plusieurs mini-jeux.

Le projet ne concerne donc pas uniquement le développement du jeu. Il comprend également toute une partie infrastructure avec :

- la configuration réseau ;
- la configuration DNS ;
- la supervision avec Zabbix ;
- la virtualisation avec Proxmox ;
- les sauvegardes ;
- la gestion des droits NTFS ;
- une base de données ;
- un système de classement ;
- la communication entre plusieurs postes ;
- des vidéos utilisées lors des transitions entre les différentes parties du jeu.

L'objectif final est d'obtenir un jeu fonctionnel, stable et suffisamment simple à utiliser pour pouvoir être présenté à des visiteurs.

---

## 2. Objectifs

### 2.1. Objectif principal

L'objectif principal de **The Last Firewall** est de créer une expérience interactive permettant de découvrir différentes notions liées à l'informatique et à la cybersécurité.

Le joueur doit pouvoir progresser dans le scénario en réalisant différentes tâches.

### 2.2. Objectifs techniques

Le projet doit notamment permettre de :

- créer plusieurs mini-jeux ;
- mettre en place une infrastructure réseau fonctionnelle ;
- configurer un serveur DNS ;
- superviser l'infrastructure avec Zabbix ;
- mettre en place des sauvegardes avec Proxmox ;
- gérer des droits NTFS ;
- enregistrer les scores des joueurs ;
- afficher un classement ;
- permettre à plusieurs postes de communiquer entre eux ;
- utiliser des vidéos pour les transitions ;
- rendre le scénario compréhensible pour le joueur ;
- disposer d'une documentation permettant de reprendre le projet facilement.

---

# 3. Organisation du projet

Le projet est suivi avec **GitHub Projects** sous la forme d'un tableau Kanban.

Le tableau utilisé est :

**2026-PO-GJE-TheLastFirewall-Kanban**

Les différentes colonnes permettent de suivre l'avancement des tâches.

## 3.1. Backlog

Le Backlog contient les tâches qui ont été identifiées mais qui ne sont pas encore commencées.

Actuellement :

- Équilibrer la difficulté du jeu

Cette tâche consiste à vérifier que les différents mini-jeux ont une difficulté cohérente.

L'objectif est d'éviter qu'un mini-jeu soit beaucoup trop simple ou beaucoup trop difficile par rapport aux autres.

---

## 3.2. Sprint

Le Sprint contient les tâches actuellement sélectionnées pour être réalisées.

### Création d'une documentation du projet

Cette tâche correspond à la création de cette documentation.

Elle doit permettre de centraliser les informations importantes concernant :

- le fonctionnement du projet ;
- l'installation ;
- l'infrastructure ;
- les différents services ;
- les mini-jeux ;
- la maintenance ;
- les procédures de dépannage.

---

## 3.3. To Do

Les tâches présentes dans la colonne To Do sont :

- refaire le jeu du hacker ;
- définir le fonctionnement multi-postes ;
- enregistrer des vidéos pour la fin d'un mini-jeu et permettre en même temps le passage vers un autre poste côté visiteur.

Ces tâches sont prévues mais ne sont pas encore considérées comme terminées.

---

## 3.4. Doing

Les tâches actuellement en cours sont :

- installer et configurer Zabbix ;
- configurer la carte réseau et le serveur DNS ;
- User Story #1.

Ces tâches sont actuellement en développement ou en configuration.

---

## 3.5. Verify

Les tâches présentes dans Verify sont :

- mise en place d'un système de backup dans Proxmox ;
- choix de la base de données définitive ;
- mise en place d'une base de données pour le classement du meilleur score.

Une tâche placée dans Verify est considérée comme réalisée techniquement mais doit encore être vérifiée avant d'être déplacée dans Done.

---

## 3.6. Done

Les tâches terminées sont :

- création d'un Venv pour le projet `app.py` ;
- création de la maquette du scénario Firewall ;
- création du mini-jeu de gestion des droits NTFS.

---

# 4. Répartition du travail

Le projet est réalisé par plusieurs membres.

| Membre | Tâches principales |
|---|---|
| goncrod | Documentation, Zabbix, User Story |
| albionbrs | Jeu du hacker, backup Proxmox, base de données, classement, scénario Firewall |
| emerickos | Réseau/DNS, fonctionnement multi-postes, vidéos, Venv, mini-jeu NTFS |

Cette répartition peut évoluer pendant le développement du projet.

---

# 5. Architecture générale

Le projet est composé de plusieurs parties qui doivent communiquer entre elles.

Une représentation simplifiée de l'architecture est la suivante :

```text
                         ┌───────────────────┐
                         │     Visiteur      │
                         │   Poste joueur    │
                         └─────────┬─────────┘
                                   │
                                   │ Réseau
                                   ▼
                         ┌───────────────────┐
                         │ Réseau / DNS      │
                         └─────────┬─────────┘
                                   │
              ┌────────────────────┼────────────────────┐
              │                    │                    │
              ▼                    ▼                    ▼
       ┌──────────────┐     ┌──────────────┐     ┌──────────────┐
       │ Application  │     │ Base de      │     │ Services     │
       │ Python       │     │ données      │     │ système      │
       └──────┬───────┘     └──────────────┘     └──────┬───────┘
              │                                          │
              ▼                                          ▼
       ┌──────────────┐                           ┌──────────────┐
       │  Mini-jeux   │                           │   Zabbix     │
       └──────────────┘                           │ Supervision  │
                                                  └──────────────┘

                         Infrastructure virtuelle
                                   │
                                   ▼
                                Proxmox
                                   │
                                   ▼
                              Sauvegardes