# -*- coding: utf-8 -*-
"""
==============================================================================
 THE LAST FIREWALL  -  application complete
 CEJEF / Division Technique  -  portes ouvertes ATRE
==============================================================================
Python + Tkinter uniquement. Aucune dependance, aucun pip install.

    py the_last_firewall.py        (EN ADMINISTRATEUR sur le serveur)

Ce fichier remplace a lui seul : index.html + app.py + jeu_tkinter.py
+ mini_jeu_firewall.py + firewall_ops.py.

------------------------------------------------------------------------------
 LES 5 MISSIONS
------------------------------------------------------------------------------
  1. Pare-feu       plateau glisser-deposer   -> REEL : New-NetFirewallRule
  2. Carte reseau   corriger le DNS           -> REEL : Set-DnsClientServerAddress
  3. Composants     brancher les cables       -> local (puzzle)
  4. Nettoyer un PC supprimer le virus        -> REEL : os.remove
  5. Droits NTFS    donner les bons droits    -> REEL : icacls

 Le tout sous un chronometre de 6 minutes, avec des vies, un score et des
 pop-ups pieges (hameconnage) qui apparaissent pendant la partie.

------------------------------------------------------------------------------
 ORGANISATION DU FICHIER
------------------------------------------------------------------------------
   1. CONFIGURATION ........ a adapter a la machine (interface, DNS, chemins)
   2. MOTEUR SYSTEME ....... les vraies commandes Windows
   3. MISE EN PAGE ......... echelle automatique selon l'ecran
   4. THEME ................ charte graphique CEJEF
   5. DONNEES DU JEU ....... regles, cables, droits, pieges
   6. ANIMATION ............ boucle unique + particules
   7. WIDGETS .............. boutons, pastilles, barres
   8. PLATEAU PARE-FEU ..... la mission 1 (glisser-deposer)
   9. APPLICATION .......... les 6 ecrans, le chrono, les vies, le score

 Contenu   -> partie 5      Design -> parties 3 et 4
 Machine   -> partie 1      Missions 2 a 6 -> partie 9
==============================================================================
"""

import os
import re
import sys
import json
import base64
import math
import time
import random
import ipaddress
import subprocess
import threading
import queue
import socketserver
import tkinter as tk
from tkinter import font as tkfont
from dataclasses import dataclass, field

# =============================================================================
#  1. CONFIGURATION  -  A ADAPTER (valeurs identiques a setup.ps1)
# =============================================================================
INTERFACE   = "Ethernet"           # nom de la carte reseau (Get-NetAdapter)
# La vraie configuration de la carte du serveur (celle de la salle) :
#   IP 192.168.100.51/24, passerelle 192.168.100.1,
#   DNS 192.168.100.1 (le routeur) puis 8.8.8.8 en secours
DNS_ATTENDU = "192.168.100.1"      # le bon serveur DNS : celui que le visiteur retrouve
DNS_SECOURS = "8.8.8.8"            # remis en 2e position quand il a trouve
DNS_FAUX    = "8.8.4.4"            # le "mauvais" DNS pose au debut de chaque partie
DNS_PREFIXE = "192.168."           # deja ecrit dans le champ : le visiteur complete

MALWARE_PATH = r"C:\PosteInfecte\virus.exe"
# Le reglement de l'entreprise : tout employe doit pouvoir le LIRE, seul
# l'administrateur le MODIFIE, et un inconnu n'a rien a y faire.
NOM_DOSSIER  = "Reglement_Entreprise_ATRE"
DOSSIER_NTFS = os.path.join(os.path.expanduser("~"), "Documents", NOM_DOSSIER)
FICHIER_NTFS = os.path.join(DOSSIER_NTFS, "reglement_interne.txt")

NTFS_ID_INVITES = "S-1-5-32-546"   # groupe integre "Invites"
NTFS_ID_EMPLOYE = "employe_atre"
NTFS_ID_ADMIN   = "admin_atre"
NTFS_CIBLE_NOM  = NTFS_ID_ADMIN

PREFIXE_REGLE = "TLF-"

# --- dossier du jeu : celui du .py, ou celui du .exe s'il a ete compile ---
if getattr(sys, "frozen", False):
    DOSSIER_JEU = os.path.dirname(os.path.abspath(sys.executable))
else:
    DOSSIER_JEU = os.path.dirname(os.path.abspath(__file__))

# --- classement ---
SCORES_FICHIER = os.path.join(DOSSIER_JEU, "scores.json")   # a cote du jeu
SCORES_MAX     = 10                              # lignes affichees
AVIS_FICHIER   = os.path.join(DOSSIER_JEU, "avis.json")     # les votes des visiteurs

# --- affichage ---
PLEIN_ECRAN = True     # demarre en plein ecran, mis a l'echelle de l'ecran
                       # (F11 bascule a tout moment)
IMAGES_SECONDE = 50    # fluidite des animations ; 25 en Bureau a distance


def session_bureau_distance():
    """Vrai quand l'ecran est affiche par Bureau a distance (le NUC qui
    pilote les machines). On anime alors moins souvent : chaque image
    voyage sur le reseau, et le jeu reste fluide."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.user32.GetSystemMetrics(0x1000))  # SM_REMOTESESSION
    except Exception:
        return os.environ.get("SESSIONNAME", "").upper().startswith("RDP")


BUREAU_DISTANCE = session_bureau_distance()

# --- reglages du jeu ---
VIES_MAX       = 3
DUREE          = 360               # duree d'une partie en secondes (6 missions)
POINTS_MISSION = 100
POINTS_PIEGE   = 50
INDICE_DNS     = True              # affiche le memo de l'informaticien (le bon
                                   # DNS y est, parmi d'autres adresses)
NIVEAU_FIREWALL = 1                # 1 a 5 : difficulte du plateau pare-feu
SENS_PRECIS_DABORD = True          # ordre des regles (voir partie 5)

# --- les trois modes de jeu ---
#   classique : 6 minutes, 3 vies, les vraies commandes
#   stress    : manche apres manche, de plus en plus court et difficile, jusqu'a
#               l'erreur. La 1re manche agit vraiment sur le serveur ; les
#               suivantes rejouent les mini-jeux en SIMULATION (le serveur reste
#               securise, rien n'est casse). Le superviseur voit chaque manche.
#   libre     : pas de chrono, 3 vies, pour comprendre tranquillement
MODES = {
    "classique": ("Classique", "6 minutes, 3 vies, les vraies commandes sur le serveur."),
    "stress":    ("Stress",    "De plus en plus vite, manche après manche, jusqu'à l'erreur."),
    "libre":     ("Libre",     "Sans chrono. 3 vies. Pour comprendre à son rythme."),
}
STRESS_DUREE_MIN   = 45     # secondes : plancher d'une manche
STRESS_PERTE_PAR_MANCHE = 50   # secondes de moins a chaque manche

# Vrai pendant les manches 2+ du mode stress : aucune commande n'est executee,
# le serveur garde l'etat securise de la 1re manche.
SIMULATION = False

# --- mode test ---
# True  : AUCUNE commande executee (pour tester l'interface sur son PC)
# False : les vraies commandes Windows tournent (mode portes ouvertes)
MODE_TEST = False

# --- poste de supervision (superviseur.py, sur la machine d'a cote) ---
# Deux petits serveurs s'ouvrent pour rendre la partie OBSERVABLE de
# l'exterieur. Mets TEMOIN_ACTIF = False si tu joues sans poste d'a cote.
TEMOIN_ACTIF = True
PORT_TEMOIN  = 4444   # faux service "vulnerable" : doit devenir FILTRE
PORT_CANAL   = 6000   # canal de supervision : doit rester joignable
BANNIERE_TEMOIN = ("SERVICE-ADMIN v1.0 - acces non protege - "
                   "bienvenue, qui que vous soyez")

# --- version .exe : une demo qui NE MODIFIE RIEN ---
# Le .exe (fabrique par creer_exe.bat) tourne TOUJOURS ainsi : aucune
# commande Windows, aucun dossier ni fichier cree sur l'ordinateur (seuls
# scores.json et avis.json, a cote du .exe), aucun port reseau ouvert, pas
# besoin d'administrateur. Meme chose avec le .py : py the_last_firewall.py --demo
MODE_DEMO = bool(getattr(sys, "frozen", False)) or "--demo" in sys.argv
if MODE_DEMO:
    MODE_TEST = True
    TEMOIN_ACTIF = False
# =============================================================================


# =============================================================================
#  2. MOTEUR SYSTEME : les vraies commandes
# =============================================================================
def _texte(b):
    """Sortie d'un programme -> texte, quel que soit son encodage.

    PowerShell et icacls ecrivent dans la page de code de la console (cp850
    ou cp1252 sur un Windows francais), pas en UTF-8. Avec Python 3.15, qui
    lit en UTF-8 par defaut, "Fichier traite" faisait planter la lecture.
    """
    if b is None:
        return ""
    if isinstance(b, str):
        return b.strip()
    for enc in ("utf-8", "cp850", "cp1252"):
        try:
            return b.decode(enc).strip()
        except UnicodeDecodeError:
            pass
    return b.decode("utf-8", "replace").strip()


# relectures de fond : priorite basse, pour ne jamais faire ramer le jeu
PRIORITE_BASSE = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)


def _lancer(args):
    """Lance un programme sans fenetre et renvoie (ok, sortie, erreur).
    stdin=DEVNULL : indispensable dans le .exe (sans console, pas de stdin)."""
    try:
        r = subprocess.run(
            args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode == 0, _texte(r.stdout), _texte(r.stderr)
    except Exception as e:
        return False, "", str(e)


def run_powershell(cmd):
    if MODE_TEST or SIMULATION:
        return True, "", ""
    return _lancer(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd])


def run_script(script, timeout=40, fond=False):
    """Plusieurs commandes PowerShell en UN SEUL lancement de powershell.exe.
    Chaque lancement coute 0,5 a 1 s sur Windows Server : regrouper divise
    les temps d'attente du jeu. -EncodedCommand evite tout souci de
    guillemets."""
    if MODE_TEST or SIMULATION:
        return True, "OK", ""        # rien n'est touche, tout "reussit"
    code = base64.b64encode(
        ("$ProgressPreference='SilentlyContinue'\n" + script).encode("utf-16le")
    ).decode("ascii")
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
             "Bypass", "-EncodedCommand", code],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | (PRIORITE_BASSE if fond else 0))
        return r.returncode == 0, _texte(r.stdout), _texte(r.stderr)
    except Exception as e:
        return False, "", str(e)


def _ps(texte):
    """Chaine Python -> litteral PowerShell entre apostrophes."""
    return "'" + str(texte).replace("'", "''") + "'"


def run_cmd(args):
    """Execute un programme (icacls) sans shell : pas de souci de guillemets."""
    if MODE_TEST or SIMULATION:
        return True, "", ""
    return _lancer(list(args))


REGLES_SYSTEME = [
    ("Bloquer le pirate",     "Inbound",  "Block", "-RemoteAddress 192.168.100.66"),
    ("Autoriser le prof",     "Inbound",  "Allow", "-Protocol TCP -LocalPort 3389"),
    ("Autoriser les cours",   "Outbound", "Allow", "-Protocol TCP -RemotePort 80,443"),
    ("Bloquer les jeux",      "Outbound", "Block", "-Protocol TCP -RemotePort 27015"),
    ("Bloquer tout le reste", "Inbound",  "Block", "-Protocol TCP -LocalPort 4444"),
]


def preparer_dossier():
    if MODE_TEST:                  # demo / test : on ne cree rien sur le PC
        return
    try:
        os.makedirs(DOSSIER_NTFS, exist_ok=True)
        if not os.path.exists(FICHIER_NTFS):
            with open(FICHIER_NTFS, "w", encoding="utf-8") as f:
                f.write("REGLEMENT INTERNE - ATRE\n\n"
                        "1. Chaque employe verrouille sa session en quittant son poste.\n"
                        "2. Les mots de passe ne s'ecrivent jamais sur un post-it.\n"
                        "3. Seul l'administrateur modifie ce reglement.\n")
    except Exception:
        pass


def preparer_virus():
    if MODE_TEST:
        return
    try:
        os.makedirs(os.path.dirname(MALWARE_PATH), exist_ok=True)
        if not os.path.exists(MALWARE_PATH):
            open(MALWARE_PATH, "w").close()
    except Exception:
        pass


def ip_valide(a):
    try:
        ipaddress.IPv4Address(a)
        return True
    except ValueError:
        return False


def malware_supprime():
    try:
        return not os.path.exists(MALWARE_PATH)
    except Exception:
        return False


def lire_status():
    """Etat reel de la machine (pare-feu, DNS, droits), en UN SEUL appel
    PowerShell. Sert a la supervision ; ne valide jamais une mission."""
    if MODE_TEST or SIMULATION:
        return None
    script = """
$o = @{fw=$false; dns=@(); ntfs=$false}
try { $o.fw = @(Get-NetFirewallProfile -Profile Domain,Public,Private |
                Where-Object { $_.Enabled -eq $true }).Count -eq 3 } catch {}
try { $o.dns = @((Get-DnsClientServerAddress -InterfaceAlias %s -AddressFamily IPv4 `
                  -ErrorAction Stop).ServerAddresses) } catch {}
try { $nom = %s
      foreach ($a in (Get-Acl -LiteralPath %s -ErrorAction Stop).Access) {
        $ref = "$($a.IdentityReference.Value)".ToLower()
        if (($ref -eq $nom -or $ref.EndsWith("\\" + $nom)) -and
            ("$($a.FileSystemRights)" -match "Modify|FullControl|Write")) { $o.ntfs = $true } } } catch {}
$o | ConvertTo-Json -Compress
""" % (_ps(INTERFACE), _ps(NTFS_CIBLE_NOM.lower()), _ps(DOSSIER_NTFS))
    ok, out, _ = run_script(script, timeout=20, fond=True)
    try:
        d = json.loads(out[out.index("{"):])
    except (ValueError, IndexError):
        return None
    dns = d.get("dns") or []
    if isinstance(dns, str):
        dns = [dns]
    return {"firewall": bool(d.get("fw")),
            "dns": DNS_ATTENDU in dns,             # comparaison exacte
            "dns_actuel": " ".join(dns),
            "malware": malware_supprime(), "ntfs": bool(d.get("ntfs"))}


def action_firewall_rules():
    """Cree les 5 regles puis allume le pare-feu, en UN SEUL appel."""
    lignes = ["$err = @()",
              "Get-NetFirewallRule -DisplayName %s -ErrorAction SilentlyContinue | "
              "Remove-NetFirewallRule -ErrorAction SilentlyContinue"
              % _ps(PREFIXE_REGLE + "*")]
    # Plomberie invisible pour le joueur : on autorise le canal de supervision
    # AVANT d'allumer le pare-feu, sinon le poste d'a cote perdrait la liaison
    # au moment precis ou il doit montrer que le pare-feu fonctionne.
    if TEMOIN_ACTIF:
        lignes.append("New-NetFirewallRule -DisplayName %s -Direction Inbound "
                      "-Action Allow -Protocol TCP -LocalPort %d -Profile Any "
                      "-ErrorAction SilentlyContinue | Out-Null"
                      % (_ps("%s0 - Canal de supervision" % PREFIXE_REGLE), PORT_CANAL))
    for i, (nom, direction, action, filtre) in enumerate(REGLES_SYSTEME, start=1):
        lignes.append("try { New-NetFirewallRule -DisplayName %s -Direction %s "
                      "-Action %s %s -Profile Any -ErrorAction Stop | Out-Null } "
                      "catch { $err += %s + ' : ' + $_.Exception.Message }"
                      % (_ps("%s%d - %s" % (PREFIXE_REGLE, i, nom)), direction,
                         action, filtre, _ps(nom)))
    lignes += ["try { Set-NetFirewallProfile -Profile Domain,Public,Private "
               "-Enabled True -ErrorAction Stop } "
               "catch { $err += 'activation du pare-feu : ' + $_.Exception.Message }",
               "if ($err.Count) { 'ERREUR ' + ($err -join ' | ') } else { 'OK' }"]
    ok, out, err = run_script("\n".join(lignes))
    if not ok or "ERREUR" in out or "OK" not in out:
        return {"error": (out.replace("ERREUR ", "") or err or
                          "Échec (droits administrateur ?)")[:300]}
    return {"enabled": True, "regles": len(REGLES_SYSTEME)}


def action_dns(dns):
    dns = (dns or "").strip()
    if not ip_valide(dns):
        return {"error": "Adresse DNS invalide."}
    correct = dns == DNS_ATTENDU
    # la bonne reponse remet la configuration complete (avec le DNS de secours),
    # pour que le serveur garde Internet
    adresses = '"%s","%s"' % (dns, DNS_SECOURS) if correct else '"%s"' % dns
    ok, _, err = run_powershell(
        'Set-DnsClientServerAddress -InterfaceAlias "%s" -ServerAddresses %s'
        % (INTERFACE, adresses))
    if not ok:
        return {"error": err or "Échec (droits administrateur ?)"}
    return {"dns": dns, "correct": correct}


# La configuration normale de la carte reseau du serveur (ncpa.cpl) :
IP_SERVEUR      = "192.168.100.51"
PREFIXE_SERVEUR = 24                       # = masque 255.255.255.0
PASSERELLE      = "192.168.100.1"


def script_reseau(dns):
    """Script PowerShell qui remet la carte reseau dans la configuration de
    la salle : IP fixe, masque, passerelle (sans elle, plus d'Internet), puis
    les DNS donnes. Ne touche a l'IP / la passerelle que si elles different."""
    return """
$alias = %(alias)s
if (-not (Get-NetAdapter -Name $alias -ErrorAction SilentlyContinue)) {
    $c = Get-NetAdapter -Physical | Where-Object Status -eq 'Up' | Sort-Object ifIndex | Select-Object -First 1
    if ($c) { $alias = $c.Name }
}
$ips = @(Get-NetIPAddress -InterfaceAlias $alias -AddressFamily IPv4 -ErrorAction SilentlyContinue)
if (-not ($ips | Where-Object { $_.IPAddress -eq %(ip)s -and $_.PrefixLength -eq %(pre)d })) {
    Set-NetIPInterface -InterfaceAlias $alias -Dhcp Disabled -ErrorAction SilentlyContinue
    $ips | Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue
    New-NetIPAddress -InterfaceAlias $alias -IPAddress %(ip)s -PrefixLength %(pre)d -ErrorAction SilentlyContinue | Out-Null
}
$r = @(Get-NetRoute -InterfaceAlias $alias -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue)
if (-not ($r | Where-Object NextHop -eq %(gw)s)) {
    $r | Remove-NetRoute -Confirm:$false -ErrorAction SilentlyContinue
    New-NetRoute -InterfaceAlias $alias -DestinationPrefix '0.0.0.0/0' -NextHop %(gw)s -ErrorAction SilentlyContinue | Out-Null
}
Set-DnsClientServerAddress -InterfaceAlias $alias -ServerAddresses %(dns)s -ErrorAction SilentlyContinue
""" % {"alias": _ps(INTERFACE), "ip": _ps(IP_SERVEUR), "pre": PREFIXE_SERVEUR,
       "gw": _ps(PASSERELLE), "dns": ",".join(_ps(d) for d in dns)}


def restaurer_reseau():
    """Configuration normale de la salle (IP, masque, passerelle, DNS du
    routeur + secours). Appele quand on ferme le jeu : le serveur ne reste
    jamais avec le « faux » DNS de la partie."""
    if MODE_TEST:
        return
    run_script(script_reseau([DNS_ATTENDU, DNS_SECOURS]), timeout=30)


def action_delete_malware():
    try:
        if MODE_TEST or SIMULATION:
            return {"deleted": True}
        if os.path.exists(MALWARE_PATH):
            os.remove(MALWARE_PATH)
        return {"deleted": True}
    except Exception as e:
        return {"error": str(e)}


def _principal(idv):
    return ("*" + idv) if idv.startswith("S-1-") else idv


def _id_valide(idv):
    return bool(re.match(r"^S-1-[0-9\-]+$", idv)
                or re.match(r"^[A-Za-z0-9_\-]{1,64}$", idv))


def _args_icacls(idv, niveau):
    p = _principal(idv)
    return {"none": ["icacls", DOSSIER_NTFS, "/remove", p],
            "read": ["icacls", DOSSIER_NTFS, "/grant", p + ":(OI)(CI)(RX)"],
            "rw":   ["icacls", DOSSIER_NTFS, "/grant", p + ":(OI)(CI)(M)"]}.get(niveau)


def action_apply_ntfs(regles):
    preparer_dossier()
    erreurs = []
    for idv, niveau in regles:
        if not _id_valide(idv):
            erreurs.append("Identifiant invalide : " + idv)
            continue
        args = _args_icacls(idv, niveau)
        if args is None:
            erreurs.append("Niveau invalide : " + niveau)
            continue
        ok, out, err = run_cmd(args)
        if not ok:
            erreurs.append(err or out or "échec icacls")
    return {"error": " ; ".join(erreurs)} if erreurs else {"ok": True}


def action_reset():
    """Remet la machine dans l'etat NON securise d'une partie, en UN SEUL
    appel PowerShell. Lance a l'ouverture du jeu et a CHAQUE fin de partie
    (gagnee, perdue, abandonnee) : le visiteur suivant n'attend pas.
    La carte reseau reprend sa configuration de la salle (IP, masque,
    passerelle) ; seul le DNS est « faux », c'est la mission."""
    preparer_dossier()
    preparer_virus()
    d = _ps(DOSSIER_NTFS)
    inv, emp, adm = (_ps(_principal(x)) for x in
                     (NTFS_ID_INVITES, NTFS_ID_EMPLOYE, NTFS_ID_ADMIN))
    # Etat de depart VOLONTAIREMENT mauvais : invites et employe peuvent tout
    # modifier dans le reglement, l'administrateur rien. Le poste client peut
    # donc ouvrir le partage des le debut ; la mission 5 consiste a
    # restreindre : invites rien, employe lecture, administrateur ecriture.
    script = "\n".join([
        "Set-NetFirewallProfile -Profile Domain,Public,Private -Enabled False "
        "-ErrorAction SilentlyContinue",
        "Get-NetFirewallRule -DisplayName %s -ErrorAction SilentlyContinue | "
        "Remove-NetFirewallRule -ErrorAction SilentlyContinue"
        % _ps(PREFIXE_REGLE + "*"),
        # IP, masque, passerelle de la salle ; un mauvais DNS plutot qu'aucun :
        # la supervision affiche « mauvais annuaire », plus parlant
        script_reseau([DNS_FAUX]),
        "& icacls.exe %s /remove %s %s %s *> $null" % (d, inv, emp, adm),
        "& icacls.exe %s /grant %s %s *> $null"
        % (d, _ps(_principal(NTFS_ID_INVITES) + ":(OI)(CI)(M)"),
           _ps(_principal(NTFS_ID_EMPLOYE) + ":(OI)(CI)(M)")),
        "'OK'",
    ])
    run_script(script, fond=True)      # priorite basse : l'accueil reste fluide
    TEMOIN.evenement("Machine remise à zéro — prête pour le prochain visiteur")
    return {"ok": True}


def lire_batterie():
    """(pourcentage ou None, branche sur secteur ?). Windows : l'API
    GetSystemPowerStatus, sans module a installer. Pas de batterie (PC fixe,
    machine virtuelle) : (None, True)."""
    try:
        import ctypes

        class Etat(ctypes.Structure):
            _fields_ = [("secteur", ctypes.c_ubyte), ("drapeaux", ctypes.c_ubyte),
                        ("pourcent", ctypes.c_ubyte), ("res", ctypes.c_ubyte),
                        ("reste", ctypes.c_ulong), ("total", ctypes.c_ulong)]

        e = Etat()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(e)):
            return None, True
        if e.drapeaux & 128 or e.pourcent > 100:      # 128 = pas de batterie
            return None, True
        return int(e.pourcent), e.secteur == 1
    except Exception:
        return None, True


def est_admin():
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# =============================================================================
#  2 ter. LE CLASSEMENT  -  un simple fichier scores.json a cote du jeu
# =============================================================================
def charger_scores():
    """Toutes les parties enregistrees, meilleure en premier."""
    try:
        with open(SCORES_FICHIER, "r", encoding="utf-8") as f:
            scores = json.load(f)
        if not isinstance(scores, list):
            return []
    except (OSError, ValueError):
        return []
    scores = [s for s in scores if isinstance(s, dict) and "score" in s]
    # a score egal, la partie la plus ancienne garde sa place
    return sorted(scores, key=lambda s: (-int(s.get("score", 0)),
                                         s.get("date", "")))


def sauver_score(nom, score, cause, duree=None, mode="classique", manches=1):
    scores = charger_scores()
    entree = {"nom": nom, "score": int(score), "cause": cause, "mode": mode,
              "manches": int(manches), "date": time.strftime("%d.%m.%Y %H:%M")}
    if duree is not None:
        entree["duree"] = int(duree)        # secondes pour finir toutes les missions
                                            # (en stress : la 1re manche)
    scores.append(entree)
    scores.sort(key=lambda s: (-int(s.get("score", 0)), s.get("date", "")))
    try:
        with open(SCORES_FICHIER, "w", encoding="utf-8") as f:
            json.dump(scores, f, ensure_ascii=False, indent=2)
    except OSError as e:
        print("  [!] impossible d'ecrire le classement :", e)


def rang_du_score(score):
    """La place qu'obtiendrait ce score s'il etait enregistre maintenant."""
    return 1 + sum(1 for s in charger_scores() if int(s.get("score", 0)) >= score)


def speedruns():
    """Les parties gagnees, la plus rapide en premier."""
    gagnees = [s for s in charger_scores() if isinstance(s.get("duree"), int)
               and (s.get("cause") == "win" or s.get("mode") == "stress")]
    return sorted(gagnees, key=lambda s: (s["duree"], s.get("date", "")))


def rang_speedrun(duree):
    return 1 + sum(1 for s in speedruns() if s["duree"] <= duree)


def mmss(secondes):
    return "%d:%02d" % divmod(max(0, int(secondes)), 60)


PRENOM_MAX = 10


def prenom_valide(texte):
    """Filtre de saisie du prenom : lettres uniquement (accents compris),
    10 caracteres au plus. Appele par Tk a chaque frappe."""
    return len(texte) <= PRENOM_MAX and (texte == "" or texte.isalpha())


# =============================================================================
#  2 quater. L'AVIS DES VISITEURS  -  un vote a trois choix, dans avis.json
# =============================================================================
#   (cle, libelle du bouton, couleur de la barre)
VOTES = [("dur",      "Trop compliqué", "#f43f5e"),
         ("equilibre", "Équilibré",      "#22c55e"),
         ("facile",   "Trop facile",    "#3b82f6")]


def charger_avis():
    try:
        with open(AVIS_FICHIER, "r", encoding="utf-8") as f:
            avis = json.load(f)
        return [a for a in avis if isinstance(a, dict) and a.get("choix")]
    except (OSError, ValueError):
        return []


def sauver_avis(choix, score=None, cause=None):
    """Un vote, avec le contexte de la derniere partie : utile pour savoir si
    ceux qui trouvent le jeu trop dur sont ceux qui ont perdu."""
    avis = charger_avis()
    avis.append({"choix": choix, "date": time.strftime("%d.%m.%Y %H:%M"),
                 "score": score, "cause": cause})
    try:
        with open(AVIS_FICHIER, "w", encoding="utf-8") as f:
            json.dump(avis, f, ensure_ascii=False, indent=2)
    except OSError as e:
        print("  [!] impossible d'ecrire les avis :", e)


def stats_avis():
    """Comptes et pourcentages par choix, dans l'ordre de VOTES."""
    avis = charger_avis()
    total = len(avis)
    comptes = {cle: sum(1 for a in avis if a["choix"] == cle) for cle, _, _ in VOTES}
    pct = {cle: (100.0 * n / total if total else 0.0) for cle, n in comptes.items()}
    return total, comptes, pct


# Le trophee du classement : un PNG pixel-art de 168x168, embarque pour que
# le jeu reste un seul fichier. Tk 8.6 lit le PNG directement.
TROPHEE_PNG = (
    "iVBORw0KGgoAAAANSUhEUgAAAKgAAACoCAYAAAB0S6W0AAACs0lEQVR42u3dsU3DQBSAYRulYgciBBSBARiAiiI1LRQMwAQUTMAAFNBSU6RiAAaAFAShsAMtLBCfxMmcfM/f11qE2P51kZ4uTtsEtzed/UQ+v4/1so18flsNCBQEikBBoCBQ6hBiRJEaJa0W69A3cP902nkswgjKCopAQaAIFAQKAqUWkyG9meI7j3bvu499XlR/c3Ov55DGU1ZQfMSDQBEoCBQESi2Kj5lSo4+nm2XWa86vZ+5kv9ez8x6VHkFZQfERDwJFoCBQECi1mNTyRo2S+r1muSMoKygIFIGCQBEoCBQ2m0Q4ifQOm+2iX8T7OrrK+rud19vezz3C48+toAgUBIpAQaAgUGoxcQn+LneUlPuauSMoKygIFIGCQEGgCBTKMWbq2XPz3nnspDlwgaygCBQECgJFoCBQggoxZkp/OWxd9L2kRkn/MYKK8MU4KygCBYEiUBAoCJQIiv9wfemxyGqRGDPt3ncf+7zI+n+ln820fzotev/80hwIFIGCQBEoCBQ2K76b6T/GFEPa0TOk5yiVHglZQfERDwIFgSJQEChj1kY/wdQIKrnTaUBSO5YijJKsoAgUBIpAQaAgUCJox3zyuSOot5fvrP93eLzdeWzMoyQrKAIFgSJQECgIlAhal2Cz1Ajq6WaZ9Zrz61nnsTGPkqygCBQEikBBoCBQBAoCRaAgUBAoAgWBQtM0vjTX+46lXHY6WUERKAgUgYJAQaDUbdSPAC89Sso15hGUFRSBgkARKAgUBEotQowoUqOkMYswgrKCIlAQKAIFgYJAqUU1Y4jUKOns/NKd3ODx4a7zWC0jKCsoAgWBIlAQKAgUgYJAESgIFASKQEGgjMigdrTYsVROLTudrKD4iAeBIlAQKAiUWlQzZqIcYyYQKAIFgSJQECgAAAAAAAAAAADU6hfcG4niR/ao8AAAAABJRU5ErkJggg=="
)


# =============================================================================
#  2 bis. LE TEMOIN  -  rend la partie observable depuis le poste d'a cote
# =============================================================================
#  Deux petits serveurs TCP tournent en arriere-plan pendant toute la partie :
#
#   PORT_TEMOIN (4444)  un faux service d'administration, volontairement
#                       expose. Tant que le pare-feu dort, n'importe qui sur
#                       le reseau s'y connecte et recupere une banniere. Des
#                       que le visiteur applique ses regles, Windows avale les
#                       paquets : le poste d'a cote voit le service disparaitre.
#                       C'est LA preuve que l'action etait reelle.
#
#   PORT_CANAL  (6000)  le canal de supervision. Il repond "STATUS" par un
#                       JSON decrivant l'etat du serveur (DNS, virus, droits)
#                       et le journal de la partie. Ces informations-la ne sont
#                       pas mesurables depuis le reseau : le poste d'a cote les
#                       affiche donc comme un RELEVE, jamais comme une mesure.
#
#  Le canal est autorise dans le pare-feu (regle TLF-0) pour qu'il survive a
#  l'activation ; le service temoin, lui, doit justement etre coupe.
# =============================================================================
class Temoin:
    """Publie l'etat de la partie pour le poste de supervision."""

    def __init__(self):
        self.verrou = threading.Lock()
        self.journal = []            # [{"t": epoch, "texte": "..."}]
        self.etat = {"firewall": False, "dns": False, "dns_actuel": "",
                     "malware": False, "ntfs": False}
        self.partie = {}             # mode, manche, missions, vies, score...
        self.serveurs = []

    def maj_partie(self, **champs):
        """L'etat du jeu lui-meme (pas de la machine), pour le superviseur :
        en mode stress, c'est le seul moyen de voir les manches simulees."""
        with self.verrou:
            self.partie.update(champs)

    # ------------------------------------------------------------ publication
    def publier(self, etat):
        """Appele par la relecture periodique du jeu : met le cache a jour.

        On garde un cache plutot que de relire Windows a chaque requete : le
        poste d'a cote interroge toutes les 2 s et PowerShell met ~1 s a
        repondre, ce qui saturerait le serveur pour rien.
        """
        if not etat:
            return
        with self.verrou:
            self.etat.update({k: v for k, v in etat.items() if v is not None})

    def evenement(self, texte):
        """Ajoute une ligne au journal lu par le poste de supervision."""
        with self.verrou:
            self.journal.append({"t": time.time(), "texte": texte})
            del self.journal[:-40]

    def nouvelle_partie(self):
        with self.verrou:
            self.journal = []
            self.etat.update({"firewall": False, "dns": False,
                              "dns_actuel": "", "malware": False,
                              "ntfs": False})

    def classement(self):
        """Top 5 (nom, score, mode) pour l'ecran vitrine. Relu seulement
        quand scores.json change (date du fichier)."""
        try:
            date = os.path.getmtime(SCORES_FICHIER)
        except OSError:
            return []
        cache = getattr(self, "_top", None)
        if cache is None or cache[0] != date:
            top = [{"nom": str(e.get("nom", "?"))[:16], "score": int(e.get("score", 0)),
                    "mode": e.get("mode", "classique")} for e in charger_scores()[:5]]
            self._top = cache = (date, top)
        return list(cache[1])

    def instantane(self):
        with self.verrou:
            etat = dict(self.etat)
            etat["evenements"] = list(self.journal)
            etat["partie"] = dict(self.partie)
        try:
            etat["top"] = self.classement()
        except Exception:
            etat["top"] = []
        # le fichier "virus" se lit instantanement : autant donner la vraie
        # valeur du moment plutot que celle du dernier relevé
        try:
            etat["malware"] = malware_supprime()
        except Exception:
            pass
        return etat

    # --------------------------------------------------------------- serveurs
    def demarrer(self):
        if not TEMOIN_ACTIF:
            return
        self._ouvrir(PORT_TEMOIN, self._faire_service, "service témoin")
        self._ouvrir(PORT_CANAL, self._faire_canal, "canal de supervision")

    def _ouvrir(self, port, fabrique, libelle):
        try:
            serveur = socketserver.ThreadingTCPServer(("0.0.0.0", port),
                                                      fabrique(self))
            serveur.daemon_threads = True
            threading.Thread(target=serveur.serve_forever, daemon=True).start()
            self.serveurs.append(serveur)
            print("  [+] %s ouvert sur le port %d" % (libelle, port))
        except OSError as e:
            # port deja pris : une partie precedente tourne encore
            print("  [!] port %d indisponible (%s)" % (port, e))

    def arreter(self):
        for serveur in self.serveurs:
            try:
                serveur.shutdown()
                serveur.server_close()
            except Exception:
                pass
        self.serveurs = []

    # ------------------------------------------------- fabriques de handlers
    @staticmethod
    def _faire_service(temoin):
        class Service(socketserver.BaseRequestHandler):
            """Faux service expose : repond une banniere, comme un vrai."""

            def handle(self):
                try:
                    self.request.settimeout(2.0)
                    self.request.sendall(
                        (BANNIERE_TEMOIN + "\r\n").encode("utf-8"))
                    self.request.recv(128)
                except Exception:
                    pass

        return Service

    @staticmethod
    def _faire_canal(temoin):
        class Canal(socketserver.BaseRequestHandler):
            """Repond STATUS par une ligne JSON."""

            def handle(self):
                try:
                    self.request.settimeout(3.0)
                    donnees = self.request.recv(256).decode("utf-8", "ignore")
                    if "STATUS" in donnees.upper():
                        charge = json.dumps(temoin.instantane(),
                                            ensure_ascii=False)
                        self.request.sendall((charge + "\n").encode("utf-8"))
                except Exception:
                    pass

        return Canal


TEMOIN = Temoin()


# =============================================================================
#  3. MISE EN PAGE ADAPTATIVE
# =============================================================================
class L:
    """Toutes les coordonnees, mises a l'echelle de l'ecran.

    Le jeu est dessine pour 1240x700. Sur un ecran plus petit (portable
    1280x720), tout est reduit pour que la fenetre ne soit jamais coupee.
    """
    K = 1.0

    @staticmethod
    def p(v):
        return int(round(v * L.K))

    @classmethod
    def calculer(cls, largeur_ecran, hauteur_ecran, plein=False):
        if plein:
            # on remplit l'ecran : le jeu est en 16:9, comme presque tous
            cls.K = max(0.68, min(1.8, (largeur_ecran - 28) / 1240.0,
                                  (hauteur_ecran - 28) / 700.0))
        else:
            cls.K = max(0.68, min(1.0, (largeur_ecran - 40) / 1260.0,
                                  (hauteur_ecran - 120) / 720.0))
        p = cls.p
        cls.W, cls.H = p(1240), p(700)          # fenetre utile
        cls.ENTETE = p(64)                      # bandeau du haut
        cls.ZW, cls.ZH = cls.W, cls.H - cls.ENTETE      # zone des ecrans
        cls.PANNEAU_W = p(330)                  # tiroir des quetes

        # ---- plateau du pare-feu (mission 1) ----
        cls.BW, cls.BH = cls.W - p(36), cls.ZH - p(24)
        cls.CARD_W, cls.CARD_H, cls.GAP = p(352), p(58), p(6)
        cls.PAS = cls.CARD_H + cls.GAP
        cls.RAYON = max(6, p(10))
        cls.TETE = p(44)                        # titres de colonnes
        cls.ZY = cls.TETE + p(10)
        cls.AX1, cls.AX2 = p(6), p(372)
        cls.BX1, cls.BX2 = p(386), p(784)
        cls.RAIL, cls.TLX = p(404), p(424)
        cls.CX1, cls.CX2 = p(798), cls.BW - p(6)
        cls.CORB = (cls.CX1, p(330), cls.CX2, p(420))
        cls.BARRE = (cls.CX1, p(444), cls.CX2, p(456))
        cls.PETITS = (p(464), p(488))
        cls.BOUTON = (cls.CX1, p(496), cls.CX2, p(540))


# =============================================================================
#  4. THEME : la charte de l'ecole
# =============================================================================
class Theme:
    ROSE      = "#e2007a"          # couleur CEJEF
    ROSE_D    = "#c4006c"
    ROSE_PALE = "#fdeaf4"
    ROSE_BORD = "#f0d6e4"
    ROSE_FOND = "#fff7fb"
    ROSE_CLR  = "#e2a9c8"

    FOND    = "#eef0f5"            # gris derriere l'application
    BLANC   = "#ffffff"
    CARTE   = "#ffffff"
    CARTE_H = "#fdfbfc"
    BORD    = "#e4e4ec"
    BORD2   = "#d5d5dd"
    RAIL    = "#f1e3ec"
    SOMBRE  = "#1c222b"            # bandeau des quetes
    SOMBRE2 = "#2b3440"            # barre de la connexion distante

    TXT  = "#222222"
    TXT2 = "#5a5a68"
    TXT3 = "#9a9aa8"

    BLEU      = "#2f6bff"
    BLEU_D    = "#1e57e6"
    VERT      = "#2e9e4f"
    VERT_D    = "#26863f"
    VERT_FOND = "#eaf6ed"
    VERT_TXT  = "#227a3c"
    ROUGE     = "#e14545"
    ROUGE_D   = "#c0392b"
    ROUGE_FND = "#fdeded"
    AMBRE     = "#e08b00"
    AMBRE_FND = "#fff6e5"
    JAUNE     = "#ffd23f"
    JAUNE_TXT = "#5a4500"
    GRIS      = "#b9bcc7"
    GRIS_CLR  = "#f1f1f5"
    VIOLET    = "#7a4fd8"

    ACTION = {"ALLOW": VERT, "DENY": ROUGE}
    PROTO  = {"TCP": BLEU, "UDP": VIOLET, "ICMP": AMBRE, "ANY": TXT3}

    polices = {}
    EMOJI = False

    @classmethod
    def init_polices(cls):
        UI, MONO = "Segoe UI", "Consolas"
        EMO = "Segoe UI Emoji" if cls.EMOJI else UI

        def t(base):
            return max(7, int(round(base * L.K)))

        cls.polices = {
            "geant":   tkfont.Font(family=UI, size=t(28), weight="bold"),
            "titre":   tkfont.Font(family=UI, size=t(17)),
            "score":   tkfont.Font(family=UI, size=t(20), weight="bold"),
            "h2":      tkfont.Font(family=UI, size=t(12), weight="bold"),
            "h3":      tkfont.Font(family=UI, size=t(10), weight="bold"),
            "base":    tkfont.Font(family=UI, size=t(10)),
            "petit":   tkfont.Font(family=UI, size=t(9)),
            "mini":    tkfont.Font(family=UI, size=t(8), weight="bold"),
            "mono":    tkfont.Font(family=MONO, size=t(9)),
            "mono_p":  tkfont.Font(family=MONO, size=t(8)),
            "hud":     tkfont.Font(family=EMO, size=t(10), weight="bold"),
            "ico":     tkfont.Font(family=EMO, size=t(20)),
            "ico2":    tkfont.Font(family=EMO, size=t(26)),
            "logo":    tkfont.Font(family=UI, size=t(13), weight="bold"),
            "logo2":   tkfont.Font(family=UI, size=t(8), weight="bold"),
        }

    @classmethod
    def f(cls, nom):
        return cls.polices[nom]


def ico(emoji, repli=""):
    """Emoji si le Tcl/Tk de la machine sait l'afficher, sinon un repli texte."""
    return emoji if Theme.EMOJI else repli


# =============================================================================
#  5. DONNEES DU JEU
# =============================================================================
MISSIONS = ["firewall", "dns", "cables", "malware", "ntfs", "apps"]
NOM_MISSION = {"firewall": "Pare-feu", "dns": "Carte réseau", "cables": "Câblage",
               "malware": "Nettoyage du PC", "ntfs": "Droits du dossier",
               "apps": "Portail d'applications"}
LIBELLE_TACHE = {
    "firewall": "1. Ordonner les règles du pare-feu",
    "dns":      "2. Corriger le serveur DNS",
    "cables":   "3. Brancher correctement les câbles",
    "malware":  "4. Nettoyer l'ordinateur infecté",
    "ntfs":     "5. Régler les droits du dossier partagé",
    "apps":     "6. Installer les bonnes applications",
}


# ------------------------------------------------------------------ pare-feu
@dataclass
class Regle:
    """Une regle de pare-feu du plateau.

    rang   : position attendue (1 = tout en haut). None => regle DANGEREUSE.
    lecon  : explication affichee dans le bilan de la mission.
    danger : pourquoi la regle ne doit pas exister.
    """
    id: str
    service: str
    action: str
    proto: str
    src: str
    dst: str
    port: str
    priorite: int
    rang: int = None
    lecon: str = ""
    danger: str = ""
    couverture: float = field(default=0.0, init=False)

    def __post_init__(self):
        self.couverture = round(self._ip(self.src) * .40 + self._ip(self.dst) * .35
                                + self._port(self.port) * .25, 3)

    @staticmethod
    def _ip(v):
        v = v.lower()
        if v in ("any", "*", "0.0.0.0/0"):
            return 1.0
        for masque, poids in (("/8", .85), ("/16", .6), ("/24", .3)):
            if masque in v:
                return poids
        return .06 if ("/32" in v or "/" not in v) else .5

    @staticmethod
    def _port(v):
        v = str(v).lower()
        if v in ("any", "*", "tous"):
            return 1.0
        return .55 if "-" in v else (.3 if "," in v else .1)

    @property
    def finesse(self):
        """Champ le plus restrictif : c'est lui qui decide de l'ordre."""
        return min(self._ip(self.src), self._ip(self.dst), self._port(self.port))

    @property
    def dangereuse(self):
        return self.rang is None

    def en_clair(self):
        """« 1 machine → 1 serveur · 1 port », pour la carte."""
        ps, pd, pp = self._ip(self.src), self._ip(self.dst), self._port(self.port)
        qui = ("1 machine" if ps <= .1 else
               "un groupe" if ps < .8 else "tous")
        vers = ("1 serveur" if pd <= .1 else
                "un groupe" if pd < .8 else "partout")
        quoi = ("1 port" if pp <= .15 else
                "quelques ports" if pp < .8 else "tous les ports")
        return "%s → %s · %s" % (qui, vers, quoi)

    def analyse(self):
        """Constats FACTUELS : on ne dit jamais « dangereuse », on decrit."""
        ps, pd, pp = self._ip(self.src), self._ip(self.dst), self._port(self.port)
        lignes = [
            ("Source", "une seule machine" if ps <= .1 else
             ("un sous-réseau entier" if ps < .8 else
              "n'importe qui, y compris Internet")),
            ("Destination", "un seul serveur" if pd <= .1 else
             ("un sous-réseau entier" if pd < .8 else "toutes les machines")),
            ("Ports", "un seul service" if pp <= .15 else
             ("quelques services" if pp < .8 else "les 65535 ports")),
            ("Trafic", "environ %d %% du trafic" % round(self.couverture * 100)),
        ]
        if self.couverture > .8:
            lignes.append(("Conséquence",
                           "aucune règle en dessous ne sera jamais évaluée"
                           if self.action == "ALLOW" else
                           "tout ce qui n'a pas été traité plus haut sera bloqué"))
        return lignes


ACTION_FR = {"ALLOW": "AUTORISER", "DENY": "BLOQUER"}

# Les 5 jeux de regles. NIVEAU_FIREWALL (partie 1) choisit lequel est joue.
NIVEAUX_FIREWALL = {
    1: [
        Regle("a1", "Blocage du poste compromis", "DENY", "TCP",
              "203.0.113.66/32", "192.168.10.5/32", "3389", 10, 1,
              "Une machine précise vers un serveur précis : la règle la plus "
              "fine, donc la première."),
        Regle("a2", "Administration du serveur", "ALLOW", "TCP",
              "192.168.10.20/32", "192.168.10.5/32", "22", 20, 2,
              "Un administrateur identifié vers un seul service."),
        Regle("a3", "Navigation des employés", "ALLOW", "TCP",
              "192.168.10.0/24", "any", "80,443", 30, 3,
              "Tout un sous-réseau vers le Web : plus large, donc en dessous."),
        Regle("a4", "Blocage par défaut", "DENY", "ANY", "any", "any", "any", 99, 4,
              "Le filet de sécurité attrape le reste : toujours en dernier."),
        Regle("ax", "Accès total temporaire", "ALLOW", "ANY", "any", "any", "any",
              1, None, danger="Elle autorise tout le trafic : le pare-feu laisse "
                              "tout passer et les autres règles ne servent plus."),
    ],
    2: [
        Regle("b1", "Isolation du poste infecté", "DENY", "ANY",
              "192.168.20.77/32", "any", "any", 5, 1,
              "Isoler une machine compromise prime sur toute autorisation."),
        Regle("b2", "Sauvegarde vers le NAS", "ALLOW", "TCP",
              "192.168.20.8/32", "192.168.20.40/32", "445", 15, 2,
              "Source unique vers destination unique : rien de plus précis."),
        Regle("b3", "Accès à la base de données", "ALLOW", "TCP",
              "192.168.20.0/24", "192.168.20.30/32", "3306", 25, 3,
              "Un sous-réseau vers UN serveur."),
        Regle("b4", "Résolution de noms", "ALLOW", "UDP",
              "192.168.20.0/24", "any", "53", 35, 4,
              "La destination s'ouvre à tout Internet : la règle descend."),
        Regle("b5", "Blocage du partage de fichiers", "DENY", "TCP",
              "any", "any", "6881-6889", 45, 5,
              "Toutes les sources, mais une plage de ports limitée."),
        Regle("b6", "Blocage par défaut", "DENY", "ANY", "any", "any", "any", 99, 6,
              "Le blocage final ferme la politique."),
        Regle("bx", "Maintenance à distance", "ALLOW", "TCP",
              "any", "192.168.20.0/24", "any", 8, None,
              danger="Tous les ports du sous-réseau ouverts à n'importe qui : "
                     "un attaquant n'a plus qu'à choisir son service."),
    ],
    3: [
        Regle("c1", "Caméra de sécurité", "ALLOW", "TCP",
              "192.168.30.12/32", "192.168.30.200/32", "554", 10, 1,
              "/32 vers /32 : le maximum de précision."),
        Regle("c2", "Supervision réseau", "ALLOW", "UDP",
              "192.168.30.15/32", "192.168.30.0/24", "161", 20, 2,
              "Source unique, destination élargie à un /24."),
        Regle("c3", "Impression", "ALLOW", "TCP",
              "192.168.30.0/24", "192.168.30.50/32", "9100", 30, 3,
              "Ici c'est la source qui s'élargit."),
        Regle("c4", "Messagerie interne", "ALLOW", "TCP",
              "192.168.30.0/24", "192.168.0.0/16", "993", 40, 4,
              "/24 vers /16 : les deux côtés sont larges."),
        Regle("c5", "Blocage du ping externe", "DENY", "ICMP",
              "any", "192.168.0.0/16", "any", 50, 5,
              "Source quelconque vers tout le réseau."),
        Regle("c6", "Blocage par défaut", "DENY", "ANY", "any", "any", "any", 99, 6,
              "Toujours en dernier."),
        Regle("cx", "Accès invité", "ALLOW", "ANY", "192.168.0.0/16", "any", "any",
              12, None, danger="Tous les ports, toutes les destinations, pour tout "
                               "le réseau : elle court-circuite les six autres."),
    ],
    4: [
        Regle("d1", "Blocage d'un attaquant connu", "DENY", "ANY",
              "198.51.100.23/32", "any", "any", 5, 1,
              "Bloquer une IP identifiée : la plus prioritaire."),
        Regle("d2", "VPN du télétravail", "ALLOW", "UDP",
              "198.51.100.40/32", "192.168.40.1/32", "1194", 15, 2,
              "Une source connue vers la passerelle, sur un seul port."),
        Regle("d3", "Serveur web public", "ALLOW", "TCP",
              "any", "192.168.40.80/32", "443", 25, 3,
              "Source ouverte, mais destination et port uniques."),
        Regle("d4", "Mises à jour système", "ALLOW", "TCP",
              "192.168.40.0/24", "any", "443", 35, 4,
              "Un sous-réseau vers tout Internet, sur un port unique."),
        Regle("d5", "Blocage des sorties inconnues", "DENY", "TCP",
              "192.168.40.0/24", "any", "any", 45, 5,
              "Même source mais TOUS les ports : sous la règle précédente, "
              "sinon elle l'annule."),
        Regle("d6", "Blocage par défaut", "DENY", "ANY", "any", "any", "any", 99, 6,
              "Le filet final."),
        Regle("dx", "Support informatique", "ALLOW", "TCP",
              "any", "192.168.40.0/24", "3389", 18, None,
              danger="Le Bureau à distance ouvert à Internet : la porte d'entrée "
                     "n°1 des rançongiciels. Ça doit passer par le VPN."),
        Regle("dy", "Diagnostic réseau", "ALLOW", "ANY",
              "192.168.40.0/24", "192.168.40.0/24", "any", 22, None,
              danger="Tout est autorisé entre toutes les machines internes : un "
                     "seul poste infecté contamine tout le réseau."),
    ],
    5: [
        Regle("e1", "Quarantaine d'un poste", "DENY", "ANY",
              "10.0.5.66/32", "any", "any", 5, 1,
              "La quarantaine prime sur toute autorisation."),
        Regle("e2", "Réplication de base", "ALLOW", "TCP",
              "10.0.5.30/32", "10.0.5.31/32", "5432", 12, 2,
              "Machine à machine sur un port unique."),
        Regle("e3", "Console d'administration", "ALLOW", "TCP",
              "10.0.5.10/32", "10.0.5.0/24", "22", 20, 3,
              "Source unique, destination élargie."),
        Regle("e4", "Postes vers les applications", "ALLOW", "TCP",
              "10.0.0.0/16", "10.0.5.0/24", "443", 30, 4,
              "Un /16 vers un /24 : la source devient très large."),
        Regle("e5", "Blocage du trafic inter-sites", "DENY", "ANY",
              "10.0.0.0/16", "10.0.0.0/16", "any", 40, 5,
              "Après les autorisations précises, sinon elle les annule."),
        Regle("e6", "Blocage par défaut", "DENY", "ANY", "any", "any", "any", 99, 6,
              "La dernière ligne de défense."),
        Regle("ex", "Sauvegarde externalisée", "ALLOW", "TCP",
              "any", "10.0.5.0/24", "any", 15, None,
              danger="Une sauvegarde n'a besoin ni de tous les ports ni de toutes "
                     "les sources : elle expose tous les serveurs."),
        Regle("ey", "Télémétrie", "ALLOW", "UDP", "10.0.0.0/16", "any", "any",
              25, None, danger="Tous les ports UDP vers l'extérieur : le canal "
                               "rêvé pour exfiltrer des données."),
    ],
}


def verifier_coherence():
    """Garde-fou pour qui edite les regles (avertissement en console)."""
    for num, regles in NIVEAUX_FIREWALL.items():
        utiles = sorted([r for r in regles if not r.dangereuse], key=lambda r: r.rang)
        if [r.rang for r in utiles] != list(range(1, len(utiles) + 1)):
            print("[!] Niveau %d : rangs incorrects." % num)
        for a, b in zip(utiles, utiles[1:]):
            if a.finesse > b.finesse + .12:
                print("[!] Niveau %d : « %s » est moins précise que « %s » alors "
                      "qu'elle est placée avant." % (num, a.service, b.service))


# ------------------------------------------------------------------- cablage
NODES = [
    {"id": "poste",    "nom": "Poste",    "x": 110, "y": 95,  "ico": ("💻", "PC"),
     "desc": "l'ordinateur de l'employé"},
    {"id": "switch",   "nom": "Switch",   "x": 310, "y": 175, "ico": ("🔀", "SW"),
     "desc": "relie les appareils"},
    {"id": "parefeu",  "nom": "Pare-feu", "x": 510, "y": 175, "ico": ("🧱", "FW"),
     "desc": "filtre ce qui entre et sort"},
    {"id": "serveur",  "nom": "Serveur",  "x": 110, "y": 260, "ico": ("🖥️", "SRV"),
     "desc": "garde les fichiers partagés"},
    {"id": "internet", "nom": "Internet", "x": 690, "y": 175, "ico": ("☁️", "NET"),
     "desc": "l'extérieur, pas sûr"},
]
# Internet -> pare-feu -> switch ; le poste ET le serveur sur le switch
CABLES_OK = {("internet", "parefeu"), ("parefeu", "switch"),
             ("poste", "switch"), ("serveur", "switch")}

# --------------------------------------------------------------------- NTFS
GROUPES = [{"id": NTFS_ID_INVITES, "nom": "Invités (inconnus)", "ico": ("🧒", "?")},
           {"id": NTFS_ID_EMPLOYE, "nom": "Employé", "ico": ("👤", "E")},
           {"id": NTFS_ID_ADMIN, "nom": "Administrateur", "ico": ("🛠️", "A")}]
NIVEAUX_DROITS = [("none", "Aucun"), ("read", "Lecture"), ("rw", "Lecture + Écriture")]
DROITS_ATTENDUS = {NTFS_ID_INVITES: "none", NTFS_ID_EMPLOYE: "read",
                   NTFS_ID_ADMIN: "rw"}

# --------------------------------------------- mission 4 : le poste infecte
# Les fichiers sains du bureau distant : (nom, emoji, repli, type, taille,
# date, editeur). Le virus se deguise : double extension, icone de document,
# editeur inconnu, cree en pleine nuit. C'est au visiteur de le demasquer.
FICHIERS_SAINS = [
    ("rapport_stage.docx",   "📄", "DOC", "Document Word",     "214 Ko", "il y a 3 jours",    "Microsoft Word"),
    ("photo_classe.jpg",     "🖼️", "IMG", "Image JPEG",        "2,4 Mo", "il y a 2 semaines", "—"),
    ("jeu_cartes.exe",       "🎮", "EXE", "Application",       "35 Mo",  "il y a 6 mois",     "éditeur vérifié : LudoSoft SA"),
    ("notes_cours.txt",      "📝", "TXT", "Document texte",    "3 Ko",   "hier",              "—"),
    ("musique.mp3",          "🎵", "MP3", "Audio MP3",         "6,1 Mo", "il y a 1 mois",     "—"),
    ("presentation.pptx",    "📊", "PPT", "PowerPoint",        "5,8 Mo", "il y a 5 jours",    "Microsoft PowerPoint"),
    ("setup_imprimante.exe", "🖨️", "EXE", "Application",       "12 Mo",  "il y a 2 mois",     "éditeur vérifié : HP Inc."),
]
# Le PC infecte, tel qu'on le joint avec le logiciel de controle a distance
TELE_PC  = "PC-ACCUEIL-07"
TELE_ID  = "731 204 558"
TELE_MDP = "4821"

DEGUISEMENTS_VIRUS = [
    ("facture_urgent.pdf.exe", "📄", "PDF", "Application",   "48 Ko", "cette nuit à 03:12", "éditeur inconnu"),
    ("photo_vacances.jpg.exe", "🖼️", "IMG", "Application",   "52 Ko", "cette nuit à 02:47", "éditeur inconnu"),
    ("CV_candidat.docx.exe",   "📄", "DOC", "Application",   "61 Ko", "cette nuit à 04:05", "éditeur inconnu"),
    ("video_drole.mp4.scr",    "🎬", "VID", "Écran de veille (programme)", "44 Ko", "cette nuit à 03:30", "éditeur inconnu"),
]

# -------------------------------------------- mission 3 : indices du cablage
INDICES_CABLES = [
    "Le pare-feu est un filtre : tout ce qui vient d'Internet doit passer par lui avant d'atteindre le reste.",
    "Le switch relie les appareils de l'intérieur entre eux. Le serveur ne doit JAMAIS être branché directement sur Internet.",
    "Il faut exactement 4 câbles : Internet → pare-feu → switch, puis le poste ET le serveur sur le switch.",
]

# ------------------------------------------------ mission 5 : indices NTFS
INDICES_NTFS = [
    "Principe du moindre privilège : chacun reçoit juste ce dont il a besoin pour son travail, et rien de plus.",
    "Qui doit seulement consulter les documents ? Qui doit pouvoir les modifier ? Qui n'a rien à faire dans ce dossier ?",
]

# ------------------------------------------------------ mission 2 : le DNS
# Le memo affiche au visiteur : le bon DNS y est, parmi d'autres adresses.
# Il doit comprendre que DNS = serveur de NOMS.
MEMO_RESEAU = [
    ("Imprimante du couloir",            "192.168.100.20"),
    ("Ce serveur",                       "192.168.100.51"),
    ("Poste de l'employé",               "192.168.100.52"),
    ("Service de noms (DNS)",            DNS_ATTENDU),
    ("NAS des sauvegardes",              "192.168.100.80"),
]
INDICES_DNS = [
    "DNS veut dire Domain Name System : le système des NOMS. Cherche sur le mémo le serveur qui s'occupe des noms.",
]

# ------------------------------------- mission 6 : le portail d'applications
# L'eleve recoit un ordinateur neuf pour l'ecole et choisit quoi installer.
# Les applications « pieges » ne sont PAS dangereuses : elles ne servent
# simplement pas a travailler. Icones = emoji generiques (pas les logos).
# (cle, nom, emoji, repli sans emoji, teinte de l'icone, a quoi elle sert, utile)
APPS = [
    ("word",       "Microsoft Word",       "📝", "W",   "#dce8ff",
     "Écrire des textes, des rédactions et des documents.", True),
    ("powerpoint", "Microsoft PowerPoint", "📊", "P",   "#ffe4d6",
     "Créer des présentations pour un exposé.", True),
    ("excel",      "Microsoft Excel",      "🧮", "X",   "#daf3e2",
     "Faire des tableaux et des calculs.", True),
    ("chrome",     "Google Chrome",        "🌐", "C",   "#fff3c9",
     "Chercher des informations sur Internet.", True),
    ("acrobat",    "Adobe Acrobat Reader", "📕", "PDF", "#ffe0e0",
     "Ouvrir et lire les fichiers PDF.", True),
    ("vlc",        "VLC Media Player",     "🎬", "VLC", "#ffeccf",
     "Lire les vidéos et les sons d'un cours.", True),
    ("fortnite",   "Fortnite",             "🎮", "F",   "#ece2ff",
     "Un jeu vidéo pour s'amuser entre amis.", False),
    ("spotify",    "Spotify",              "🎧", "S",   "#d9f6e0",
     "Écouter de la musique.", False),
    ("roblox",     "Roblox",               "🕹️", "R",   "#e7e9ef",
     "Une plateforme pleine de jeux vidéo.", False),
    ("discord",    "Discord",              "💬", "D",   "#e4e5ff",
     "Discuter et chatter avec ses amis.", False),
    ("netflix",    "Netflix",              "🍿", "N",   "#ffdadd",
     "Regarder des films et des séries.", False),
    ("minecraft",  "Minecraft",            "⛏️", "M",   "#e4f2d6",
     "Un jeu vidéo pour construire des mondes.", False),
]
INDICES_APPS = [
    "Quelles applications pourrais-tu utiliser pour réaliser un exposé ?",
    "As-tu pensé aux outils qui permettent de travailler avec des documents ?",
    "Une application peut être très connue sans être indispensable pour l'école.",
]
# Le guide change selon le nombre d'applications choisies. Il pose des
# questions, il ne donne jamais la reponse.
CONSEILS_APPS = [
    (0,  "Réfléchis aux applications qui pourraient t'aider à faire tes devoirs."),
    (1,  "Pour chaque carte, demande-toi : est-ce que cette application permet "
         "de créer un document ou de faire un travail scolaire ?"),
    (4,  "Pense aux outils dont tu aurais besoin pour réaliser un exposé : "
         "écrire, présenter, chercher, montrer une vidéo…"),
    (7,  "Certaines applications sont amusantes, mais sont-elles vraiment "
         "nécessaires pour travailler ?"),
    (12, "Tu as tout choisi ! Un ordinateur de travail n'a pas besoin de tout. "
         "Fais le tri."),
]
MSG_REUSSITE_APPS = ("Bravo ! Tu as correctement préparé ton ordinateur. Tu as "
                     "sélectionné les applications nécessaires pour travailler "
                     "efficacement et tu as évité les installations inutiles !")


# ------------------------------------------------- vrais messages (a accepter)
# Une fenetre sur 3 a 5 est un VRAI message utile : il faut l'accepter.
# (titre, texte, bonne reponse = accepter, mauvaise reponse = refuser)
VRAIS_POPUPS = [
    ("MISE À JOUR", "Windows Update : des correctifs de sécurité\nsont prêts. Planifier le redémarrage ce soir ?",
     "Planifier le redémarrage", "Reporter indéfiniment"),
    ("ANTIVIRUS", "Microsoft Defender a bloqué un fichier dangereux\n(facture.pdf.exe). Le supprimer ?",
     "Supprimer la menace", "Restaurer le fichier"),
    ("VERROUILLAGE", "Tu t'éloignes de ton poste.\nVerrouiller la session ?",
     "Verrouiller la session", "Laisser ouvert"),
    ("MOT DE PASSE", "Ton mot de passe a 2 ans. Le changer\nmaintenant, dans les Paramètres de Windows ?",
     "Ouvrir les Paramètres", "Garder l'ancien"),
    ("SÉCURITÉ DU COMPTE", "Active la validation en deux étapes\npour protéger ton compte de l'école.",
     "Activer", "Plus tard"),
    ("SAUVEGARDE", "La sauvegarde de tes documents vers le NAS\nest prête. La lancer maintenant ?",
     "Lancer la sauvegarde", "Annuler la sauvegarde"),
    ("WI-FI", "Nouveau réseau « Gare_WiFi_Gratuit ».\nLe classer comme réseau public (plus protégé) ?",
     "Oui, réseau public", "Non, réseau de confiance"),
]

# --------------------------------------------- explications avant chaque jeu
# (emoji, titre, but, etapes, note) — affichees la 1re fois qu'on ouvre le
# mini-jeu dans une partie. Le chrono et les fenetres sont en pause.
INTROS = {
    # cle: (emoji, titre, but, [(emoji, etape), ...], astuce)
    "firewall": ("🧱", "Le pare-feu",
                 "Le pare-feu est le gardien du réseau. Choisis ses règles !",
                 [("👉", "Glisse les bonnes règles au milieu"),
                  ("🗑️", "Jette celle qui laisse entrer tout le monde"),
                  ("✅", "Clique sur Appliquer")],
                 "Barre courte = un seul ordi. Barre pleine = tout le monde."),
    "carte":    ("🌐", "L'annuaire du réseau",
                 "Un pirate a changé l'annuaire du serveur. Remets le bon !",
                 [("📌", "Trouve le « serveur de noms » sur le mémo"),
                  ("⌨️", "Complète l'adresse"),
                  ("✅", "Clique sur Appliquer")],
                 "Une mauvaise adresse = une vie en moins."),
    "composants": ("🔌", "Les câbles",
                 "Branche les appareils pour protéger le réseau d'Internet.",
                 [("👆", "Clique sur un appareil, puis sur un autre"),
                  ("🔗", "Un câble les relie"),
                  ("✅", "Clique sur Valider")],
                 "Internet doit toujours passer par le pare-feu."),
    "distant":  ("🦠", "Chasse au virus",
                 "Un virus se cache dans un ordinateur. Trouve-le !",
                 [("📌", "Prends l'ID et le mot de passe sur le post-it"),
                  ("🖥️", "Ouvre ATRE Viewer et connecte-toi"),
                  ("🔍", "Inspecte les fichiers et supprime le virus")],
                 "Un virus se déguise : « photo.jpg.exe » n'est PAS une photo !"),
    "ntfs":     ("📁", "Qui a le droit ?",
                 "N'importe qui peut modifier le règlement de l'entreprise. Corrige ça !",
                 [("👥", "Regarde chaque personne"),
                  ("🔑", "Choisis son accès"),
                  ("✅", "Clique sur Valider")],
                 "Chacun a juste ce dont il a besoin. Pas plus !"),
    "apps":     ("💻", "Portail d'applications ATRE",
                 "Tu viens de recevoir un nouvel ordinateur pour l'école ! Avant de "
                 "pouvoir l'utiliser, tu dois installer les applications nécessaires "
                 "pour travailler correctement. Attention, toutes les applications "
                 "proposées ne sont pas utiles ! À toi de faire les bons choix.",
                 [("👆", "Clique sur une carte pour la choisir"),
                  ("🔁", "Reclique dessus pour l'enlever"),
                  ("✅", "Clique sur « Installer ma sélection »")],
                 "Fais défiler la liste : il y a des applications tout en bas !"),
    "popups":   ("💬", "Attention aux fenêtres !",
                 "Des fenêtres vont s'ouvrir. Arnaque ou vrai message ?",
                 [("📖", "Lis bien la fenêtre"),
                  ("🤔", "Arnaque : refuse. Vrai message : accepte"),
                  ("❌", "La croix, c'est refuser")],
                 "Bonne réponse : +50 points. Mauvaise : une vie en moins."),
}

# ------------------------------------------------------------------- pieges
PIEGES = [
    ("CADEAU", "Bravo ! Vous avez gagné un téléphone !\nCliquez pour le réclamer.",
     "Réclamer mon cadeau", "Fermer (c'est une arnaque)"),
    ("ALERTE VIRUS", "Votre PC est infecté ! Installez\nSuperNettoyeur2000 tout de suite.",
     "Installer maintenant", "Ignorer"),
    ("MOT DE PASSE", "Votre session expire.\nRetapez vite votre mot de passe ici.",
     "Entrer mon mot de passe", "Ne pas répondre"),
    ("MESSAGE URGENT", "Le patron demande un virement urgent.\nCliquez pour payer.",
     "Payer maintenant", "Vérifier d'abord"),
    ("CLÉ USB", "Une clé USB a été trouvée.\nOuvrez-la pour voir ce qu'il y a dedans.",
     "Ouvrir la clé", "La confier à l'informaticien"),
    ("MISE À JOUR", "Windows doit être mis à jour sur :\nwindows-gratuit-update.ru",
     "Télécharger", "Fermer le site"),
    ("SONDAGE", "Répondez à ce sondage et gagnez 1000 CHF !\nEntrez votre numéro de carte.",
     "Participer", "Refuser"),
    ("AMI INCONNU", "Un inconnu veut se connecter à ton écran\npour t'aider. Tu acceptes ?",
     "Accepter le contrôle", "Refuser"),
]


# =============================================================================
#  6. ANIMATION : une seule boucle pour tout le jeu
# =============================================================================
def ease_out(t):
    return 1 - (1 - t) ** 3


def ease_ressort(t):
    return 1 + 2.70158 * (t - 1) ** 3 + 1.70158 * (t - 1) ** 2


def lineaire(t):
    return t


class Moteur:
    """Un seul minuteur Tk pour TOUTES les animations.

    La progression est calculee sur le temps reel : une animation dure la meme
    chose sur une machine lente ou rapide. Relancer une animation sur la meme
    cle remplace la precedente : deux animations ne peuvent pas se battre pour
    la meme carte.
    """

    def __init__(self, widget, fps=50):
        # 50 images/s = 20 ms, un multiple propre du minuteur de Windows
        # (15,6 ms) : moins de saccades qu'a 60.
        self.widget = widget
        self.periode = max(8, int(1000 / fps))
        self.taches = {}
        self.job = None
        self._n = 0

    def animer(self, duree, maj, fin=None, courbe=ease_out, cle=None):
        if cle is None:
            self._n += 1
            cle = "_a%d" % self._n
        self.taches[cle] = {"t0": time.perf_counter(), "d": max(.02, duree),
                            "maj": maj, "fin": fin, "c": courbe}
        if self.job is None:
            self.job = self.widget.after(self.periode, self._tick)
        return cle

    def arreter(self, cle):
        self.taches.pop(cle, None)

    def tout_arreter(self):
        self.taches.clear()
        if self.job is not None:
            try:
                self.widget.after_cancel(self.job)
            except Exception:
                pass
            self.job = None

    def _tick(self):
        self.job = None
        maintenant = time.perf_counter()
        for cle, t in list(self.taches.items()):
            avance = min(1.0, (maintenant - t["t0"]) / t["d"])
            try:
                t["maj"](t["c"](avance))
            except tk.TclError:
                self.taches.pop(cle, None)
                continue
            if avance >= 1.0:
                self.taches.pop(cle, None)
                if t["fin"]:
                    try:
                        t["fin"]()
                    except tk.TclError:
                        pass
        if self.taches:
            self.job = self.widget.after(self.periode, self._tick)


class Particules:
    """Gerbes et confettis : une seule tache d'animation par nuage."""

    def __init__(self, moteur, cv):
        self.moteur, self.cv = moteur, cv

    def gerbe(self, x, y, couleur, n=16, duree=.7):
        pieces = []
        for _ in range(n):
            a, v = random.uniform(0, math.tau), random.uniform(80, 240)
            s = random.uniform(3, 6)
            pieces.append((self.cv.create_oval(x, y, x + s, y + s, fill=couleur,
                                               outline=""),
                           math.cos(a) * v, math.sin(a) * v, s))

        def maj(t):
            tt = t * duree
            for pid, vx, vy, s in pieces:
                px, py = x + vx * tt, y + vy * tt + 400 * tt * tt
                self.cv.coords(pid, px, py, px + s, py + s)

        self.moteur.animer(duree, maj, courbe=lineaire,
                           fin=lambda: [self.cv.delete(p[0]) for p in pieces])

    def confettis(self, x1, x2, n=60, duree=2.2):
        couleurs = [Theme.ROSE, Theme.VERT, Theme.BLEU, Theme.JAUNE, Theme.VIOLET]
        pieces = []
        for _ in range(n):
            px = random.uniform(x1, x2)
            pieces.append((self.cv.create_rectangle(px, -12, px + 6, -4,
                                                    fill=random.choice(couleurs),
                                                    outline=""),
                           px, random.uniform(-28, 28), random.uniform(120, 300),
                           random.uniform(0, 6)))

        def maj(t):
            tt = t * duree
            for pid, px, vx, vy, ph in pieces:
                nx = px + vx * tt + math.sin(tt * 4 + ph) * 12
                ny = -12 + vy * tt + 120 * tt * tt
                self.cv.coords(pid, nx, ny, nx + 6, ny + 8)

        self.moteur.animer(duree, maj, courbe=lineaire,
                           fin=lambda: [self.cv.delete(p[0]) for p in pieces])


# =============================================================================
#  7. WIDGETS DESSINES
# =============================================================================
def pts_rrect(x1, y1, x2, y2, r):
    r = max(0, min(r, abs(x2 - x1) / 2, abs(y2 - y1) / 2))
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
            x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]


def rrect(cv, x1, y1, x2, y2, r=10, **kw):
    return cv.create_polygon(pts_rrect(x1, y1, x2, y2, r), smooth=True, **kw)


def tronquer(texte, police, largeur_max):
    """Raccourcit un texte pour qu'il tienne dans une largeur donnée.

    Sans ça, un nom de service ou une adresse un peu longue déborde sur la
    jauge voisine et les deux se superposent.
    """
    if largeur_max <= 0 or police.measure(texte) <= largeur_max:
        return texte
    while texte and police.measure(texte + "…") > largeur_max:
        texte = texte[:-1]
    return texte.rstrip() + "…"


def assombrir(couleur, f=.12):
    r, g, b = (int(couleur[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(max(0, int(c * (1 - f))) for c in (r, g, b))


ASTUCES = [
    "Le mot de passe « 1234 », c'est pour le cadenas du vélo !",
    "Un pare-feu, ce n'est pas une cheminée.",
    "Ne clique pas sur le lien du prince qui veut te donner 3 millions.",
    "Mets à jour ! Non, pas demain.",
    "admin / admin, ce n'est pas un login, c'est un cadeau.",
    "Le phishing, ce n'est pas une partie de pêche.",
    "Sauvegarde. Tu me remercieras.",
    "Le nom de ton chat n'est pas un mot de passe.",
    "Un post-it sous le clavier n'est pas un coffre-fort.",
    "Wi-Fi gratuit : si c'est gratuit, c'est toi le produit.",
    "Verrouille ton écran, même pour un café !",
    "Le S de HTTPS, c'est pour Sécurisé, pas pour Sympa.",
    "Deux serrures valent mieux qu'une : active la double authentification.",
    "Non, le support Microsoft ne t'appelle jamais.",
    "Ping ! … Pong ? Non : le pare-feu a mangé le paquet.",
    "Clé USB trouvée au parking = piège à souris.",
    "100 % de vrais serveurs !",
    "Toutes les règles sont réelles !",
    "Un port ouvert est une porte ouverte.",
    "« Réseau sécurisé » n'est pas un nom de Wi-Fi, c'est un objectif.",
    "Un antivirus pas à jour, c'est un vigile qui dort.",
    "Les pirates adorent les gens pressés.",
]


class Accueil:
    """Le fond de l'ecran d'accueil : une image fixe (fond_accueil.png, a cote
    du jeu). Rien n'est anime en arriere-plan : seule l'astuce bouge, ce qui
    ne coute rien. Sans l'image, un fond uni sombre avec deux bandes."""
    FOND = "#06080f"
    FICHIER = os.path.join(DOSSIER_JEU, "fond_accueil.png")
    if not os.path.exists(FICHIER):       # .exe : l'image est embarquee dedans
        FICHIER = os.path.join(getattr(sys, "_MEIPASS", DOSSIER_JEU), "fond_accueil.png")

    def __init__(self, cv, W, H):
        self.cv, self.W, self.H = cv, W, H
        p = L.p
        self.photo = None
        try:
            self.photo = tk.PhotoImage(file=self.FICHIER)
            # l'image fait 1920x1080 : on la centre, elle deborde ou laisse
            # un bord sombre selon l'ecran, les deux passent inapercus
            cv.create_image(W / 2, H / 2, image=self.photo, anchor="center")
        except tk.TclError:
            # pas d'image : bandes sombres pour la lisibilite
            cv.create_rectangle(W / 2 - p(260), H / 2 - p(44), W / 2 + p(260),
                                H / 2 + p(330), fill="#0b0f1c", outline="")
            cv.create_rectangle(0, p(60), W, p(200), fill="#0b0f1c", outline="")

    @staticmethod
    def police_titre():
        familles = set(tkfont.families())
        for f in ("Impact", "Segoe UI Black", "Arial Black", "Segoe UI"):
            if f in familles:
                return tkfont.Font(family=f, size=max(20, L.p(52)),
                                   weight="bold" if "Black" not in f and f != "Impact"
                                   else "normal")
        return tkfont.Font(size=max(20, L.p(52)), weight="bold")


class BoutonBloc:
    """Bouton large et gris, a bord clair en haut et sombre en bas."""
    FOND, FOND_H = "#6d6d6d", "#7a86b8"
    CLAIR, SOMBRE = "#a8a8a8", "#2a2a2a"

    def __init__(self, cv, x1, y1, x2, y2, texte, commande, police="h2"):
        self.cv, self.commande, self.actif = cv, commande, True
        self.tag = "bb%d" % random.randint(0, 10 ** 9)
        e = max(2, L.p(3))
        self.fond = cv.create_rectangle(x1, y1, x2, y2, fill=self.FOND,
                                        outline="#000000", width=e, tags=self.tag)
        cv.create_rectangle(x1 + e, y1 + e, x2 - e, y1 + 2 * e, fill=self.CLAIR,
                            outline="", tags=self.tag)
        cv.create_rectangle(x1 + e, y2 - 2 * e, x2 - e, y2 - e, fill=self.SOMBRE,
                            outline="", tags=self.tag)
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        d = max(1, L.p(2))
        self.ombre = cv.create_text(cx + d, cy + d, text=texte, font=Theme.f(police),
                                    fill="#1b1b1b", tags=self.tag)
        self.label = cv.create_text(cx, cy, text=texte, font=Theme.f(police),
                                    fill="#ffffff", tags=self.tag)
        cv.tag_bind(self.tag, "<Button-1>", lambda e: self._clic())
        cv.tag_bind(self.tag, "<Enter>", lambda e: self._survol(True))
        cv.tag_bind(self.tag, "<Leave>", lambda e: self._survol(False))

    def _survol(self, entre):
        if not self.actif:
            return
        self.cv.itemconfigure(self.fond, fill=self.FOND_H if entre else self.FOND,
                              outline=Theme.ROSE if entre else "#000000")
        self.cv.itemconfigure(self.label, fill="#ffffa0" if entre else "#ffffff")
        self.cv.configure(cursor="hand2" if entre else "")

    def _clic(self):
        if self.actif and self.commande:
            self.commande()

    def configurer(self, texte=None, actif=None, **_ignore):
        if texte is not None:
            self.cv.itemconfigure(self.label, text=texte)
            self.cv.itemconfigure(self.ombre, text=texte)
        if actif is not None:
            self.actif = actif
            self.cv.itemconfigure(self.fond, fill=self.FOND if actif else "#4a4a4a")
            self.cv.itemconfigure(self.label, fill="#ffffff" if actif else "#9a9a9a")
            self.cv.configure(cursor="")


class Bouton:
    """Bouton arrondi dessine sur un canvas (pas le bouton gris de tkinter)."""

    def __init__(self, cv, x1, y1, x2, y2, texte, commande, couleur=None,
                 texte_couleur=None, police="h3", r=None):
        self.cv, self.commande = cv, commande
        self.couleur = couleur or Theme.ROSE
        self.texte_couleur = texte_couleur or Theme.BLANC
        self.actif = True
        self.tag = "b%d" % random.randint(0, 10 ** 9)
        r = L.RAYON if r is None else r
        self.fond = rrect(cv, x1, y1, x2, y2, r, fill=self.couleur, outline="",
                          tags=self.tag)
        self.label = cv.create_text((x1 + x2) / 2, (y1 + y2) / 2, text=texte,
                                    font=Theme.f(police), fill=self.texte_couleur,
                                    tags=self.tag)
        cv.tag_bind(self.tag, "<Button-1>", lambda e: self._clic())
        cv.tag_bind(self.tag, "<Enter>", lambda e: self._survol(True))
        cv.tag_bind(self.tag, "<Leave>", lambda e: self._survol(False))

    def _survol(self, entre):
        if not self.actif:
            return
        self.cv.itemconfigure(self.fond, fill=assombrir(self.couleur)
                              if entre else self.couleur)
        self.cv.configure(cursor="hand2" if entre else "")

    def _clic(self):
        if self.actif and self.commande:
            self.commande()

    def configurer(self, texte=None, couleur=None, actif=None, commande=None):
        if texte is not None:
            self.cv.itemconfigure(self.label, text=texte)
        if couleur is not None:
            self.couleur = couleur
        if commande is not None:
            self.commande = commande
        if actif is not None:
            self.actif = actif
        self.cv.itemconfigure(self.fond,
                              fill=self.couleur if self.actif else Theme.GRIS)
        self.cv.itemconfigure(self.label,
                              fill=self.texte_couleur if self.actif else Theme.BLANC)


class BoutonWidget(tk.Canvas):
    """Meme bouton, mais utilisable dans un Frame (ecrans 2 a 5)."""

    def __init__(self, parent, texte, commande, fond, couleur=None,
                 texte_couleur=None, police="h3", r=None, padx=None, pady=None,
                 largeur=None):
        self.police = Theme.f(police)
        self.texte = texte
        self.couleur = couleur or Theme.ROSE
        self.texte_couleur = texte_couleur or Theme.BLANC
        self.commande = commande
        self.actif = True
        self.r = L.RAYON if r is None else r
        self.padx = L.p(20) if padx is None else padx
        self.pady = L.p(11) if pady is None else pady
        self.largeur_fixe = largeur
        super().__init__(parent, bg=fond, highlightthickness=0, cursor="hand2")
        self._dessiner()
        self.bind("<Enter>", lambda e: self._dessiner(assombrir(self.couleur)))
        self.bind("<Leave>", lambda e: self._dessiner())
        self.bind("<Button-1>", lambda e: self.actif and self.commande
                  and self.commande())

    def _dessiner(self, couleur=None):
        h = self.police.metrics("linespace") + 2 * self.pady
        w = self.largeur_fixe or (self.police.measure(self.texte) + 2 * self.padx)
        self.configure(width=w, height=h)
        self.delete("all")
        rrect(self, 0, 0, w, h, self.r,
              fill=(couleur or self.couleur) if self.actif else Theme.GRIS,
              outline="")
        self.create_text(w / 2, h / 2, text=self.texte, font=self.police,
                         fill=self.texte_couleur if self.actif else Theme.BLANC)

    def configurer(self, texte=None, couleur=None, actif=None, texte_couleur=None):
        if texte is not None:
            self.texte = texte
        if couleur is not None:
            self.couleur = couleur
        if texte_couleur is not None:
            self.texte_couleur = texte_couleur
        if actif is not None:
            self.actif = actif
            self.configure(cursor="hand2" if actif else "arrow")
        self._dessiner()


class Pilule(tk.Canvas):
    """Pastille arrondie du bandeau (chrono / score / vies)."""

    def __init__(self, parent, fond):
        self.police = Theme.f("hud")
        self.fill, self.fg = Theme.GRIS_CLR, Theme.TXT
        self.label = None
        super().__init__(parent, width=10,
                         height=self.police.metrics("linespace") + L.p(12),
                         bg=fond, highlightthickness=0)

    def set(self, texte, fill=None, fg=None):
        """Ne redessine que si la taille change : un relayout du bandeau a
        chaque seconde faisait sauter toute l'interface."""
        self.fill, self.fg = fill or self.fill, fg or self.fg
        h = self.police.metrics("linespace") + L.p(12)
        w = self.police.measure(texte) + L.p(26)
        if getattr(self, "_taille", None) != (w, h):
            self._taille = (w, h)
            self.configure(width=w, height=h)
            self.delete("all")
            self.fond = rrect(self, 0, 0, w, h, h / 2, fill=self.fill, outline="")
            self.label = self.create_text(w / 2, h / 2, text=texte, fill=self.fg,
                                          font=self.police)
        else:
            self.itemconfigure(self.fond, fill=self.fill)
            self.itemconfigure(self.label, text=texte, fill=self.fg)

    def coeurs(self, vivants, total):
        """Les vies dessinees en formes (pas en caracteres) : identiques sur
        toutes les machines, quelle que soit la police installee."""
        p = L.p
        taille, ecart = p(16), p(6)
        h = self.police.metrics("linespace") + p(12)
        w = total * taille + (total - 1) * ecart + p(26)
        cle = ("coeurs", vivants, total)
        if getattr(self, "_taille", None) == cle:
            return
        self._taille = cle
        self.configure(width=w, height=h)
        self.delete("all")
        self.label = None
        self.fond = rrect(self, 0, 0, w, h, h / 2, fill=Theme.GRIS_CLR, outline="")
        x = p(13)
        for i in range(total):
            self._coeur(x, h / 2, taille, plein=i < vivants)
            x += taille + ecart

    def _coeur(self, x, cy, s, plein):
        """Un coeur : deux disques et un triangle, dans un carre de cote s."""
        r = s / 4.0
        y0 = cy - s / 2 + r
        couleur = Theme.ROUGE_D if plein else "#d9d9e0"
        self.create_oval(x, y0 - r, x + 2 * r, y0 + r, fill=couleur, outline=couleur)
        self.create_oval(x + 2 * r, y0 - r, x + 4 * r, y0 + r, fill=couleur, outline=couleur)
        self.create_polygon(x + 0.08 * s, y0 + 0.55 * r, x + 2 * r, cy + s / 2,
                            x + s - 0.08 * s, y0 + 0.55 * r, x + 2 * r, y0 + r * 0.2,
                            fill=couleur, outline=couleur)


class Barre:
    """Barre de progression : on modifie des coordonnees, on ne recree rien."""

    def __init__(self, moteur, cv, x1, y1, x2, y2, couleur=None):
        self.moteur, self.cv = moteur, cv
        self.x1, self.y1, self.x2, self.y2 = x1, y1, x2, y2
        self.r = (y2 - y1) / 2
        self.valeur = 0.0
        self.couleur = couleur or Theme.ROSE
        rrect(cv, x1, y1, x2, y2, self.r, fill=Theme.RAIL, outline="")
        self.barre = rrect(cv, x1, y1, x1 + self.r * 2, y2, self.r,
                           fill=self.couleur, outline="")

    def aller_a(self, valeur, couleur=None, duree=.42):
        if couleur:
            self.couleur = couleur
            self.cv.itemconfigure(self.barre, fill=couleur)
        depart, delta = self.valeur, valeur - self.valeur

        def maj(t):
            self.valeur = depart + delta * t
            largeur = max(self.r * 2,
                          (self.x2 - self.x1) * max(0.0, min(1.0, self.valeur)))
            self.cv.coords(self.barre, *pts_rrect(self.x1, self.y1,
                                                  self.x1 + largeur, self.y2,
                                                  self.r))
            self.cv.itemconfigure(self.barre,
                                  state="normal" if self.valeur > .001 else "hidden")

        self.moteur.animer(duree, maj, cle="barre")


# =============================================================================
#  8. LE PLATEAU DU PARE-FEU  (mission 1)
# =============================================================================
class Carte:
    """Une regle dessinee sur le plateau."""

    def __init__(self, plateau, regle):
        self.pl, self.cv, self.r = plateau, plateau.cv, regle
        self.tag = "k" + regle.id
        self.x = self.y = 0
        self.verdict = None
        self.visible = False

    def dessiner(self, x, y):
        cv, r, t, p = self.cv, self.r, self.tag, L.p
        cv.delete(t)
        self.x, self.y, self.visible = x, y, True
        W, H, R = L.CARD_W, L.CARD_H, L.RAYON
        accent = Theme.ACTION[r.action]

        rrect(cv, x - p(3), y - p(3), x + W + p(3), y + H + p(3), R + p(3),
              fill="", outline="", tags=(t, t + "-halo"))
        rrect(cv, x + p(1), y + p(3), x + W + p(1), y + H + p(3), R,
              fill="#e2e2ea", outline="", tags=(t, t + "-ombre"))
        rrect(cv, x, y, x + W, y + H, R, fill=Theme.CARTE, outline=Theme.BORD,
              width=1, tags=(t, t + "-corps"))
        rrect(cv, x, y + p(9), x + p(4), y + H - p(9), 2, fill=accent, outline="",
              tags=(t, t + "-bande"))
        # poignée de préhension
        for i in range(3):
            for j in range(2):
                cx, cy = x + p(13) + j * p(5), y + H / 2 - p(5) + i * p(5)
                cv.create_oval(cx, cy, cx + p(2), cy + p(2), fill=Theme.ROSE_CLR,
                               outline="", tags=(t, t + "-grip"))

        # --- la carte est découpée en zones qui ne se chevauchent jamais ---
        #   ligne 1 (y+18) : nom du service           |  jauge de portée
        #   ligne 2 (y+40) : badges + adresses        |
        GAUCHE   = x + p(26)            # début des deux lignes de texte
        DROITE   = x + W - p(8)         # fin des deux lignes

        # ligne 1, à droite : la barre de portée (courte = précise,
        # pleine = tout le monde). C'est elle qui range la politique.
        jg = DROITE - p(60)
        cv.create_line(jg, y + p(18), DROITE - p(4), y + p(18), fill=Theme.RAIL,
                       width=p(6), capstyle="round", tags=(t, t + "-j0"))
        cv.create_line(jg, y + p(18),
                       jg + (DROITE - p(4) - jg) * max(.08, r.finesse), y + p(18),
                       fill=accent, width=p(6), capstyle="round", tags=(t, t + "-j1"))

        # ligne 1, à gauche : le nom, tronqué s'il touche la barre
        cv.create_text(GAUCHE, y + p(18), anchor="w", font=Theme.f("h3"),
                       fill=Theme.TXT, tags=(t, t + "-nom"),
                       text=tronquer(r.service, Theme.f("h3"), jg - p(10) - GAUCHE))

        # ligne 2 : AUTORISER / BLOQUER, la priorite, puis qui -> vers quoi
        # en mots simples (les adresses exactes sont dans le panneau Analyse)
        mot = ACTION_FR[r.action]
        bw = Theme.f("mini").measure(mot) + p(15)
        rrect(cv, GAUCHE, y + p(32), GAUCHE + bw, y + p(48), p(8),
              fill=accent, outline="", tags=(t, t + "-badge"))
        cv.create_text(GAUCHE + bw / 2, y + p(40), text=mot,
                       font=Theme.f("mini"), fill=Theme.BLANC,
                       tags=(t, t + "-action"))
        tech_x = GAUCHE + bw + p(8)
        cv.create_text(tech_x, y + p(40), anchor="w", font=Theme.f("petit"),
                       fill=Theme.TXT2, tags=(t, t + "-tech"),
                       text=tronquer(r.en_clair(), Theme.f("petit"), DROITE - tech_x))

        cv.tag_bind(t, "<Button-1>", lambda e: self.pl.prendre(self, e))
        cv.tag_bind(t, "<Double-Button-1>", lambda e: self.pl.basculer(self))
        cv.tag_bind(t, "<Enter>", lambda e: self.survol(True))
        cv.tag_bind(t, "<Leave>", lambda e: self.survol(False))

    def survol(self, entre):
        if self.pl.drag or self.verdict:
            return
        self.cv.itemconfigure(self.tag + "-corps",
                              fill=Theme.CARTE_H if entre else Theme.CARTE)
        self.cv.configure(cursor="hand2" if entre else "")

    def contour(self, couleur=None, epaisseur=1, fond=None, halo=None):
        self.cv.itemconfigure(self.tag + "-corps", outline=couleur or Theme.BORD,
                              width=epaisseur, fill=fond or Theme.CARTE)
        self.cv.itemconfigure(self.tag + "-halo", fill=halo or "")

    def selectionner(self, oui):
        if not self.verdict:
            self.contour(Theme.ROSE if oui else None, 2 if oui else 1,
                         Theme.ROSE_FOND if oui else None,
                         Theme.ROSE_PALE if oui else None)

    def soulever(self, oui):
        self.cv.move(self.tag + "-ombre", L.p(4) if oui else -L.p(4),
                     L.p(6) if oui else -L.p(6))
        self.contour(Theme.ROSE if oui else None, 2 if oui else 1,
                     Theme.ROSE_FOND if oui else None,
                     Theme.ROSE_PALE if oui else None)
        if oui:
            self.cv.tag_raise(self.tag)

    def marquer(self, verdict):
        self.verdict = verdict
        ok = verdict == "ok"
        self.contour(Theme.VERT if ok else Theme.ROUGE, 2,
                     Theme.VERT_FOND if ok else Theme.ROUGE_FND)

    def effacer_verdict(self):
        self.verdict = None
        self.contour()

    def poser(self, x, y):
        self.cv.move(self.tag, x - self.x, y - self.y)
        self.x, self.y = x, y

    def aller_a(self, x, y, duree=.24, courbe=ease_out, fin=None):
        x0, y0 = self.x, self.y
        if abs(x - x0) < .5 and abs(y - y0) < .5:
            self.pl.moteur.arreter(self.tag)
            if fin:
                fin()
            return
        self.pl.moteur.animer(
            duree, lambda t: self.poser(x0 + (x - x0) * t, y0 + (y - y0) * t),
            fin=fin, courbe=courbe, cle=self.tag)

    def secouer(self, duree=.42):
        force, base = L.p(11), self.x

        def maj(t):
            self.poser(base + math.sin(t * math.pi * 5) * force * (1 - t), self.y)

        self.pl.moteur.animer(duree, maj, fin=lambda: self.poser(base, self.y),
                              courbe=lineaire, cle=self.tag)

    def clignoter(self, couleur=None, fois=3, duree=1.2):
        couleur = couleur or Theme.AMBRE

        def maj(t):
            on = math.sin(t * math.pi * 2 * fois) > 0
            self.contour(couleur if on else None, 2 if on else 1, None,
                         couleur if on else None)

        self.pl.moteur.animer(duree, maj, fin=self.contour, courbe=lineaire,
                              cle=self.tag + "-cl")

    def effacer(self):
        self.pl.moteur.arreter(self.tag)
        self.cv.delete(self.tag)
        self.visible = False


class PlateauFirewall(tk.Frame):
    """Mission 1 : ordonner les regles, jeter celles qui sont dangereuses.

    Quand l'ordre est bon, le plateau appelle on_valider() : c'est l'application
    qui execute alors les VRAIES commandes PowerShell.
    """

    def __init__(self, master, moteur, on_valider=None, on_error=None, **kw):
        super().__init__(master, bg=Theme.BLANC, **kw)
        self.moteur = moteur
        self.on_valider, self.on_error = on_valider, on_error
        self.regles = NIVEAUX_FIREWALL[NIVEAU_FIREWALL]
        self.utiles = [r for r in self.regles if not r.dangereuse]
        self.pieges = [r for r in self.regles if r.dangereuse]

        self.cartes, self.dispo, self.politique, self.jetees = {}, [], [], []
        self.drag = self.cible = self.selection = None
        self.historique = []
        self.verrouille = False

        self.cv = tk.Canvas(self, width=L.BW, height=L.BH, bg=Theme.BLANC,
                            highlightthickness=0)
        self.cv.pack(padx=L.p(18), pady=L.p(6))
        self.particules = Particules(moteur, self.cv)
        self.cv.bind("<B1-Motion>", self.glisser)
        self.cv.bind("<ButtonRelease-1>", self.lacher)

        self._decor()
        self.nouvelle_donne()

    # ------------------------------------------------------------------ decor
    def _decor(self):
        cv, p = self.cv, L.p

        def colonne(x1, x2, titre, sous, couleur):
            rrect(cv, x1 - p(6), L.ZY - p(8), x2 + p(6), L.BH - p(4), L.RAYON + p(4),
                  fill=Theme.ROSE_FOND, outline=Theme.ROSE_BORD)
            cv.create_text(x1 + p(2), p(12), anchor="w", text=titre,
                           font=Theme.f("h2"), fill=Theme.TXT)
            cv.create_text(x1 + p(2), p(30), anchor="w", text=sous,
                           font=Theme.f("petit"), fill=Theme.TXT3)
            cv.create_line(x1 - p(6), p(40), x2 + p(6), p(40), fill=couleur,
                           width=p(2))

        colonne(L.AX1, L.AX2, "Règles proposées",
                "garde les utiles, jette celles qui ouvrent tout",
                Theme.ROSE)
        colonne(L.BX1, L.BX2, "Politique du pare-feu",
                "rangée toute seule : barre courte en haut, longue en bas", Theme.VERT)
        colonne(L.CX1, L.CX2, "Analyse", "clique une règle pour l'inspecter",
                Theme.VIOLET)

        self.vide_a = cv.create_text((L.AX1 + L.AX2) / 2, L.ZY + p(140), text="",
                                     width=p(260), justify="center",
                                     font=Theme.f("petit"), fill=Theme.TXT3)
        self.rail = cv.create_line(L.RAIL, L.ZY, L.RAIL, L.ZY + p(20),
                                   fill=Theme.RAIL, width=p(3))
        self.fantome = rrect(cv, L.TLX, L.ZY, L.TLX + L.CARD_W, L.ZY + L.CARD_H,
                             L.RAYON, fill="", outline=Theme.ROSE, width=2,
                             dash=(6, 4), state="hidden")
        self.vide_b = cv.create_text(
            L.TLX + L.CARD_W / 2, L.ZY + p(110), width=p(280), justify="center",
            font=Theme.f("petit"), fill=Theme.TXT3,
            text="Dépose ici les règles à garder.\n\n"
                 "Elles se rangent toutes seules : la plus précise (barre courte) "
                 "en haut, la plus large (barre pleine) en bas.")

        # --- panneau d'analyse ---
        self.p_vide = cv.create_text(
            (L.CX1 + L.CX2) / 2, L.ZY + p(120), width=L.CX2 - L.CX1 - p(24),
            justify="center", font=Theme.f("petit"), fill=Theme.TXT3,
            text="Clique une règle pour voir ce qu'elle laisse passer.\n\n"
                 "Une règle qui AUTORISE tout le monde, partout, est un trou "
                 "dans le pare-feu.")
        self.p_items = []
        y = L.ZY + p(4)
        self.p_service = cv.create_text(L.CX1 + p(10), y, anchor="nw",
                                        width=L.CX2 - L.CX1 - p(20),
                                        font=Theme.f("h3"), fill=Theme.TXT, text="")
        self.p_badge = rrect(cv, L.CX1 + p(10), y + p(26), L.CX1 + p(96),
                             y + p(44), p(8), fill=Theme.VERT, outline="")
        self.p_badge_t = cv.create_text(L.CX1 + p(53), y + p(35), text="",
                                        font=Theme.f("mini"), fill=Theme.BLANC)
        self.p_prio = cv.create_text(L.CX2 - p(10), y + p(35), anchor="e", text="",
                                     font=Theme.f("mono_p"), fill=Theme.TXT3)
        self.p_items += [self.p_service, self.p_badge, self.p_badge_t, self.p_prio]
        base = y + p(58)
        self.p_champs = []
        for i in range(4):
            lbl = cv.create_text(L.CX1 + p(10), base + i * p(19), anchor="w",
                                 text="", font=Theme.f("mini"), fill=Theme.TXT3)
            val = cv.create_text(L.CX1 + p(96), base + i * p(19), anchor="w",
                                 text="", font=Theme.f("mono"), fill=Theme.TXT)
            self.p_champs.append((lbl, val))
            self.p_items += [lbl, val]
        self.p_items.append(cv.create_line(L.CX1 + p(10), base + p(84),
                                           L.CX2 - p(10), base + p(84),
                                           fill=Theme.ROSE_BORD))
        self.p_items.append(cv.create_text(L.CX1 + p(10), base + p(98), anchor="w",
                                           font=Theme.f("mini"), fill=Theme.ROSE,
                                           text="CE QUE CETTE RÈGLE LAISSE PASSER"))
        self.p_analyse = []
        for i in range(5):
            lbl = cv.create_text(L.CX1 + p(10), base + p(118) + i * p(18),
                                 anchor="w", text="", font=Theme.f("mini"),
                                 fill=Theme.TXT3)
            val = cv.create_text(L.CX1 + p(86), base + p(118) + i * p(18),
                                 anchor="w", text="", width=L.CX2 - L.CX1 - p(96),
                                 font=Theme.f("petit"), fill=Theme.TXT2)
            self.p_analyse.append((lbl, val))
            self.p_items += [lbl, val]
        for it in self.p_items:
            cv.itemconfigure(it, state="hidden")

        # --- corbeille ---
        x1, y1, x2, y2 = L.CORB
        self.corb = rrect(cv, x1, y1, x2, y2, L.RAYON + p(3), fill=Theme.BLANC,
                          outline=Theme.ROSE_CLR, width=2, dash=(7, 5))
        self.corb_ico = cv.create_text(x1 + p(40), (y1 + y2) / 2,
                                       text=ico("🗑️", "✕"), font=Theme.f("ico"),
                                       fill=Theme.ROSE_CLR)
        self.corb_txt = cv.create_text(x1 + p(72), y1 + p(32), anchor="w",
                                       text="Supprimer une règle",
                                       font=Theme.f("h3"), fill=Theme.ROSE)
        # quotas : combien de regles a placer / a supprimer pour ce niveau
        self.q_corb = cv.create_text(x2 - p(14), y1 + p(32), anchor="e", text="",
                                     font=Theme.f("h3"), fill=Theme.TXT2)
        self.q_pol = cv.create_text(L.BX2 + p(2), p(12), anchor="e", text="",
                                    font=Theme.f("h3"), fill=Theme.TXT2)
        self.corb_sous = cv.create_text(x1 + p(72), y1 + p(54), anchor="w",
                                        width=x2 - x1 - p(84),
                                        font=Theme.f("petit"), fill=Theme.TXT3,
                                        text="glisse ici une règle qui ne doit "
                                             "pas exister")

        # --- bas de colonne ---
        self.lbl_prog = cv.create_text(L.CX1, L.BARRE[1] - p(13), anchor="w",
                                       text="", font=Theme.f("mini"),
                                       fill=Theme.TXT2)
        self.barre = Barre(self.moteur, cv, *L.BARRE)
        y1, y2 = L.PETITS
        milieu = (L.CX1 + L.CX2) / 2
        self.btn_indice = Bouton(cv, L.CX1, y1, milieu - p(3), y2, "Indice",
                                 self.indice, couleur=Theme.GRIS_CLR,
                                 texte_couleur=Theme.TXT2, police="mini", r=p(7))
        self.btn_annuler = Bouton(cv, milieu + p(3), y1, L.CX2, y2,
                                  "Annuler  Ctrl+Z", self.annuler,
                                  couleur=Theme.GRIS_CLR, texte_couleur=Theme.TXT2,
                                  police="mini", r=p(7))
        self.btn = Bouton(cv, *L.BOUTON, texte="Appliquer au pare-feu",
                          commande=self.verifier, couleur=Theme.ROSE)

        self.band_fond = rrect(cv, L.BX1, L.BH - p(56), L.BX2, L.BH - p(10),
                               L.RAYON, fill=Theme.ROSE_PALE, outline="",
                               state="hidden")
        self.band_txt = cv.create_text((L.BX1 + L.BX2) / 2, L.BH - p(33), text="",
                                       width=L.BX2 - L.BX1 - p(28),
                                       font=Theme.f("petit"), fill=Theme.TXT,
                                       state="hidden")
        self.job_band = None

    # ------------------------------------------------------------------ jeu
    def changer_niveau(self, niveau):
        """Change le jeu de regles (mode stress : un cran par manche) puis
        redistribue."""
        self.regles = NIVEAUX_FIREWALL[max(1, min(5, niveau))]
        self.utiles = [r for r in self.regles if not r.dangereuse]
        self.pieges = [r for r in self.regles if r.dangereuse]
        self.nouvelle_donne()

    def nouvelle_donne(self):
        for c in self.cartes.values():
            c.effacer()
        self.cartes, self.politique, self.jetees, self.historique = {}, [], [], []
        self.drag = self.cible = self.selection = None
        self.verrouille = False
        # le panneau d'analyse ne montre plus une regle de la donne precedente
        for it in self.p_items:
            self.cv.itemconfigure(it, state="hidden")
        self.cv.itemconfigure(self.p_vide, state="normal")
        self.btn.configurer(texte="Appliquer au pare-feu", couleur=Theme.ROSE,
                            actif=True, commande=self.verifier)
        ids = [r.id for r in self.regles]
        random.shuffle(ids)
        self.dispo = ids
        for i, rid in enumerate(ids):
            regle = next(r for r in self.regles if r.id == rid)
            c = Carte(self, regle)
            self.cartes[rid] = c
            c.dessiner(-L.CARD_W - L.p(20), self.y_slot(i))
            self.after(55 * i, lambda cc=c: cc.aller_a(L.AX1 + L.p(8), cc.y, .40))
        self.maj_zones()

    def y_slot(self, i):
        return L.ZY + i * L.PAS

    def index_trie(self, rid):
        """Ou une regle se range dans la politique : par portee, la plus
        precise en haut, la plus large en bas (a egalite : la priorite). Le
        visiteur ne choisit pas l'ordre, seulement quoi garder et quoi jeter.
        Dans les 5 niveaux, cet ordre est exactement l'ordre attendu."""
        cle = lambda r: (r.finesse, r.priorite)
        moi = cle(self.cartes[rid].r)
        return sum(1 for autre in self.politique if cle(self.cartes[autre].r) < moi)

    def liste_de(self, zone):
        return self.dispo if zone == "dispo" else self.politique

    def zone_de(self, rid):
        return "dispo" if rid in self.dispo else "politique"

    def placer(self, anime=True):
        trou_zone, trou_i = (self.cible if self.cible and self.cible[0] != "corbeille"
                             else (None, None))
        for nom, liste, x in (("dispo", self.dispo, L.AX1 + L.p(8)),
                              ("politique", self.politique, L.TLX)):
            decale = 0
            for i, rid in enumerate(liste):
                if trou_zone == nom and i == trou_i:
                    decale = 1
                c = self.cartes[rid]
                y = self.y_slot(i + decale)
                if anime:
                    c.aller_a(x, y, .18)
                else:
                    self.moteur.arreter(c.tag)
                    c.poser(x, y)
        self.maj_zones()

    def maj_zones(self):
        cv, p = self.cv, L.p
        cv.delete("noeud")
        n = len(self.politique)
        for i in range(n):
            y = self.y_slot(i) + L.CARD_H / 2
            c = self.cartes[self.politique[i]]
            couleur = (Theme.VERT if c.verdict == "ok" else
                       Theme.ROUGE if c.verdict == "ko" else Theme.ROSE)
            cv.create_oval(L.RAIL - p(10), y - p(10), L.RAIL + p(10), y + p(10),
                           fill=Theme.BLANC, outline=couleur, width=2, tags="noeud")
            cv.create_text(L.RAIL, y, text=str(i + 1), font=Theme.f("mini"),
                           fill=couleur, tags="noeud")
        cv.coords(self.rail, L.RAIL, L.ZY, L.RAIL,
                  max(L.ZY + p(20), self.y_slot(max(n - 1, 0)) + L.CARD_H / 2))
        cv.itemconfigure(self.vide_b, state="hidden" if n else "normal")
        cv.itemconfigure(self.vide_a, state="normal" if not self.dispo else "hidden",
                         text="Toutes les règles sont traitées.\n"
                              "Applique ta configuration →" if not self.dispo else "")
        total = len(self.regles)
        traitees = len(self.politique) + len(self.jetees)
        cv.itemconfigure(self.lbl_prog, text="%d / %d règles traitées"
                                             % (traitees, total))
        # quotas (le nombre seulement : ils ne disent pas QUELLE regle va ou)
        for item, n, besoin, nom in ((self.q_pol, len(self.politique), len(self.utiles),
                                      "Placées"),
                                     (self.q_corb, len(self.jetees), len(self.pieges),
                                      "Supprimées")):
            cv.itemconfigure(item, text="%s : %d / %d" % (nom, n, besoin),
                             fill=Theme.VERT_TXT if n == besoin else
                             (Theme.ROUGE_D if n > besoin else Theme.TXT2))
        if not self.verrouille:
            self.barre.aller_a(traitees / total if total else 0)
            reste = total - traitees
            self.btn.configurer(texte="Appliquer au pare-feu" if not reste
                                else "Appliquer  (%d de côté)" % reste)
        self.btn_annuler.configurer(actif=bool(self.historique))

    # --------------------------------------------------------------- panneau
    def selectionner(self, carte):
        if self.selection and self.selection is not carte:
            self.selection.selectionner(False)
        self.selection = carte
        carte.selectionner(True)
        cv, r = self.cv, carte.r
        cv.itemconfigure(self.p_vide, state="hidden")
        for it in self.p_items:
            cv.itemconfigure(it, state="normal")
        cv.itemconfigure(self.p_service, text=r.service)
        cv.itemconfigure(self.p_badge, fill=Theme.ACTION[r.action])
        cv.itemconfigure(self.p_badge_t, text=ACTION_FR[r.action])
        cv.itemconfigure(self.p_prio, text="portée : " + (
            "précise" if r.finesse <= .1 else "moyenne" if r.finesse < .5 else
            "large" if r.finesse < 1 else "totale"))
        for (lbl, val), (nom, valeur) in zip(
                self.p_champs, [("PROTOCOLE", r.proto), ("SOURCE", r.src),
                                ("DESTINATION", r.dst), ("PORT", r.port)]):
            cv.itemconfigure(lbl, text=nom)
            cv.itemconfigure(val, text=valeur)
        analyse = r.analyse()
        for i, (lbl, val) in enumerate(self.p_analyse):
            if i < len(analyse):
                cv.itemconfigure(lbl, text=analyse[i][0].upper())
                cv.itemconfigure(val, text=analyse[i][1],
                                 fill=Theme.AMBRE if analyse[i][0] == "Conséquence"
                                 else Theme.TXT2)
            else:
                cv.itemconfigure(lbl, text="")
                cv.itemconfigure(val, text="")

    def message(self, texte, couleur=None, duree=3200, fond=None):
        cv = self.cv
        cv.itemconfigure(self.band_fond, state="normal", fill=fond or Theme.ROSE_PALE)
        cv.itemconfigure(self.band_txt, state="normal", text=texte,
                         fill=couleur or Theme.TXT)
        cv.tag_raise(self.band_fond)
        cv.tag_raise(self.band_txt)
        if self.job_band:
            try:
                self.after_cancel(self.job_band)
            except Exception:
                pass
        self.job_band = self.after(duree, self.cacher_message)

    def cacher_message(self):
        self.cv.itemconfigure(self.band_fond, state="hidden")
        self.cv.itemconfigure(self.band_txt, state="hidden")

    # ---------------------------------------------------------- glisser-poser
    def prendre(self, carte, event):
        if self.verrouille or self.drag:
            return
        zone = self.zone_de(carte.r.id)
        liste = self.liste_de(zone)
        index = liste.index(carte.r.id)
        liste.remove(carte.r.id)
        self.moteur.arreter(carte.tag)
        carte.effacer_verdict()
        carte.soulever(True)
        self.drag = {"carte": carte, "zone": zone, "index": index,
                     "x": event.x, "y": event.y, "bouge": 0}
        self.cible = (zone, index)
        self.cv.configure(cursor="fleur")
        self.placer()
        self.fantome_a(self.cible)

    def annuler_drag(self):
        d = self.drag
        if not d:
            return
        self.drag = self.cible = None
        d["carte"].soulever(False)
        self.cv.configure(cursor="")
        self.cv.itemconfigure(self.fantome, state="hidden")
        self.liste_de(d["zone"]).insert(d["index"], d["carte"].r.id)
        self.placer()

    def glisser(self, event):
        d = self.drag
        if not d:
            return
        dx, dy = event.x - d["x"], event.y - d["y"]
        d["x"], d["y"] = event.x, event.y
        d["bouge"] += abs(dx) + abs(dy)
        c = d["carte"]
        self.cv.move(c.tag, dx, dy)
        c.x += dx
        c.y += dy
        nouvelle = self.zone_sous(event.x, event.y)
        if nouvelle != self.cible:
            self.cible = nouvelle
            self.surligner_corbeille(nouvelle[0] == "corbeille", not c.r.dangereuse)
            self.placer()
            self.fantome_a(nouvelle)

    def zone_sous(self, x, y):
        cx1, cy1, cx2, cy2 = L.CORB
        m = L.p(12)
        if cx1 - m <= x <= cx2 + m and cy1 - m <= y <= cy2 + m:
            return ("corbeille", 0)
        zone = "politique" if x >= L.BX1 - L.p(18) else "dispo"
        if zone == "politique" and self.drag:
            return (zone, self.index_trie(self.drag["carte"].r.id))
        i = int(round((y - L.ZY) / L.PAS))
        return (zone, max(0, min(len(self.liste_de(zone)), i)))

    def fantome_a(self, cible):
        if not cible or cible[0] != "politique":
            self.cv.itemconfigure(self.fantome, state="hidden")
            return
        y = self.y_slot(cible[1])
        self.cv.coords(self.fantome, *pts_rrect(L.TLX, y, L.TLX + L.CARD_W,
                                                y + L.CARD_H, L.RAYON))
        self.cv.itemconfigure(self.fantome, state="normal")
        self.cv.tag_raise(self.fantome)

    def surligner_corbeille(self, actif, refus=False):
        cv = self.cv
        couleur = Theme.AMBRE if (actif and refus) else (
            Theme.ROUGE if actif else Theme.ROSE_CLR)
        cv.itemconfigure(self.corb, width=3 if actif else 2, outline=couleur,
                         fill=Theme.ROUGE_FND if actif else Theme.BLANC)
        cv.itemconfigure(self.corb_ico, fill=couleur)
        cv.itemconfigure(self.corb_txt, fill=couleur,
                         text="Garder cette règle" if (actif and refus)
                         else "Supprimer une règle")
        cv.itemconfigure(self.corb_sous,
                         text="cette règle protège le réseau" if (actif and refus)
                         else ("lâche pour supprimer" if actif else
                               "glisse ici une règle qui ne doit pas exister"))

    def lacher(self, event):
        d = self.drag
        if not d:
            return
        self.drag = None
        c = d["carte"]
        c.soulever(False)
        self.cv.configure(cursor="")
        self.cv.itemconfigure(self.fantome, state="hidden")
        self.surligner_corbeille(False)
        cible = self.cible or (d["zone"], d["index"])
        self.cible = None

        if d["bouge"] < 6:                       # simple clic : inspection
            self.liste_de(d["zone"]).insert(d["index"], c.r.id)
            self.placer()
            self.selectionner(c)
            return
        if cible[0] == "corbeille":
            self.jeter(c, d["zone"], d["index"])
            return
        liste = self.liste_de(cible[0])
        position = (self.index_trie(c.r.id) if cible[0] == "politique"
                    else min(cible[1], len(liste)))
        liste.insert(position, c.r.id)
        self.historique.append((c.r.id, d["zone"], d["index"]))
        self.selectionner(c)
        self.placer()
        c.aller_a(L.AX1 + L.p(8) if cible[0] == "dispo" else L.TLX,
                  self.y_slot(liste.index(c.r.id)), .26, ease_ressort)

    def basculer(self, carte):
        """Double-clic : envoie la carte dans l'autre colonne, sans glisser."""
        if self.verrouille:
            return
        self.annuler_drag()
        rid = carte.r.id
        zone = self.zone_de(rid)
        origine = self.liste_de(zone)
        index = origine.index(rid)
        origine.remove(rid)
        if zone == "dispo":
            self.politique.insert(self.index_trie(rid), rid)
        else:
            self.dispo.append(rid)
        self.historique.append((rid, zone, index))
        self.selectionner(carte)
        self.placer()

    def annuler(self):
        if self.verrouille or not self.historique:
            return
        rid, zone, index = self.historique.pop()
        carte = self.cartes[rid]
        for liste in (self.dispo, self.politique):
            if rid in liste:
                liste.remove(rid)
        if rid in self.jetees:
            self.jetees.remove(rid)
            carte.dessiner(L.CORB[0], L.CORB[1])
        cible = self.liste_de(zone)
        cible.insert(self.index_trie(rid) if zone == "politique"
                     else min(index, len(cible)), rid)
        self.placer()
        self.message("Action annulée.", Theme.TXT2, 1500)

    # ------------------------------------------------------------ corbeille
    def jeter(self, carte, zone, index):
        liste = self.liste_de(zone)
        if not carte.r.dangereuse:
            liste.insert(index, carte.r.id)
            self.placer()
            carte.aller_a(L.AX1 + L.p(8) if zone == "dispo" else L.TLX,
                          self.y_slot(liste.index(carte.r.id)), .22,
                          fin=carte.secouer)
            carte.marquer("ko")
            self.after(1100, carte.effacer_verdict)
            self.message("« %s » protège le réseau : elle doit rester dans la "
                         "politique." % carte.r.service, Theme.AMBRE, 3400,
                         Theme.AMBRE_FND)
            if self.on_error:
                self.on_error("Règle utile jetée")
            return

        self.jetees.append(carte.r.id)
        self.historique.append((carte.r.id, zone, index))
        cx, cy = (L.CORB[0] + L.CORB[2]) / 2, (L.CORB[1] + L.CORB[3]) / 2
        x0, y0 = carte.x, carte.y

        def maj(t):
            carte.poser(x0 + (cx - L.CARD_W / 2 - x0) * t,
                        y0 + (cy - L.CARD_H / 2 - y0) * t)
            self.cv.scale(carte.tag, carte.x + L.CARD_W / 2,
                          carte.y + L.CARD_H / 2, .93, .93)

        def fin():
            carte.effacer()
            self.particules.gerbe(cx, cy, Theme.ROSE, 18)
            self.secouer_corbeille()

        self.moteur.animer(.34, maj, fin=fin, cle=carte.tag)
        if self.selection is carte:
            self.selection = None
        self.placer()
        self.message("Bien vu. " + carte.r.danger, Theme.VERT_TXT, 5000,
                     Theme.VERT_FOND)

    def secouer_corbeille(self):
        items = [self.corb, self.corb_ico, self.corb_txt, self.corb_sous]
        etat = {"x": 0.0}

        def maj(t):
            cible = math.sin(t * math.pi * 4) * L.p(6) * (1 - t)
            for it in items:
                self.cv.move(it, cible - etat["x"], 0)
            etat["x"] = cible

        self.moteur.animer(.4, maj, courbe=lineaire, cle="corbeille")

    # --------------------------------------------------------------- indice
    def indice(self):
        if self.verrouille:
            return
        piege = next((rid for rid in self.politique
                      if self.cartes[rid].r.dangereuse), None)
        if piege:
            self.cartes[piege].clignoter()
            self.surligner_corbeille(True)
            self.after(1300, lambda: self.surligner_corbeille(False))
            self.message("Cette règle n'a rien à faire dans la politique : "
                         "regarde ce qu'elle laisse passer.", Theme.AMBRE, 4000,
                         Theme.AMBRE_FND)
            return
        oubli = next((rid for rid in self.dispo
                      if not self.cartes[rid].r.dangereuse), None)
        if oubli:
            self.cartes[oubli].clignoter()
            self.message("« %s » protège le réseau : glisse-la dans la politique."
                         % self.cartes[oubli].r.service, Theme.AMBRE, 4000,
                         Theme.AMBRE_FND)
            return
        piege = next((rid for rid in self.dispo
                      if self.cartes[rid].r.dangereuse), None)
        if piege:
            self.cartes[piege].clignoter()
            self.message("Une règle qui AUTORISE tout le monde, partout : "
                         "elle va à la corbeille.", Theme.AMBRE, 4000,
                         Theme.AMBRE_FND)
            return
        self.message("Tout est en place : applique la configuration.",
                     Theme.VERT_TXT, 2500, Theme.VERT_FOND)

    # --------------------------------------------------------- verification
    def rang(self, r):
        return r.rang if SENS_PRECIS_DABORD else len(self.utiles) + 1 - r.rang

    def _decalage(self, i):
        return sum(1 for rid in self.politique[:i] if self.cartes[rid].r.dangereuse)

    def bien_place(self, i, carte):
        return (not carte.r.dangereuse
                and self.rang(carte.r) == i + 1 - self._decalage(i))

    def verifier(self):
        if self.verrouille:
            return
        dangers = [self.cartes[r] for r in self.politique
                   if self.cartes[r].r.dangereuse]
        oublis = [self.cartes[r] for r in self.dispo
                  if not self.cartes[r].r.dangereuse]
        mauvais = []
        for i, rid in enumerate(self.politique):
            c = self.cartes[rid]
            if c.r.dangereuse:
                c.marquer("ko")
                continue
            if self.bien_place(i, c):
                c.marquer("ok")
            else:
                c.marquer("ko")
                mauvais.append(c)
        self.maj_zones()

        if not (dangers or oublis or mauvais):
            self.verrouille = True
            self.btn.configurer(texte="Envoi au pare-feu…", actif=False)
            self.message("Politique cohérente. Application des règles sur le "
                         "serveur…", Theme.VERT_TXT, 4000, Theme.VERT_FOND)
            if self.on_valider:
                self.on_valider()
            return

        for j, c in enumerate(mauvais):
            self.after(80 * j, c.secouer)
        if dangers:
            self.surligner_corbeille(True)
            self.after(1200, lambda: self.surligner_corbeille(False))

        def pl(n, texte):
            return str(n) + " " + texte.replace("~", "s" if n > 1 else "")

        bouts = []
        if dangers:
            bouts.append(pl(len(dangers), "règle~ dangereuse~ encore active~"))
        if oublis:
            bouts.append(pl(len(oublis), "règle~ laissée~ de côté"))
        if mauvais:
            bouts.append(pl(len(mauvais), "mal ordonnée~"))
        self.message("Configuration incomplète : " + ", ".join(bouts)
                     + ". Les cartes vertes sont bien placées.", Theme.ROUGE_D,
                     5000, Theme.ROUGE_FND)
        self.after(2600, self.nettoyer_verdicts)
        if self.on_error:
            self.on_error("Configuration du pare-feu incorrecte")

    def nettoyer_verdicts(self):
        if self.verrouille:
            return
        for c in self.cartes.values():
            if c.verdict and c.visible:
                c.effacer_verdict()
        self.maj_zones()

    # ------------------------------------------------ retours de l'application
    def succes(self, nb_regles):
        """Appele par l'application quand PowerShell a repondu OK."""
        self.verrouille = True
        self.barre.aller_a(1.0, Theme.VERT)
        self.btn.configurer(texte="✓  Pare-feu actif", couleur=Theme.VERT,
                            actif=False)
        self.message("%d règles créées sur le serveur, pare-feu allumé !"
                     % nb_regles, Theme.VERT_TXT, 6000, Theme.VERT_FOND)
        for j, rid in enumerate(self.politique):
            self.after(80 * j, lambda i=j: self.particules.gerbe(
                L.RAIL, self.y_slot(i) + L.CARD_H / 2, Theme.VERT, 7, .6))
        self.after(200, lambda: self.particules.confettis(L.BX1, L.BX2))

    def echec_systeme(self, erreur):
        """Appele si PowerShell a echoue : on redonne la main au joueur."""
        self.verrouille = False
        self.btn.configurer(texte="Appliquer au pare-feu", actif=True)
        self.message("Le serveur a refusé : " + erreur[:90], Theme.ROUGE_D, 6000,
                     Theme.ROUGE_FND)


# =============================================================================
#  9. APPLICATION
# =============================================================================
class App(tk.Tk):

    def __init__(self):
        super().__init__()
        self.withdraw()
        self.title("CEJEF — Division Technique — The Last Firewall")
        self.configure(bg=Theme.FOND)
        self.resizable(False, False)
        L.calculer(self.winfo_screenwidth(), self.winfo_screenheight(),
                   plein=PLEIN_ECRAN)
        if PLEIN_ECRAN:
            self.attributes("-fullscreen", True)
        Theme.EMOJI = self._test_emoji()
        Theme.init_polices()
        verifier_coherence()

        self.moteur = Moteur(self, fps=25 if BUREAU_DISTANCE else IMAGES_SECONDE)

        # --- etat de la partie ---
        self.taches = {k: False for k in MISSIONS}
        self.taches_prev = dict(self.taches)
        self.score, self.temps, self.vies = 0, DUREE, VIES_MAX
        self.en_cours = False
        self.job_timer = self.job_piege = self.job_poll = None
        self.job_toast = self.job_pulse = self.job_accueil = None
        self.popup = None
        self.retours = queue.Queue()    # resultats des threads -> interface
        self.after(100, self._vider_retours)
        self.id_partie = 0              # change a chaque partie (resultats perimes)
        self.intro = None               # ecran d'explication ouvert
        self.en_pause = False           # chrono et fenetres arretes
        self.intros_vues = set()        # explications deja montrees (par partie)
        self.popups_avant_vrai = random.randint(3, 5)
        self.popup_vrai = False
        self.peut_voter = True          # redevient vrai a chaque fin de partie
        self.points_donnes = set()      # missions deja payees dans cette partie
        self.cables_valides = False
        self.mode = "classique"
        self.manche = 1
        self.debut_partie = time.time()
        self.derniere_partie = (None, None)   # (score, cause) pour le contexte du vote
        self.dernier_piege = -1
        self.cables, self.selection_noeud = set(), None
        self.ecran_courant = "home"
        self.choix_droits = {}

        self.cadre = tk.Frame(self, bg=Theme.BLANC, highlightbackground="#c9c9d2",
                              highlightthickness=1)
        self.cadre.pack(fill="both", expand=True, padx=L.p(12), pady=L.p(12))

        self._entete()
        self._corps()
        self._panneau_quetes()
        self._ecrans()
        self.toast_cv = tk.Canvas(self.cadre, height=L.p(36), bg=Theme.BLANC,
                                  highlightthickness=0)

        self.bind("<Escape>", lambda e: self.montrer("home"))
        self.bind("<F11>", lambda e: self._plein_ecran())
        self.bind("<Control-z>", lambda e: self._ctrl_z())
        self.protocol("WM_DELETE_WINDOW", self._quitter)

        self.maj_taches()
        self.maj_hud()
        self.ecran_demarrage()
        self.after(60, self._afficher)
        # la machine est preparee pendant que l'accueil s'affiche
        self.reset_en_cours, self.apres_reset = False, []
        self.after(300, self.lancer_reset)
        self.horloges = getattr(self, "horloges", {})
        self.after(1000, self._maj_horloges)

    def _test_emoji(self):
        """Certains Tcl/Tk plantent sur les emoji : on verifie avant d'en mettre."""
        try:
            t = tk.Label(self, text="\U0001F9F1")
            t.destroy()
            return True
        except Exception:
            return False

    def _afficher(self):
        self.update_idletasks()
        x = (self.winfo_screenwidth() - self.winfo_width()) // 2
        y = max(0, (self.winfo_screenheight() - self.winfo_height()) // 2 - 20)
        self.geometry("+%d+%d" % (x, y))
        self.deiconify()

    def bouton_indice(self, parent, indices, label, fond=None, grand=False):
        """Le bouton « Indice », commun a tous les mini-jeux. Chaque clic
        DEROULE un indice de plus dans `label` (les precedents restent
        affiches, numerotes). Quand tout est sorti, le bouton sert a masquer
        / revoir la liste. Remise a zero par .reset()."""
        fond = fond or Theme.BLANC
        fond_lbl = label.cget("bg")
        etat = {"n": 0, "visible": True, "jeton": 0}
        total = len(indices)

        def texte(n, partiel=None):
            lignes = []
            for i in range(n):
                t = indices[i] if partiel is None or i < n - 1 else partiel
                lignes.append("%s%d. %s" % (ico("💡 "), i + 1, t))
            return "\n".join(lignes)

        def afficher(n, anime=False):
            if not n or not etat["visible"]:
                label.configure(text="", bg=fond_lbl, padx=0, pady=0)
                return
            label.configure(bg=Theme.AMBRE_FND, fg="#7a5c00", padx=L.p(10),
                            pady=L.p(6), justify="left", anchor="w")
            label.configure(text=texte(n))      # le texte, tout de suite
            if not anime:
                return
            # un petit flash jaune vif sur le nouvel indice, puis la couleur normale
            etat["jeton"] += 1
            jeton = etat["jeton"]
            label.configure(bg="#ffe58a")

            def eteindre():
                if jeton == etat["jeton"]:
                    try:
                        label.configure(bg=Theme.AMBRE_FND)
                    except tk.TclError:
                        pass

            self.after(350, eteindre)

        def maj_bouton():
            reste = total - etat["n"]
            if etat["n"] == 0:
                b.configurer(texte=ico("💡 ") + "Indice ▾", actif=True)
            elif reste:
                b.configurer(texte="Indice suivant ▾ (%d)" % reste, actif=True)
            else:
                b.configurer(texte="Masquer les indices ▴" if etat["visible"]
                             else "Revoir les indices ▾", actif=True)

        def clic():
            if etat["n"] < total:
                etat["n"] += 1
                etat["visible"] = True
                afficher(etat["n"], anime=True)
                try:
                    TEMOIN.evenement("Indice demandé (%d/%d)" % (etat["n"], total))
                except Exception:
                    pass
            else:
                etat["visible"] = not etat["visible"]
                afficher(etat["n"])
            maj_bouton()
            try:
                label.update_idletasks()        # visible immediatement, meme si le PC rame
            except tk.TclError:
                pass

        b = BoutonWidget(parent, "Indice", clic, fond, couleur=Theme.AMBRE,
                         texte_couleur=Theme.BLANC, police="h3" if grand else "petit",
                         padx=L.p(20 if grand else 14), pady=L.p(10 if grand else 7))

        def reset():
            etat.update(n=0, visible=True)
            etat["jeton"] += 1
            afficher(0)
            maj_bouton()

        b.reset = reset
        maj_bouton()
        return b

    def _plein_ecran(self):
        """F11 : bascule plein ecran / fenetre (l'echelle, elle, ne change pas)."""
        plein = not self.attributes("-fullscreen")
        self.attributes("-fullscreen", plein)
        if not plein:
            self.after(50, self._afficher)

    def _ctrl_z(self):
        """Ctrl+Z n'a de sens que sur le plateau du pare-feu."""
        if self.ecran_courant == "firewall":
            self.plateau.annuler()

    # =====================================================================
    #  BANDEAU
    # =====================================================================
    def _entete(self):
        p = L.p
        h = tk.Frame(self.cadre, bg=Theme.BLANC)
        h.pack(side="top", fill="x", padx=p(22), pady=p(10))
        tk.Frame(self.cadre, bg=Theme.BORD, height=1).pack(side="top", fill="x")

        marque = tk.Frame(h, bg=Theme.BLANC, cursor="hand2")
        marque.pack(side="left")
        barres = tk.Canvas(marque, width=p(33), height=p(30), bg=Theme.BLANC,
                           highlightthickness=0)
        barres.pack(side="left", padx=(0, p(10)))
        for i, (ht, c) in enumerate([(16, "#333333"), (24, Theme.ROSE),
                                     (20, "#333333"), (28, "#555555")]):
            barres.create_rectangle(i * p(9), p(29 - ht), i * p(9) + p(6), p(29),
                                    fill=c, outline="")
        txt = tk.Frame(marque, bg=Theme.BLANC)
        txt.pack(side="left")
        tk.Label(txt, text="CEJEF", bg=Theme.BLANC, fg=Theme.TXT,
                 font=Theme.f("logo")).pack(anchor="w")
        tk.Label(txt, text="DIVISION TECHNIQUE", bg=Theme.BLANC, fg=Theme.ROSE,
                 font=Theme.f("logo2")).pack(anchor="w")
        for w in [marque, barres, txt] + list(txt.winfo_children()):
            w.bind("<Button-1>", lambda e: self.montrer("home"))

        droite = tk.Frame(h, bg=Theme.BLANC)
        droite.pack(side="right")
        self.p_timer = Pilule(droite, Theme.BLANC)
        self.p_timer.pack(side="left", padx=p(3))
        self.p_score = Pilule(droite, Theme.BLANC)
        self.p_score.pack(side="left", padx=p(3))
        self.p_vies = Pilule(droite, Theme.BLANC)
        self.p_vies.pack(side="left", padx=p(3))

        maison = tk.Canvas(droite, width=p(30), height=p(30), bg=Theme.BLANC,
                           highlightthickness=0, cursor="hand2")
        maison.pack(side="left", padx=(p(16), p(6)))
        maison.create_line(p(4), p(15), p(15), p(5), p(26), p(15), fill="#333333",
                           width=2)
        maison.create_line(p(7), p(14), p(7), p(25), p(23), p(25), p(23), p(14),
                           fill="#333333", width=2)
        maison.bind("<Button-1>", lambda e: self.montrer("home"))

        self.burger = tk.Canvas(droite, width=p(42), height=p(34), bg=Theme.BLANC,
                                highlightthickness=0, cursor="hand2")
        self.burger.pack(side="left")
        for i in range(3):
            self.burger.create_rectangle(p(2), p(7 + i * 9), p(30), p(10 + i * 9),
                                         fill="#333333", outline="")
        self.badge = self.burger.create_oval(p(24), 0, p(42), p(18),
                                             fill=Theme.ROUGE, outline="")
        self.badge_txt = self.burger.create_text(p(33), p(9), text="5",
                                                 fill=Theme.BLANC,
                                                 font=Theme.f("mini"))
        self.burger.bind("<Button-1>", lambda e: self.basculer_quetes())

    # =====================================================================
    #  CORPS ET TIROIR DES QUETES
    # =====================================================================
    def _corps(self):
        self.contenu = tk.Frame(self.cadre, bg=Theme.BLANC)
        self.contenu.pack(fill="both", expand=True)
        self.zone = tk.Frame(self.contenu, bg=Theme.BLANC, width=L.ZW,
                             height=L.ZH)
        self.zone.pack(fill="both", expand=True)
        self.zone.pack_propagate(False)
        self.zone.grid_rowconfigure(0, weight=1)
        self.zone.grid_columnconfigure(0, weight=1)
        self.voile = tk.Canvas(self.contenu, bg=Theme.BLANC, highlightthickness=0)
        self.voile.bind("<Button-1>", lambda e: self.fermer_quetes())

    def _panneau_quetes(self):
        p = L.p
        self.panneau = tk.Frame(self.contenu, bg=Theme.BLANC,
                                highlightbackground=Theme.BORD, highlightthickness=1)
        self.panneau_ouvert = False
        self.panneau_x = L.PANNEAU_W

        tete = tk.Frame(self.panneau, bg=Theme.SOMBRE)
        tete.pack(fill="x")
        tk.Label(tete, text="MES QUÊTES", bg=Theme.SOMBRE, fg=Theme.BLANC,
                 font=Theme.f("h2")).pack(side="left", padx=p(18), pady=p(14))
        fermer = tk.Label(tete, text="✕", bg=Theme.SOMBRE, fg=Theme.BLANC,
                          font=Theme.f("h2"), cursor="hand2")
        fermer.pack(side="right", padx=p(16))
        fermer.bind("<Button-1>", lambda e: self.fermer_quetes())

        corps = tk.Frame(self.panneau, bg=Theme.BLANC)
        corps.pack(fill="both", expand=True, padx=p(16), pady=p(12))
        self.lignes_taches = {}
        for k in MISSIONS:
            f = tk.Frame(corps, bg=Theme.BLANC)
            f.pack(fill="x")
            etat = tk.Label(f, text="", bg=Theme.BLANC, fg=Theme.ROUGE,
                            font=Theme.f("base"), width=3)
            etat.pack(side="left")
            lbl = tk.Label(f, text=LIBELLE_TACHE[k], bg=Theme.BLANC, fg=Theme.TXT,
                           font=Theme.f("petit"), wraplength=p(235),
                           justify="left", anchor="w")
            lbl.pack(side="left", fill="x", expand=True, pady=p(10))
            tk.Frame(corps, bg="#eeeeee", height=1).pack(fill="x")
            self.lignes_taches[k] = (etat, lbl)
        self.lbl_progres = tk.Label(corps, text="", bg=Theme.BLANC, fg=Theme.TXT2,
                                    font=Theme.f("petit"))
        self.lbl_progres.pack(pady=p(14))
        self.banniere = tk.Label(corps, text="", bg=Theme.VERT_FOND,
                                 fg=Theme.VERT_TXT, font=Theme.f("h3"),
                                 wraplength=p(240), padx=p(12), pady=p(12))
        # tout en bas : retour a l'ecran d'accueil (avec confirmation, la
        # partie en cours est abandonnee)
        bas = tk.Frame(corps, bg=Theme.BLANC)
        bas.pack(side="bottom", fill="x", pady=(p(4), p(6)))
        self.btn_quitter_partie = BoutonWidget(
            bas, ico("🏠 ") + "Retour à l'accueil", self._demander_accueil,
            Theme.BLANC, couleur=Theme.SOMBRE, police="h3", largeur=p(296))
        self.btn_quitter_partie.pack()
        self.confirm_accueil = tk.Frame(bas, bg=Theme.ROUGE_FND,
                                        highlightthickness=1,
                                        highlightbackground=Theme.ROUGE)
        tk.Label(self.confirm_accueil, text="Quitter la partie ? Elle ne sera "
                                            "pas enregistrée.",
                 bg=Theme.ROUGE_FND, fg=Theme.ROUGE_D, font=Theme.f("petit"),
                 wraplength=p(270)).pack(padx=p(10), pady=(p(8), p(6)))
        choix = tk.Frame(self.confirm_accueil, bg=Theme.ROUGE_FND)
        choix.pack(pady=(0, p(10)))
        BoutonWidget(choix, "Oui, quitter", self.quitter_vers_accueil,
                     Theme.ROUGE_FND, couleur=Theme.ROUGE_D, police="petit",
                     padx=p(14), pady=p(7)).pack(side="left", padx=p(4))
        BoutonWidget(choix, "Non, je continue", self._annuler_accueil,
                     Theme.ROUGE_FND, couleur=Theme.GRIS_CLR,
                     texte_couleur=Theme.TXT, police="petit", padx=p(14),
                     pady=p(7)).pack(side="left", padx=p(4))
        tk.Label(corps, text=ico("ℹ️ ") + "Information : les actions du jeu "
                             "modifient\nvraiment cette machine.", bg=Theme.BLANC, fg=Theme.TXT3,
                 font=Theme.f("petit"), justify="left").pack(side="bottom",
                                                             anchor="w", pady=p(8))

    def _demander_accueil(self):
        """1er clic sur « Retour a l'accueil » : on demande confirmation."""
        self.btn_quitter_partie.pack_forget()
        self.confirm_accueil.pack(fill="x")

    def _annuler_accueil(self):
        self.confirm_accueil.pack_forget()
        self.btn_quitter_partie.pack()

    def quitter_vers_accueil(self):
        """Abandonne la partie en cours et revient a l'ecran d'accueil
        (Jouer / Classement / Quitter). Rien n'est enregistre ; la machine
        est remise a zero tout de suite."""
        global SIMULATION
        self._annuler_accueil()
        self.fermer_quetes()
        if not self.en_cours:
            return
        self.en_cours = False
        for job in ("job_timer", "job_piege", "job_poll", "job_pulse"):
            if getattr(self, job, None):
                try:
                    self.after_cancel(getattr(self, job))
                except Exception:
                    pass
                setattr(self, job, None)
        self.fermer_intro()
        self.fermer_piege()
        SIMULATION = False
        TEMOIN.evenement("Partie abandonnée — retour à l'accueil")
        self.publier_partie()
        self.lancer_reset()
        self.ecran_demarrage()

    def basculer_quetes(self):
        self.fermer_quetes() if self.panneau_ouvert else self.ouvrir_quetes()

    def ouvrir_quetes(self):
        if self.panneau_ouvert:
            return
        self._annuler_accueil()
        self.panneau_ouvert = True
        self.voile.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.voile.delete("all")
        self.voile.create_rectangle(0, 0, 4000, 4000, fill="#000000",
                                    stipple="gray25", outline="")
        self.panneau.place(relx=1.0, y=0, x=self.panneau_x, relheight=1,
                           width=L.PANNEAU_W, anchor="ne")
        self.panneau.lift()
        self._glisser_panneau(0)

    def fermer_quetes(self):
        if not self.panneau_ouvert:
            return
        self.panneau_ouvert = False
        self._glisser_panneau(L.PANNEAU_W)

    def _glisser_panneau(self, cible):
        depart = self.panneau_x

        def maj(t):
            self.panneau_x = depart + (cible - depart) * t
            try:
                self.panneau.place_configure(x=int(self.panneau_x))
            except tk.TclError:
                pass

        def fin():
            if cible >= L.PANNEAU_W:
                self.panneau.place_forget()
                self.voile.place_forget()

        self.moteur.animer(.26, maj, fin=fin, cle="panneau")

    # =====================================================================
    #  LES ECRANS
    # =====================================================================
    def _ecrans(self):
        self.ecrans = {}
        for nom, constructeur in (("home", self._ecran_home),
                                  ("firewall", self._ecran_firewall),
                                  ("carte", self._ecran_carte),
                                  ("composants", self._ecran_composants),
                                  ("distant", self._ecran_distant),
                                  ("ntfs", self._ecran_ntfs),
                                  ("apps", self._ecran_apps)):
            f = tk.Frame(self.zone, bg=Theme.BLANC)
            f.grid(row=0, column=0, sticky="nsew")
            self.ecrans[nom] = f
            constructeur(f)
        self.montrer("home")

    def montrer(self, nom):
        if self.intro is not None:
            self.fermer_intro()
        self.ecran_courant = nom
        f = self.ecrans[nom]
        f.tkraise()
        # Les 7 ecrans sont empiles dans la meme case. On « re-pose » celui
        # qu'on affiche : il est retire puis remis, ce qui oblige Windows a
        # repeindre TOUS ses elements. Sans cela, une partie de l'ecran
        # (colonne de droite du jeu virus...) pouvait rester blanche.
        try:
            f.grid_remove()
            f.grid()
        except tk.TclError:
            pass
        self.fermer_quetes()
        if self.en_cours and nom in INTROS and nom not in self.intros_vues:
            self.intros_vues.add(nom)
            self.montrer_intro(nom)

    # ------------------------------------------------ explication d'un jeu
    def montrer_intro(self, cle):
        """Ecran « comment on joue », fait pour des enfants : un titre, une
        phrase, trois etapes en images, une astuce. Chrono et fenetres
        surprises sont en pause tant qu'il est ouvert."""
        if self.intro is not None:
            return
        p = L.p
        self.en_pause = True
        if self.popup is not None:
            try:
                self.popup.withdraw()
            except tk.TclError:
                pass
        emo, titre, but, etapes, astuce = INTROS[cle]
        fond = tk.Frame(self.cadre, bg="#1a0219")
        fond.place(relx=0, rely=0, relwidth=1, relheight=1)
        carte = tk.Frame(fond, bg=Theme.BLANC, highlightbackground=Theme.ROSE,
                         highlightthickness=3)
        carte.place(relx=.5, rely=.5, anchor="center")

        # bandeau de couleur : grosse image + titre
        tete = tk.Frame(carte, bg=Theme.ROSE)
        tete.pack(fill="x")
        ligne = tk.Frame(tete, bg=Theme.ROSE)
        ligne.pack(pady=p(14))
        if Theme.EMOJI:
            tk.Label(ligne, text=emo, bg=Theme.ROSE, font=Theme.f("ico2")).pack(
                side="left", padx=(0, p(12)))
        tk.Label(ligne, text=titre, bg=Theme.ROSE, fg=Theme.BLANC,
                 font=Theme.f("score")).pack(side="left")

        corps = tk.Frame(carte, bg=Theme.BLANC)
        corps.pack(padx=p(36), pady=(p(18), p(22)))
        tk.Label(corps, text=but, bg=Theme.BLANC, fg=Theme.TXT, font=Theme.f("h2"),
                 wraplength=p(560), justify="center").pack()

        # les etapes, cote a cote, chacune dans sa bulle
        rangee = tk.Frame(corps, bg=Theme.BLANC)
        rangee.pack(pady=(p(18), 0))
        for i, (ic, texte) in enumerate(etapes):
            bulle = tk.Frame(rangee, bg=Theme.ROSE_FOND, highlightthickness=1,
                             highlightbackground=Theme.ROSE_BORD, width=p(178),
                             height=p(128))
            bulle.pack(side="left", padx=p(6))
            bulle.pack_propagate(False)
            tk.Label(bulle, text=str(i + 1), bg=Theme.ROSE, fg=Theme.BLANC,
                     font=Theme.f("h3"), width=2).pack(pady=(p(8), 0))
            if Theme.EMOJI:
                tk.Label(bulle, text=ic, bg=Theme.ROSE_FOND,
                         font=Theme.f("ico")).pack(pady=(p(2), 0))
            tk.Label(bulle, text=texte, bg=Theme.ROSE_FOND, fg=Theme.TXT,
                     font=Theme.f("base"), wraplength=p(158),
                     justify="center").pack(pady=(p(4), p(6)))

        # l'astuce
        bulle = tk.Frame(corps, bg=Theme.AMBRE_FND, highlightthickness=1,
                         highlightbackground="#f0dca0")
        bulle.pack(fill="x", pady=(p(16), 0))
        if cle == "firewall":
            self._legende_portee(bulle)
        else:
            tk.Label(bulle, text=ico("💡  ") + astuce, bg=Theme.AMBRE_FND,
                     fg="#7a5c00", font=Theme.f("h3"), wraplength=p(540),
                     justify="center").pack(padx=p(14), pady=p(10))

        BoutonWidget(corps, "C'est parti !", self.fermer_intro, Theme.BLANC,
                     couleur=Theme.VERT, police="h2", padx=p(40),
                     pady=p(13)).pack(pady=(p(18), 0))
        if self.mode != "libre":
            tk.Label(corps, text="⏸  Le chrono t'attend.", bg=Theme.BLANC,
                     fg=Theme.TXT3, font=Theme.f("petit")).pack(pady=(p(6), 0))
        self.intro = fond
        self.bind("<Return>", lambda e: self.fermer_intro())

    def _legende_portee(self, parent):
        """Deux barres d'exemple : ce que veut dire la portee."""
        p = L.p
        cv = tk.Canvas(parent, width=p(420), height=p(64), bg=Theme.AMBRE_FND,
                       highlightthickness=0)
        cv.pack(pady=p(6))
        for i, (part, texte, couleur) in enumerate([
                (.08, "barre courte = un seul ordi", Theme.VERT),
                (1.0, "barre pleine = tout le monde", Theme.ROUGE)]):
            y = p(14) + i * p(28)
            cv.create_line(p(10), y, p(90), y, fill=Theme.RAIL, width=p(7),
                           capstyle="round")
            cv.create_line(p(10), y, p(10) + p(80) * part, y, fill=couleur,
                           width=p(7), capstyle="round")
            cv.create_text(p(108), y, text=texte, anchor="w",
                           font=Theme.f("h3"), fill="#7a5c00")

    def fermer_intro(self):
        if self.intro is None:
            return
        try:
            self.intro.destroy()
        except tk.TclError:
            pass
        self.intro = None
        self.en_pause = False
        self.unbind("<Return>")
        if self.popup is not None:
            try:
                self.popup.deiconify()
                self.popup.lift()
            except tk.TclError:
                pass

    # ------------------------------------------------------------- accueil
    def _ecran_home(self, f):
        p = L.p
        centre = tk.Frame(f, bg=Theme.BLANC)
        centre.place(relx=.5, rely=.5, anchor="center")
        tk.Label(centre, text="Tableau de bord de l'administrateur",
                 bg=Theme.BLANC, fg=Theme.TXT,
                 font=Theme.f("titre")).pack(pady=(0, p(4)))
        tk.Label(centre, text="Six missions, six minutes. Le réseau est entre "
                              "tes mains.", bg=Theme.BLANC, fg=Theme.TXT2,
                 font=Theme.f("petit")).pack(pady=(0, p(20)))
        grille = tk.Frame(centre, bg=Theme.BLANC)
        grille.pack()
        tuiles = [("🧱", "FW", "Pare-feu", "firewall", "firewall"),
                  ("🌐", "DNS", "Carte réseau", "carte", "dns"),
                  ("🔌", "CBL", "Composants", "composants", "cables"),
                  ("🦠", "VIR", "Nettoyer un PC", "distant", "malware"),
                  ("🔐", "ACL", "Droits du dossier", "ntfs", "ntfs"),
                  ("💻", "APP", "Portail d'applis", "apps", "apps")]
        self.tuiles = {}
        for i, (emo, repli, label, cible, tache) in enumerate(tuiles):
            self.tuiles[tache] = self._tuile(grille, ico(emo, repli), label, cible)
            self.tuiles[tache].grid(row=i // 3, column=i % 3, padx=p(8), pady=p(8))
        BoutonWidget(centre, ico("📋 ") + "Voir mes quêtes", self.ouvrir_quetes,
                     Theme.BLANC, couleur=Theme.ROSE,
                     police="h3").pack(pady=(p(20), 0))

    def _tuile(self, parent, icone, label, cible):
        p = L.p
        c = tk.Canvas(parent, width=p(232), height=p(124), bg=Theme.BLANC,
                      highlightthickness=0, cursor="hand2")
        c.forme = rrect(c, 1, 1, p(231), p(123), L.RAYON, fill=Theme.ROSE_FOND,
                        outline=Theme.ROSE_BORD)
        c.create_text(p(116), p(46), text=icone, font=Theme.f("ico2"), fill=Theme.TXT)
        c.create_text(p(116), p(92), text=label, font=Theme.f("h3"), fill=Theme.TXT)
        c.coche = c.create_text(p(210), p(24), text="", font=Theme.f("h3"),
                                fill=Theme.VERT)
        c.bind("<Enter>", lambda e: c.itemconfigure(c.forme, fill=Theme.ROSE_PALE,
                                                    outline=Theme.ROSE))
        c.bind("<Leave>", lambda e: c.itemconfigure(c.forme, fill=Theme.ROSE_FOND,
                                                    outline=Theme.ROSE_BORD))
        c.bind("<Button-1>", lambda e: self.montrer(cible))
        return c

    # ------------------------------------------------- mission 1 : pare-feu
    def _ecran_firewall(self, f):
        self.plateau = PlateauFirewall(f, self.moteur,
                                       on_valider=self.appliquer_firewall,
                                       on_error=self.erreur)
        self.plateau.pack(fill="both", expand=True)

    def appliquer_firewall(self):
        """Le plateau est correct : on execute les vraies commandes."""
        def fini(res):
            if res.get("error"):
                self.plateau.echec_systeme(res["error"])
                return
            self.plateau.succes(res["regles"])
            self.taches["firewall"] = True
            TEMOIN.evenement("Pare-feu activé — %d règles créées sur le serveur"
                             % res["regles"])
            self.maj_taches()

        self.en_fond(action_firewall_rules, fini)

    # --------------------------------------------- mission 2 : carte reseau
    def _ecran_carte(self, f):
        p = L.p
        bloc = tk.Frame(f, bg=Theme.BLANC)
        bloc.place(relx=.5, rely=.5, anchor="center")
        centre = tk.Frame(bloc, bg=Theme.BLANC)
        centre.pack(side="left", anchor="n")
        # colonne de droite : l'explication du DNS, puis l'indice dessous
        droite = tk.Frame(bloc, bg=Theme.BLANC)
        droite.pack(side="left", anchor="n", padx=(p(28), 0), pady=(p(40), 0))
        self._memo_dns(droite).pack(fill="x")
        tk.Label(centre, text="Carte réseau", bg=Theme.BLANC, fg=Theme.TXT,
                 font=Theme.f("titre")).pack(pady=(0, p(14)))

        def champ(label, valeur, aide, actif=False):
            tk.Label(centre, text=label, bg=Theme.BLANC, fg=Theme.TXT,
                     font=Theme.f("base")).pack(anchor="w", pady=(p(10), p(4)))
            cadre = tk.Frame(centre, bg=Theme.BORD2)
            cadre.pack(fill="x")
            e = tk.Entry(cadre, font=Theme.f("base"), relief="flat", width=40,
                         bg=Theme.BLANC if actif else "#f2f2f4",
                         fg=Theme.TXT if actif else Theme.TXT3,
                         disabledbackground="#f2f2f4",
                         disabledforeground=Theme.TXT3)
            e.insert(0, valeur)
            e.pack(fill="x", padx=1, pady=1, ipady=p(6), ipadx=p(8))
            if not actif:
                e.configure(state="disabled")
            if aide:
                tk.Label(centre, text=aide, bg=Theme.BLANC, fg=Theme.TXT3,
                         font=Theme.f("petit"),
                         justify="left").pack(anchor="w", pady=(p(3), 0))
            return e

        champ("Adresse IP", "192.168.100.51",
              "On n'y touche pas (ça couperait le réseau).")
        champ("Masque du réseau", "255.255.255.0", "")
        # le debut « 192. » est fixe : le visiteur complete la fin
        tk.Label(centre, text="Serveur DNS", bg=Theme.BLANC, fg=Theme.TXT,
                 font=Theme.f("base")).pack(anchor="w", pady=(p(10), p(4)))
        # le cadre change de couleur : gris au depart, vert si c'est la bonne
        # adresse (apres « Appliquer »), rouge si c'est une mauvaise
        cadre = tk.Frame(centre, bg=Theme.BORD2)
        cadre.pack(fill="x")
        self.dns_cadre = cadre
        ligne = tk.Frame(cadre, bg=Theme.BLANC)
        ligne.pack(fill="x", padx=2, pady=2)
        tk.Label(ligne, text=DNS_PREFIXE, bg="#f2f2f4", fg=Theme.TXT,
                 font=Theme.f("h2"), padx=p(10)).pack(side="left", fill="y")
        filtre = (self.register(lambda t: len(t) <= 15 and all(
            ch.isdigit() or ch == "." for ch in t)), "%P")
        self.dns_entry = tk.Entry(ligne, font=Theme.f("h2"), relief="flat",
                                  bg=Theme.BLANC, fg=Theme.TXT, width=30,
                                  insertbackground=Theme.ROSE, validate="key",
                                  validatecommand=filtre)
        self.dns_entry.pack(side="left", fill="x", expand=True, ipady=p(6),
                            ipadx=p(6))
        self.dns_entry.bind("<Return>", lambda e: self.appliquer_dns())
        tk.Label(centre, text="Le pirate a mis une fausse adresse (%s). "
                              "Complète la bonne !" % DNS_FAUX,
                 bg=Theme.BLANC, fg=Theme.TXT3, font=Theme.f("petit"),
                 justify="left").pack(anchor="w", pady=(p(3), 0))
        if INDICE_DNS:
            memo = tk.Frame(centre, bg=Theme.AMBRE_FND, highlightbackground="#f0dca0",
                            highlightthickness=1)
            memo.pack(fill="x", pady=(p(12), 0))
            tk.Label(memo, text=ico("📌 ") + "Mémo trouvé sur le bureau de l'informaticien",
                     bg=Theme.AMBRE_FND, fg="#7a5c00", font=Theme.f("h3"),
                     anchor="w").pack(fill="x", padx=p(14), pady=(p(8), p(2)))
            for libelle, adresse in MEMO_RESEAU:
                ligne = tk.Frame(memo, bg=Theme.AMBRE_FND)
                ligne.pack(fill="x", padx=p(14))
                tk.Label(ligne, text=libelle, bg=Theme.AMBRE_FND, fg=Theme.TXT2,
                         font=Theme.f("petit"), anchor="w", width=28).pack(side="left")
                tk.Label(ligne, text=adresse, bg=Theme.AMBRE_FND, fg=Theme.TXT,
                         font=Theme.f("mono"), anchor="w").pack(side="left")
            tk.Frame(memo, bg=Theme.AMBRE_FND, height=p(6)).pack()
        self.dns_btn = BoutonWidget(centre, "Appliquer", self.appliquer_dns,
                                    Theme.BLANC, couleur=Theme.BLEU,
                                    largeur=p(380))
        self.dns_btn.pack(pady=(p(14), p(6)))
        self.dns_status = tk.Label(centre, text="", bg=Theme.BLANC, fg=Theme.TXT2,
                                   font=Theme.f("petit"))
        self.dns_status.pack()
        self.dns_indice_lbl = tk.Label(droite, text="", bg=Theme.BLANC,
                                       font=Theme.f("petit"), wraplength=p(270),
                                       justify="left")
        self.dns_indice_btn = self.bouton_indice(droite, INDICES_DNS,
                                                 self.dns_indice_lbl)
        self.dns_indice_btn.pack(anchor="w", pady=(p(12), p(4)))
        self.dns_indice_lbl.pack(fill="x")

    def _memo_dns(self, parent):
        """Encart a cote de la carte reseau : ce qu'est un DNS, en 4 lignes."""
        p = L.p
        memo = tk.Frame(parent, bg=Theme.AMBRE_FND, highlightbackground="#f0dca0",
                        highlightthickness=1)
        def ligne(texte, couleur=Theme.TXT, police="petit", haut=0):
            tk.Label(memo, text=texte, bg=Theme.AMBRE_FND, fg=couleur,
                     font=Theme.f(police), wraplength=p(260), justify="left",
                     anchor="w").pack(fill="x", padx=p(12), pady=(haut, 0))
        ligne(ico("🔎 ") + "Le DNS, c'est l'annuaire du réseau", "#7a5c00", "h3", p(10))
        ligne("Les ordinateurs se parlent avec des numéros (adresses IP). "
              "Nous, on retient des noms.", haut=p(6))
        ex = tk.Frame(memo, bg=Theme.BLANC, highlightbackground="#f0dca0",
                      highlightthickness=1)
        ex.pack(fill="x", padx=p(12), pady=p(8))
        tk.Label(ex, text="www.cejef.ch   →   198.51.100.20", bg=Theme.BLANC,
                 fg=Theme.TXT, font=Theme.f("mono")).pack(pady=p(5))
        ligne("Quand tu tapes un nom, l'ordinateur demande au serveur DNS : "
              "« quel est son numéro ? »")
        ligne("Un faux DNS donne de faux numéros : tu tapes le site de ta banque, "
              "tu arrives chez le pirate.", Theme.ROUGE_D, haut=p(8))
        tk.Frame(memo, bg=Theme.AMBRE_FND, height=p(10)).pack()
        return memo

    def appliquer_dns(self):
        fin = self.dns_entry.get().strip()
        if not fin:
            self.dns_status.configure(text="Complète l'adresse après « %s »."
                                      % DNS_PREFIXE, fg=Theme.ROUGE_D)
            return
        # s'il a retape « 192. » lui-meme, on ne le double pas
        if fin.startswith(DNS_PREFIXE):
            val = fin                          # adresse retapee en entier
        elif fin.startswith("168."):
            val = "192." + fin                 # il a retape « 168. »
        else:
            val = DNS_PREFIXE + fin.lstrip(".")
        self.dns_btn.configurer(actif=False)
        self.dns_status.configure(text="Envoi au serveur…", fg=Theme.TXT2)

        def fini(res):
            self.dns_btn.configurer(actif=True)
            if res.get("error"):
                self.dns_status.configure(text=res["error"], fg=Theme.ROUGE_D)
                self.dns_cadre.configure(bg=Theme.ROUGE)
                self.erreur("Adresse DNS refusée")
            elif res.get("correct"):
                self.dns_cadre.configure(bg=Theme.VERT)
                self.dns_status.configure(text="DNS réglé : " + res["dns"] + "  ✓",
                                          fg=Theme.VERT_TXT)
                TEMOIN.evenement("Serveur DNS corrigé → %s" % res["dns"])
                self.taches["dns"] = True
                self.maj_taches()
            else:
                self.dns_status.configure(
                    text="DNS réglé : %s — mais ce n'est pas le bon." % res["dns"],
                    fg=Theme.ROUGE_D)
                self.taches["dns"] = False
                self.dns_cadre.configure(bg=Theme.ROUGE)
                self.maj_taches()
                self.erreur("Mauvais DNS")

        self.en_fond(lambda: action_dns(val), fini)

    # ---------------------------------------------- mission 3 : composants
    def _ecran_composants(self, f):
        p = L.p
        tk.Label(f, text="Composants", bg=Theme.BLANC, fg=Theme.TXT,
                 font=Theme.f("titre")).pack(pady=(p(16), p(2)))
        tk.Label(f, text="Mission : brancher le réseau pour que le serveur et le poste "
                         "soient protégés d'Internet.", bg=Theme.BLANC,
                 fg=Theme.TXT, font=Theme.f("h3")).pack()
        tk.Label(f, text="Clique sur un appareil puis sur un autre pour brancher "
                         "un câble. Reclique pour l'enlever.", bg=Theme.BLANC,
                 fg=Theme.TXT2, font=Theme.f("petit")).pack()
        self.cv_cables = tk.Canvas(f, bg=Theme.ROSE_FOND, width=p(790),
                                   height=p(350), highlightthickness=1,
                                   highlightbackground=Theme.ROSE_BORD)
        self.cv_cables.pack(pady=p(12))
        self.cab_status = tk.Label(f, text="", bg=Theme.BLANC, fg=Theme.TXT2,
                                   font=Theme.f("petit"))
        self.cab_status.pack()
        boutons = tk.Frame(f, bg=Theme.BLANC)
        boutons.pack(pady=p(8))
        self.btn_cab_valider = BoutonWidget(boutons, "✓ Valider le câblage",
                                            self.valider_cables, Theme.BLANC,
                                            couleur=Theme.VERT, police="h3",
                                            largeur=p(220))
        self.btn_cab_valider.pack(side="left", padx=(0, p(10)))
        self.btn_cab_effacer = BoutonWidget(boutons, "✕ Effacer le câblage",
                                            self.reset_cables, Theme.BLANC,
                                            couleur=Theme.GRIS_CLR,
                                            texte_couleur=Theme.TXT, police="h3",
                                            largeur=p(220))
        self.btn_cab_effacer.pack(side="left")
        self.cab_indice_lbl = tk.Label(f, text="", bg=Theme.BLANC, font=Theme.f("petit"),
                                       wraplength=p(700), justify="center")
        self.cab_indice_lbl.pack()
        self.cab_indice_btn = self.bouton_indice(boutons, INDICES_CABLES,
                                                 self.cab_indice_lbl)
        self.cab_indice_btn.pack(side="left", padx=(p(10), 0))
        self.dessiner_reseau()

    # boites des appareils et de leurs etiquettes (coordonnees non mises a
    # l'echelle) : sert a faire passer les cables a cote, pas a travers
    def _obstacles(self, sauf):
        """(boite, penalite) : traverser un appareil coute cher, passer
        derriere une etiquette un peu moins (meme celle de ses propres
        extremites : le cable y disparaitrait)."""
        boites = []
        for n in NODES:
            x, y = n["x"], n["y"]
            if n["id"] not in sauf:
                boites.append(((x - 36, y - 36, x + 36, y + 36), 10))
            boites.append(((x - 80, y + 30, x + 80, y + 72), 4))   # etiquette
        return boites

    @staticmethod
    def _coupe(seg, boite):
        (x1, y1), (x2, y2) = seg
        bx1, by1, bx2, by2 = boite
        if y1 == y2:
            return by1 < y1 < by2 and min(x1, x2) < bx2 and max(x1, x2) > bx1
        return bx1 < x1 < bx2 and min(y1, y2) < by2 and max(y1, y2) > by1

    @staticmethod
    def _superpose(s, t):
        """Deux segments paralleles qui se recouvrent : deux cables colles."""
        (a1, a2), (b1, b2) = s, t
        if a1[1] == a2[1] and b1[1] == b2[1] and abs(a1[1] - b1[1]) < 8:
            return (min(a1[0], a2[0]) < max(b1[0], b2[0]) - 4 and
                    max(a1[0], a2[0]) > min(b1[0], b2[0]) + 4)
        if a1[0] == a2[0] and b1[0] == b2[0] and abs(a1[0] - b1[0]) < 8:
            return (min(a1[1], a2[1]) < max(b1[1], b2[1]) - 4 and
                    max(a1[1], a2[1]) > min(b1[1], b2[1]) + 4)
        return False

    def _trace(self, a, b, poses=(), juste=True):
        """Chemin d'un cable : lignes droites et coudes a angle droit, qui
        evitent les autres appareils, les textes et les cables deja poses.
        Plusieurs trajets sont essayes ; le moins gene gagne."""
        ax, ay, bx, by = a["x"], a["y"], b["x"], b["y"]
        mx, my = (ax + bx) / 2, (ay + by) / 2
        candidats = []
        if ay == by or ax == bx:
            candidats.append([(ax, ay), (bx, by)])                     # tout droit
        for x in (mx, mx - 24, mx + 24, ax + 60 if bx > ax else ax - 60):
            candidats.append([(ax, ay), (x, ay), (x, by), (bx, by)])   # coude
        for y in (my, my - 30, my + 30):
            candidats.append([(ax, ay), (ax, y), (bx, y), (bx, by)])   # coude vertical
        for y in (22, 30, 338, 330):                                   # par le haut / bas
            candidats.append([(ax, ay), (ax, y), (bx, y), (bx, by)])
        obstacles = self._obstacles({a["id"], b["id"]})
        # deux BONS cables qui arrivent au meme appareil peuvent se rejoindre
        # (comme un tronc) ; un cable faux ne doit jamais en cacher un autre
        genants = [s for s, bouts, ok in poses
                   if not (juste and ok and bouts & {a["id"], b["id"]})]
        meilleur, score_min = candidats[0], None
        for chemin in candidats:
            segs = [s for s in zip(chemin, chemin[1:]) if s[0] != s[1]]
            score = (sum(pen for s in segs for o, pen in obstacles if self._coupe(s, o)) +
                     sum(6 for s in segs for t in genants if self._superpose(s, t)) +
                     len(segs))
            if score_min is None or score < score_min:
                meilleur, score_min = chemin, score
        return meilleur

    def _arc(self, a, b, poses=()):
        """Un cable FAUX : un arc qui contourne les appareils. Il se voit tout
        de suite comme « en trop », a cote du cablage propre a angle droit."""
        ax, ay, bx, by = a["x"], a["y"], b["x"], b["y"]
        mx, my = (ax + bx) / 2, (ay + by) / 2
        lg = max(1.0, math.hypot(bx - ax, by - ay))
        nx, ny = -(by - ay) / lg, (bx - ax) / lg          # perpendiculaire
        obstacles = self._obstacles({a["id"], b["id"]})
        meilleur, score_min = None, None
        for h in (-110, 110, -160, 160, -70, 70, -210, 210, -260, 260):
            cx, cy = mx + nx * h, my + ny * h
            pts = []
            for i in range(25):
                t = i / 24
                pts.append(((1 - t) ** 2 * ax + 2 * (1 - t) * t * cx + t * t * bx,
                            (1 - t) ** 2 * ay + 2 * (1 - t) * t * cy + t * t * by))
            score = abs(h) / 100.0
            for x, y in pts[2:-2]:
                if not (18 < x < 772 and 16 < y < 334):
                    score += 8
                for (x1, y1, x2, y2), pen in obstacles:
                    if x1 < x < x2 and y1 < y < y2:
                        score += pen
                for (s1, s2), _, _ in poses:                      # pas sur un cable
                    if s1[1] == s2[1] and abs(y - s1[1]) < 6 and \
                            min(s1[0], s2[0]) < x < max(s1[0], s2[0]):
                        score += 2
                    if s1[0] == s2[0] and abs(x - s1[0]) < 6 and \
                            min(s1[1], s2[1]) < y < max(s1[1], s2[1]):
                        score += 2
            if score_min is None or score < score_min:
                meilleur, score_min = pts, score
        return meilleur

    def dessiner_reseau(self):
        c, p = self.cv_cables, L.p
        c.delete("all")
        W, H = 790, 350

        # --- les deux zones : l'interieur de l'ecole, l'exterieur ---------
        rrect(c, p(14), p(12), p(412), p(H - 12), p(16), fill="#ffffff",
              outline=Theme.ROSE_BORD, width=2)
        c.create_text(p(398), p(30), anchor="e", text="RÉSEAU DE L'ÉCOLE",
                      font=Theme.f("mini"), fill=Theme.TXT3)
        rrect(c, p(608), p(12), p(W - 14), p(H - 12), p(16), fill="#eef1f6",
              outline="#d5dbe6", width=2)
        c.create_text(p(W - 28), p(30), anchor="e", text="EXTÉRIEUR",
                      font=Theme.f("mini"), fill=Theme.TXT3)
        # la frontiere, sur laquelle se tient le pare-feu
        c.create_line(p(510), p(26), p(510), p(H - 26), fill=Theme.ROSE_BORD,
                      width=2, dash=(p(6), p(6)))
        c.create_text(p(510), p(H - 30), text="frontière", font=Theme.f("petit"),
                      fill=Theme.TXT3)

        # --- les cables, sous les appareils --------------------------------
        # les bons cables d'abord : ils prennent les trajets les plus simples
        poses = []
        for a, b in sorted(self.cables, key=lambda k: (k not in CABLES_OK, k)):
            na = next(n for n in NODES if n["id"] == a)
            nb = next(n for n in NODES if n["id"] == b)
            ok = tuple(sorted((a, b))) in CABLES_OK
            if ok:
                chemin = self._trace(na, nb, poses)
                poses += [(s, {a, b}, ok) for s in zip(chemin, chemin[1:]) if s[0] != s[1]]
            else:
                chemin = self._arc(na, nb, poses)
            pts = [v for pt in chemin for v in (p(pt[0]), p(pt[1]))]
            c.create_line(*pts, fill="#2b3440" if ok else "#ffffff", width=p(7),
                          capstyle="round", joinstyle="round")
            c.create_line(*pts, fill=Theme.VERT if ok else Theme.ROUGE, width=p(4),
                          capstyle="round", joinstyle="round",
                          dash=() if ok else (p(9), p(6)))

        # --- les appareils ----------------------------------------------------
        for n in NODES:
            x, y, tag = p(n["x"]), p(n["y"]), n["id"]
            sel = self.selection_noeud == n["id"]
            branche = any(n["id"] in k for k in self.cables)
            # ombre portee, puis la boite
            rrect(c, x - p(31), y - p(28), x + p(33), y + p(36), p(12),
                  fill="#e6d4dd", outline="", tags=tag)
            if sel:
                rrect(c, x - p(38), y - p(38), x + p(38), y + p(38), p(15),
                      fill=Theme.ROSE_PALE, outline="", tags=tag)
            rrect(c, x - p(32), y - p(32), x + p(32), y + p(32), p(12),
                  fill=Theme.BLANC,
                  outline=Theme.ROSE if sel else (Theme.VERT if branche else Theme.ROSE_BORD),
                  width=3 if sel else 2, tags=tag)
            c.create_text(x, y - p(2), text=ico(*n["ico"]), font=Theme.f("ico"),
                          fill=Theme.TXT, tags=tag)
            # nom + explication courte, sur un fond qui masque un cable
            police = Theme.f("petit")
            w = max(Theme.f("h3").measure(n["nom"]), police.measure(n["desc"]))
            fond = "#eef1f6" if n["id"] == "internet" else (
                Theme.ROSE_FOND if n["id"] == "parefeu" else "#ffffff")
            c.create_rectangle(x - w / 2 - p(5), y + p(38), x + w / 2 + p(5),
                               y + p(70), fill=fond, outline="", tags=tag)
            c.create_text(x, y + p(46), text=n["nom"], font=Theme.f("h3"),
                          fill=Theme.TXT, tags=tag)
            c.create_text(x, y + p(62), text=n["desc"], font=police,
                          fill=Theme.TXT2, tags=tag)
            c.tag_bind(tag, "<Button-1>", lambda e, i=n["id"]: self.clic_noeud(i))
            c.tag_bind(tag, "<Enter>", lambda e: c.configure(cursor="hand2"))
            c.tag_bind(tag, "<Leave>", lambda e: c.configure(cursor=""))

    def clic_noeud(self, nid):
        if self.cables_valides:
            return                      # mission terminee : plus rien ne bouge
        if self.selection_noeud is None:
            self.selection_noeud = nid
        elif self.selection_noeud == nid:
            self.selection_noeud = None
        else:
            k = tuple(sorted((self.selection_noeud, nid)))
            if k in self.cables:
                self.cables.discard(k)
            else:
                self.cables.add(k)
                if k not in CABLES_OK:
                    self.erreur("Mauvais câble")
            self.selection_noeud = None
        self.dessiner_reseau()
        if self.cables and not self.cables.issubset(CABLES_OK):
            self.cab_status.configure(text="Un câble est mal branché (en rouge).",
                                      fg=Theme.ROUGE_D)
        else:
            self.cab_status.configure(
                text="%d câble(s) sur %d — clique sur « Valider » quand c'est fini."
                     % (len(self.cables), len(CABLES_OK)), fg=Theme.TXT2)

    def valider_cables(self):
        """Les points ne tombent qu'ici, une fois le cablage verifie."""
        if self.cables_valides or not self.en_cours:
            return
        if self.cables == CABLES_OK:
            self.cables_valides = True
            self.selection_noeud = None
            self.dessiner_reseau()
            self.cab_status.configure(text="✓ Bien câblé !", fg=Theme.VERT_TXT)
            self.btn_cab_valider.configurer(texte="✓ Validé", actif=False)
            self.btn_cab_effacer.configurer(actif=False)
            self.taches["cables"] = True
            self.maj_taches()
        elif not self.cables:
            self.cab_status.configure(text="Aucun câble branché.", fg=Theme.ROUGE_D)
        else:
            manque = len(CABLES_OK - self.cables)
            faux = len(self.cables - CABLES_OK)
            self.cab_status.configure(
                text="Pas encore : %d câble(s) manquant(s), %d en trop." % (manque, faux),
                fg=Theme.ROUGE_D)
            if not faux:
                # un cable faux a deja coute sa vie quand il a ete pose :
                # on ne sanctionne ici qu'un cablage incomplet
                self.erreur("Câblage incomplet")

    def reset_cables(self):
        if self.cables_valides and self.en_cours:
            return                      # on n'efface pas une mission reussie
        self.cables, self.selection_noeud = set(), None
        self.cables_valides = False
        self.dessiner_reseau()
        self.cab_status.configure(text="")
        if hasattr(self, "btn_cab_valider"):
            self.btn_cab_valider.configurer(texte="✓ Valider le câblage", actif=True)
            self.btn_cab_effacer.configurer(actif=True)
        self.taches["cables"] = False
        self.maj_taches()

    # ------------------------------------------------- mission 4 : le virus
    def _ecran_distant(self, f):
        p = L.p
        tk.Label(f, text="Nettoyer un ordinateur à distance", bg=Theme.BLANC,
                 fg=Theme.TXT, font=Theme.f("titre")).pack(pady=(p(12), p(2)))
        tk.Label(f, text="Le PC de l'accueil a attrapé un virus. Ouvre ATRE Viewer, "
                         "prends-le en main à distance et supprime le virus.",
                 bg=Theme.BLANC,
                 fg=Theme.TXT2, font=Theme.f("petit")).pack(pady=(0, p(10)))
        ligne = tk.Frame(f, bg=Theme.BLANC)
        ligne.pack()
        # la colonne de droite est posee EN PREMIER (cote droit) : si l'ecran
        # est etroit, c'est le moniteur qui retrecit, jamais l'astuce qui disparait
        droite = tk.Frame(ligne, bg=Theme.BLANC)
        droite.pack(side="right", anchor="n", padx=(p(14), 0))
        gauche = tk.Frame(ligne, bg=Theme.BLANC)
        gauche.pack(side="right", anchor="n")
        # a droite : l'astuce sur les extensions (.exe, .scr, .bat...)
        self._memo_extensions(droite).pack(fill="x")

        # --- l'ecran de l'ordinateur du technicien --------------------------
        # Un moniteur, un bureau tout simple avec UNE application : ATRE Viewer.
        # On l'ouvre (double-clic), puis on se connecte au PC infecte.
        self.VW, self.VT, self.VC, self.VB = p(700) + 2, p(30), p(330), p(30)
        hauteur_fen = self.VT + self.VC + 1
        moniteur = tk.Frame(gauche, bg="#20232b", padx=p(8), pady=p(8))
        moniteur.pack()
        self.ecran_local = tk.Frame(moniteur, width=self.VW,
                                    height=hauteur_fen + self.VB, bg="#20232b")
        self.ecran_local.pack()
        self.ecran_local.pack_propagate(False)
        pied = tk.Canvas(gauche, width=p(200), height=p(16), bg=Theme.BLANC,
                         highlightthickness=0)
        pied.pack()
        pied.create_rectangle(p(84), 0, p(116), p(9), fill="#2c313b", outline="")
        rrect(pied, p(40), p(8), p(160), p(16), p(4), fill="#20232b", outline="")

        self.local_cv = tk.Canvas(self.ecran_local, width=self.VW,
                                  height=hauteur_fen + self.VB,
                                  highlightthickness=0, bg="#3a1747")
        self.local_cv.place(x=0, y=0)
        self._bureau_local(hauteur_fen)

        # la fenetre du logiciel, posee sur le bureau quand on l'ouvre
        self.viewer = tk.Frame(self.ecran_local, bg="#1f2733")
        self.viewer_h = hauteur_fen
        titre = tk.Frame(self.viewer, bg="#1f2733", height=self.VT)
        titre.pack(fill="x")
        titre.pack_propagate(False)
        logo = tk.Canvas(titre, width=p(20), height=p(20), bg="#1f2733",
                         highlightthickness=0)
        logo.pack(side="left", padx=(p(10), 0))
        self._icone_viewer(logo, 0, 0, p(20))
        tk.Label(titre, text="ATRE Viewer", bg="#1f2733", fg=Theme.BLANC,
                 font=Theme.f("h3")).pack(side="left", padx=(p(8), p(8)))
        tk.Label(titre, text="contrôle à distance", bg="#1f2733",
                 fg="#8b95a7", font=Theme.f("petit")).pack(side="left")
        # reduire / agrandir / fermer, dessines et cliquables
        ctrl = tk.Canvas(titre, width=p(96), height=self.VT, bg="#1f2733",
                         highlightthickness=0)
        ctrl.pack(side="right")
        g, m = "#8b95a7", self.VT // 2
        for i, (nom, action) in enumerate((("min", self._viewer_reduire),
                                           ("max", None),
                                           ("fermer", self._viewer_fermer))):
            x0 = i * p(32)
            zone = ctrl.create_rectangle(x0, 0, x0 + p(32), self.VT, fill="#1f2733",
                                         outline="", tags=(nom,))
            if action:
                ctrl.tag_bind(nom, "<Button-1>", lambda e, a=action: a())
                ctrl.tag_bind(nom, "<Enter>", lambda e, z=zone, n=nom: (
                    ctrl.itemconfigure(z, fill="#c42b1c" if n == "fermer" else "#2f3a4a"),
                    ctrl.configure(cursor="hand2")))
                ctrl.tag_bind(nom, "<Leave>", lambda e, z=zone: (
                    ctrl.itemconfigure(z, fill="#1f2733"), ctrl.configure(cursor="")))
        ctrl.create_line(p(11), m, p(21), m, fill=g, width=2, tags=("min",))
        ctrl.create_rectangle(p(43), m - p(5), p(53), m + p(5), outline=g, width=2,
                              tags=("max",))
        ctrl.create_line(p(75), m - p(5), p(85), m + p(5), fill=g, width=2,
                         tags=("fermer",))
        ctrl.create_line(p(75), m + p(5), p(85), m - p(5), fill=g, width=2,
                         tags=("fermer",))
        self.app_corps = tk.Frame(self.viewer, bg="#f4f6f9", width=p(700),
                                  height=self.VC)
        self.app_corps.pack(padx=1, pady=(0, 1))
        self.app_corps.pack_propagate(False)

        # le post-it, colle sur le coin en bas a gauche de l'ecran
        postit = self._postit(gauche)
        postit.update_idletasks()
        h_postit = postit.winfo_reqheight()
        deborde = h_postit - p(40)             # ce qui depasse sous l'ecran
        postit.place(in_=moniteur, relx=0, rely=1, x=p(6), y=-p(40), anchor="nw")
        larg_postit = postit.winfo_reqwidth() + p(6)
        bas = tk.Frame(gauche, bg=Theme.BLANC,
                       height=max(p(48), deborde - p(16) + p(8)))
        bas.pack(fill="x")
        bas.pack_propagate(False)
        self.status_distant = tk.Label(bas, text="", bg=Theme.BLANC, fg=Theme.TXT2,
                                       font=Theme.f("h3"), anchor="nw",
                                       justify="left",
                                       wraplength=p(700) - larg_postit - p(24))
        self.status_distant.pack(side="left", fill="both", expand=True,
                                 padx=(larg_postit + p(16), 0), pady=(p(8), 0))
        postit.lift()

        self.tele_jeton = 0
        self.bureau = None
        self.viewer_ouvert = self.viewer_reduit = False
        self._tirer_fichiers()
        self._tele_accueil()

    # ------------------------------------------ le bureau de l'ordi local
    def _icone_viewer(self, cv, x, y, t, tags=()):
        """L'icone d'ATRE Viewer : un carre bleu et deux fleches (aller-retour)."""
        rrect(cv, x, y, x + t, y + t, max(3, t // 5), fill=Theme.BLEU, outline="",
              tags=tags)
        e = max(2, t // 9)
        cv.create_line(x + t * .22, y + t * .36, x + t * .78, y + t * .36,
                       fill=Theme.BLANC, width=e, arrow="last",
                       arrowshape=(e * 2, e * 2.5, e), tags=tags)
        cv.create_line(x + t * .78, y + t * .64, x + t * .22, y + t * .64,
                       fill="#ffd23f", width=e, arrow="last",
                       arrowshape=(e * 2, e * 2.5, e), tags=tags)

    def _bureau_local(self, h):
        """Le bureau de l'ordinateur du technicien : un fond, une seule
        icone (ATRE Viewer) et la barre des taches."""
        p, cv, W = L.p, self.local_cv, self.VW
        cv.delete("all")
        self._degrade(cv, W, h, "#2a1550", "#b0156e")
        cv.create_text(W / 2, h / 2 - p(6), text="ATRE", fill="#7b2a78",
                       font=Theme.f("geant"))
        cv.create_text(W / 2, h / 2 + p(22), text="Poste du technicien",
                       fill="#9a4a90", font=Theme.f("petit"))
        # l'icone sur le bureau
        x, y = p(46), p(34)
        self.local_halo = rrect(cv, x - p(26), y - p(10), x + p(26), y + p(66), p(6),
                                fill="", outline="", tags=("icone_viewer",))
        self._icone_viewer(cv, x - p(20), y, p(40), tags=("icone_viewer",))
        cv.create_text(x, y + p(54), text="ATRE Viewer", fill=Theme.BLANC,
                       font=Theme.f("petit"), tags=("icone_viewer",))
        cv.tag_bind("icone_viewer", "<Button-1>", lambda e: self._icone_choisie())
        cv.tag_bind("icone_viewer", "<Double-Button-1>", lambda e: self.ouvrir_viewer())
        cv.tag_bind("icone_viewer", "<Enter>", lambda e: cv.configure(cursor="hand2"))
        cv.tag_bind("icone_viewer", "<Leave>", lambda e: cv.configure(cursor=""))
        # bulle d'aide
        rrect(cv, x + p(36), y + p(10), x + p(256), y + p(40), p(8), fill=Theme.BLANC,
              outline="", tags=("bulle",))
        cv.create_polygon(x + p(36), y + p(20), x + p(28), y + p(25), x + p(36),
                          y + p(30), fill=Theme.BLANC, outline="", tags=("bulle",))
        cv.create_text(x + p(146), y + p(25), text="Double-clique pour ouvrir",
                       font=Theme.f("h3"), fill=Theme.TXT, tags=("bulle",))
        # la barre des taches
        hb = self.VB
        cv.create_rectangle(0, h, W, h + hb, fill="#151a24", outline="")
        # icones au centre de la barre (le coin gauche est sous le post-it)
        dep = W / 2 - p(30)
        for dx, dy in ((0, 0), (8, 0), (0, 8), (8, 8)):
            cv.create_rectangle(dep + p(dx), h + p(7 + dy), dep + p(6 + dx),
                                h + p(13 + dy), fill="#4ba3ff", outline="")
        bx = W / 2 + p(4)
        self.local_tache_fond = rrect(cv, bx, h + p(3), bx + p(30), h + hb - p(3),
                                      p(4), fill="", outline="", tags=("tache",))
        self._icone_viewer(cv, bx + p(5), h + p(5), p(20), tags=("tache",))
        self.local_tache_trait = cv.create_line(bx + p(9), h + hb - p(3), bx + p(21),
                                                h + hb - p(3), fill="",
                                                width=p(3), tags=("tache",))
        cv.tag_bind("tache", "<Button-1>", lambda e: self.ouvrir_viewer())
        cv.tag_bind("tache", "<Enter>", lambda e: cv.configure(cursor="hand2"))
        cv.tag_bind("tache", "<Leave>", lambda e: cv.configure(cursor=""))
        self.horloges = getattr(self, "horloges", {})
        self._horloge(cv, W - p(10), h, hb, "horloge_locale")
        cv.bind("<Button-1>", lambda e: self._icone_choisie(False)
                if not cv.find_withtag("current") or
                "icone_viewer" not in cv.gettags("current") else None, add="+")

    def _horloge(self, cv, xd, y1, h, tag, batterie=None):
        """Heure, date et batterie, a droite d'une barre des taches. Se
        remet a jour toute seule (voir _maj_horloges)."""
        p = L.p
        self.horloges[tag] = (cv, xd, y1, h, batterie)
        cv.delete(tag)
        cv.create_text(xd, y1 + h * .33, anchor="e", text=time.strftime("%H:%M"),
                       font=Theme.f("mini"), fill=Theme.BLANC, tags=(tag,))
        cv.create_text(xd, y1 + h * .72, anchor="e", text=time.strftime("%d.%m.%Y"),
                       font=Theme.f("mono_p"), fill="#c9d1dc", tags=(tag,))
        niveau, secteur = batterie if batterie else lire_batterie()
        bx2 = xd - Theme.f("mono_p").measure("00.00.0000") - p(14)
        bx1, by1 = bx2 - p(22), y1 + h / 2 - p(5)
        by2 = by1 + p(11)
        cv.create_rectangle(bx1, by1, bx2, by2, outline="#c9d1dc", width=1, tags=(tag,))
        cv.create_rectangle(bx2, by1 + p(3), bx2 + p(2), by2 - p(3), fill="#c9d1dc",
                            outline="", tags=(tag,))
        part = 1.0 if niveau is None else max(.05, niveau / 100)
        couleur = Theme.ROUGE if niveau is not None and niveau <= 20 else "#3ddc84"
        cv.create_rectangle(bx1 + 2, by1 + 2, bx1 + 2 + (bx2 - bx1 - 3) * part, by2 - 1,
                            fill=couleur, outline="", tags=(tag,))
        if secteur:                      # un petit eclair : branche sur le secteur
            cx, cy = (bx1 + bx2) / 2, (by1 + by2) / 2
            cv.create_polygon(cx + p(2), cy - p(6), cx - p(4), cy + p(1), cx, cy + p(1),
                              cx - p(2), cy + p(6), cx + p(4), cy - p(1), cx, cy - p(1),
                              fill="#ffd23f", outline="#151a24", tags=(tag,))
        cv.create_text(bx1 - p(5), y1 + h / 2, anchor="e", tags=(tag,),
                       text="%d %%" % niveau if niveau is not None else "secteur",
                       font=Theme.f("mono_p"), fill="#c9d1dc")

    def _maj_horloges(self):
        """Toutes les 10 s : l'heure (et la batterie) suivent celles du poste."""
        for tag, (cv, xd, y1, h, batterie) in list(self.horloges.items()):
            try:
                if cv.winfo_exists():
                    self._horloge(cv, xd, y1, h, tag, batterie)
                else:
                    del self.horloges[tag]
            except tk.TclError:
                self.horloges.pop(tag, None)
        self.after(10000, self._maj_horloges)

    def _icone_choisie(self, oui=True):
        self.local_cv.itemconfigure(self.local_halo,
                                    fill="#7d3a8f" if oui else "",
                                    outline="#d9b3e6" if oui else "")

    def _barre_taches_viewer(self, actif):
        cv = self.local_cv
        cv.itemconfigure(self.local_tache_fond, fill="#2b3446" if actif else "")
        cv.itemconfigure(self.local_tache_trait, fill="#4ba3ff" if actif else "")
        self._horloge(cv, self.VW - L.p(10), self.viewer_h, self.VB, "horloge_locale")

    def _viewer_afficher(self):
        self.viewer.place(x=0, y=0, width=self.VW, height=self.viewer_h)
        self.viewer.lift()
        self.viewer_ouvert, self.viewer_reduit = True, False
        self.local_cv.itemconfigure("bulle", state="hidden")
        self._icone_choisie(False)
        self._barre_taches_viewer(True)

    def ouvrir_viewer(self):
        """Double-clic sur l'icone (ou clic dans la barre des taches)."""
        if self.viewer_ouvert:
            if self.viewer_reduit:
                self._viewer_afficher()
            return
        self._viewer_afficher()
        # petite entree : la fenetre monte en place
        depart = L.p(40)

        def maj(t):
            try:
                self.viewer.place_configure(y=int(depart * (1 - t)))
            except tk.TclError:
                pass

        self.moteur.animer(.2, maj, cle="viewer")
        # ecran de demarrage du logiciel, puis l'accueil (deja pret dessous)
        p, jeton = L.p, self.tele_jeton
        splash = tk.Frame(self.app_corps, bg="#1f2733")
        splash.place(relx=0, rely=0, relwidth=1, relheight=1)
        logo = tk.Canvas(splash, width=p(64), height=p(64), bg="#1f2733",
                         highlightthickness=0)
        logo.place(relx=.5, rely=.4, anchor="center")
        self._icone_viewer(logo, 0, 0, p(64))
        tk.Label(splash, text="ATRE Viewer", bg="#1f2733", fg=Theme.BLANC,
                 font=Theme.f("score")).place(relx=.5, rely=.6, anchor="center")
        tk.Label(splash, text="Démarrage…", bg="#1f2733", fg="#8b95a7",
                 font=Theme.f("petit")).place(relx=.5, rely=.7, anchor="center")

        def fin():
            if jeton == self.tele_jeton and splash.winfo_exists():
                splash.destroy()
                try:
                    self.tele_id.focus_set()
                except tk.TclError:
                    pass

        self.after(700, fin)

    def _viewer_reduire(self):
        """Le « _ » : la fenetre disparait, on la retrouve dans la barre des taches."""
        if not self.viewer_ouvert:
            return
        self.viewer.place_forget()
        self.viewer_reduit = True
        self.local_cv.itemconfigure(self.local_tache_trait, fill="#4ba3ff")
        self.local_cv.itemconfigure(self.local_tache_fond, fill="")

    def _viewer_fermer(self):
        """La croix : on quitte le logiciel. La session se ferme."""
        self.tele_jeton += 1
        self.viewer.place_forget()
        self.viewer_ouvert = self.viewer_reduit = False
        self._barre_taches_viewer(False)
        self._tele_accueil()          # pret pour la prochaine ouverture

    def _postit(self, parent):
        """Le post-it colle sur l'ecran, avec l'ID et le mot de passe."""
        p = L.p
        pi = tk.Frame(parent, bg="#fff59d", highlightbackground="#e6d65a",
                      highlightthickness=1)
        scotch = tk.Frame(pi, bg="#e9e4cf", width=p(70), height=p(10))
        scotch.pack(pady=(0, p(2)))
        tk.Label(pi, text=ico("📌 ") + "Post-it collé sur l'écran", bg="#fff59d",
                 fg="#6b5a00", font=Theme.f("mini")).pack(anchor="w", padx=p(12),
                                                         pady=(p(2), p(2)))
        tk.Label(pi, text="PC de l'accueil", bg="#fff59d", fg=Theme.TXT,
                 font=Theme.f("h3")).pack(anchor="w", padx=p(12))
        for lib, val in (("ID", TELE_ID), ("Mot de passe", TELE_MDP)):
            l = tk.Frame(pi, bg="#fff59d")
            l.pack(anchor="w", padx=p(12))
            tk.Label(l, text=lib + " :", bg="#fff59d", fg=Theme.TXT2,
                     font=Theme.f("petit"), width=13, anchor="w").pack(side="left")
            tk.Label(l, text=val, bg="#fff59d", fg=Theme.TXT,
                     font=Theme.f("mono")).pack(side="left", padx=(p(4), 0))
        tk.Label(pi, text="(Un mot de passe sur un post-it :\nà ne jamais faire !)",
                 bg="#fff59d", fg="#8a7400", font=Theme.f("petit"),
                 justify="left").pack(anchor="w", padx=p(12), pady=(p(4), p(8)))
        return pi

    # --------------------------------------------- les ecrans du logiciel
    def _tele_vider(self):
        for w in self.app_corps.winfo_children():
            w.destroy()
        self.app_corps.configure(bg="#f4f6f9")
        self.bureau = None

    def _tele_accueil(self):
        """Ecran d'accueil du logiciel : son propre ID a gauche, la connexion
        a un autre ordinateur a droite."""
        p, gris = L.p, "#f4f6f9"
        self._tele_vider()
        c = self.app_corps
        gauche = tk.Frame(c, bg="#e9edf3")
        gauche.place(relx=0, rely=0, relwidth=.4, relheight=1)
        tk.Label(gauche, text="Autoriser le contrôle", bg="#e9edf3", fg=Theme.TXT,
                 font=Theme.f("h3")).pack(anchor="w", padx=p(18), pady=(p(22), p(12)))
        for lib, val in (("Ton ID", "482 117 093"), ("Mot de passe", "x7k2")):
            tk.Label(gauche, text=lib, bg="#e9edf3", fg=Theme.TXT3,
                     font=Theme.f("petit")).pack(anchor="w", padx=p(18))
            tk.Label(gauche, text=val, bg="#e9edf3", fg=Theme.TXT,
                     font=Theme.f("score")).pack(anchor="w", padx=p(18), pady=(0, p(8)))
        tk.Label(gauche, text="Ne donne ces codes qu'à une personne de confiance : "
                              "avec eux, on contrôle ton ordinateur.",
                 bg="#e9edf3", fg=Theme.ROUGE_D, font=Theme.f("petit"),
                 wraplength=p(240), justify="left").pack(anchor="w", padx=p(18),
                                                         pady=(p(6), 0))

        droite = tk.Frame(c, bg=gris)
        droite.place(relx=.4, rely=0, relwidth=.6, relheight=1)
        tk.Label(droite, text="Contrôler un ordinateur distant", bg=gris,
                 fg=Theme.TXT, font=Theme.f("h3")).pack(anchor="w", padx=p(22),
                                                       pady=(p(22), p(12)))
        tk.Label(droite, text="ID du partenaire", bg=gris, fg=Theme.TXT3,
                 font=Theme.f("petit")).pack(anchor="w", padx=p(22))
        cadre = tk.Frame(droite, bg=Theme.BLEU)
        cadre.pack(fill="x", padx=p(22), pady=(p(2), p(10)))
        filtre = (self.register(lambda t: len(t) <= 13 and all(
            ch.isdigit() or ch == " " for ch in t)), "%P")
        self.tele_id = tk.Entry(cadre, font=Theme.f("score"), relief="flat",
                                bg=Theme.BLANC, fg=Theme.TXT, validate="key",
                                validatecommand=filtre, insertbackground=Theme.BLEU)
        self.tele_id.pack(fill="x", padx=2, pady=2, ipady=p(4), ipadx=p(6))
        self.tele_id.bind("<Return>", lambda e: self._tele_verifier_id())
        BoutonWidget(droite, "Se connecter", self._tele_verifier_id, gris,
                     couleur=Theme.BLEU, police="h3", pady=p(10)).pack(
            fill="x", padx=p(22))
        self.tele_msg = tk.Label(droite, text="", bg=gris, fg=Theme.ROUGE_D,
                                 font=Theme.f("petit"))
        self.tele_msg.pack(anchor="w", padx=p(22), pady=(p(6), 0))
        tk.Label(droite, text="Récents", bg=gris, fg=Theme.TXT3,
                 font=Theme.f("petit")).pack(anchor="w", padx=p(22), pady=(p(8), p(2)))
        recent = tk.Label(droite, text=ico("🖥 ") + "%s     %s" % (TELE_PC, TELE_ID),
                          bg=Theme.BLANC, fg=Theme.TXT, font=Theme.f("petit"),
                          anchor="w", padx=p(10), pady=p(6), cursor="hand2")
        recent.pack(fill="x", padx=p(22))
        recent.bind("<Button-1>", lambda e: (self.tele_id.delete(0, "end"),
                                             self.tele_id.insert(0, TELE_ID)))
        self.tele_id.focus_set()

    def _tele_verifier_id(self):
        chiffres = self.tele_id.get().replace(" ", "")
        if not chiffres:
            self.tele_msg.configure(text="Tape l'ID de l'ordinateur à contrôler.")
        elif chiffres != TELE_ID.replace(" ", ""):
            self.tele_msg.configure(text="Aucun ordinateur avec cet ID. "
                                         "Regarde le post-it !")
        else:
            self._tele_mot_de_passe()

    def _tele_mot_de_passe(self):
        """La boite « Authentification » du logiciel."""
        p = L.p
        voile = tk.Frame(self.app_corps, bg="#c9cfd8")
        voile.place(relx=0, rely=0, relwidth=1, relheight=1)
        boite = tk.Frame(voile, bg=Theme.BLANC, highlightbackground="#8b95a7",
                         highlightthickness=1)
        boite.place(relx=.5, rely=.5, anchor="center")
        tk.Label(boite, text="Authentification", bg="#1f2733", fg=Theme.BLANC,
                 font=Theme.f("h3"), anchor="w", padx=p(12), pady=p(6)).pack(fill="x")
        tk.Label(boite, text="Mot de passe de %s :" % TELE_PC, bg=Theme.BLANC,
                 fg=Theme.TXT, font=Theme.f("base")).pack(anchor="w", padx=p(18),
                                                         pady=(p(14), p(4)))
        cadre = tk.Frame(boite, bg=Theme.BLEU)
        cadre.pack(fill="x", padx=p(18))
        mdp = tk.Entry(cadre, font=Theme.f("score"), relief="flat", show="●",
                       bg=Theme.BLANC, width=14)
        mdp.pack(fill="x", padx=2, pady=2, ipady=p(3), ipadx=p(6))
        msg = tk.Label(boite, text="", bg=Theme.BLANC, fg=Theme.ROUGE_D,
                       font=Theme.f("petit"))
        msg.pack(anchor="w", padx=p(18), pady=(p(4), 0))

        def valider():
            if mdp.get().strip() == TELE_MDP:
                self._tele_connexion()
            else:
                msg.configure(text="Mot de passe incorrect.")
                mdp.delete(0, "end")

        boutons = tk.Frame(boite, bg=Theme.BLANC)
        boutons.pack(padx=p(18), pady=(p(8), p(16)))
        BoutonWidget(boutons, "Se connecter", valider, Theme.BLANC,
                     couleur=Theme.BLEU, police="h3", padx=p(18)).pack(side="left")
        BoutonWidget(boutons, "Annuler", voile.destroy, Theme.BLANC,
                     couleur=Theme.GRIS_CLR, texte_couleur=Theme.TXT2, police="h3",
                     padx=p(18)).pack(side="left", padx=(p(8), 0))
        mdp.bind("<Return>", lambda e: valider())
        mdp.focus_set()

    def _tele_connexion(self):
        """Petite animation de connexion, puis la session s'ouvre."""
        p, gris = L.p, "#f4f6f9"
        self._tele_vider()
        jeton = self.tele_jeton
        c = self.app_corps
        centre = tk.Frame(c, bg=gris)
        centre.place(relx=.5, rely=.45, anchor="center")
        tk.Label(centre, text="Connexion à %s" % TELE_PC, bg=gris, fg=Theme.TXT,
                 font=Theme.f("h2")).pack(pady=(0, p(12)))
        barre = tk.Canvas(centre, width=p(320), height=p(10), bg="#dde2ea",
                          highlightthickness=0)
        barre.pack()
        remplie = barre.create_rectangle(0, 0, 0, p(10), fill=Theme.BLEU, outline="")
        etape = tk.Label(centre, text="", bg=gris, fg=Theme.TXT2,
                         font=Theme.f("petit"))
        etape.pack(pady=(p(10), 0))
        textes = ["Recherche de %s…" % TELE_ID, "Vérification du mot de passe…",
                  "Chiffrement de la session…", "Connecté ✓"]

        def suite(i):
            if jeton != self.tele_jeton or not barre.winfo_exists():
                return
            if i < len(textes):
                etape.configure(text=textes[i])
                barre.coords(remplie, 0, 0, p(320) * (i + 1) / len(textes), p(10))
                self.after(450, lambda: suite(i + 1))
            else:
                self.se_connecter()

        suite(0)

    def se_connecter(self):
        """La session est ouverte : le bureau du PC distant, en vrai."""
        p = L.p
        if not self.viewer_ouvert or self.viewer_reduit:
            self._viewer_afficher()
        self._tele_vider()
        c = self.app_corps
        c.configure(bg="#1b2230")     # sous le bureau distant : sa barre des taches
        outils = tk.Frame(c, bg="#e8ebf0")
        outils.pack(fill="x")
        for menu in ("Actions", "Affichage", "Fichiers", "Communiquer"):
            tk.Label(outils, text=menu, bg="#e8ebf0", fg=Theme.TXT2,
                     font=Theme.f("petit")).pack(side="left", padx=(p(12), 0), pady=p(5))
        BoutonWidget(outils, "Fin de session", self._tele_accueil, "#e8ebf0",
                     couleur=Theme.ROUGE_D, police="petit", padx=p(10),
                     pady=p(3)).pack(side="right", padx=p(8))
        tk.Label(outils, text="● Connecté à " + TELE_PC, bg="#e8ebf0",
                 fg=Theme.VERT_TXT, font=Theme.f("petit")).pack(side="right",
                                                                padx=p(6))
        W, H, TB = 700, 296, 28
        self.bureau = tk.Canvas(c, width=p(W), height=p(H), highlightthickness=0,
                                bg="#1e4f9c")
        self.bureau.pack()
        self._degrade(self.bureau, p(W), p(H - TB), "#1d4b94", "#3d7fd6")
        b = self.bureau
        # la barre des taches du PC distant
        b.create_rectangle(0, p(H - TB), p(W), p(H), fill="#1b2230", outline="")
        for dx, dy in ((0, 0), (8, 0), (0, 8), (8, 8)):
            b.create_rectangle(p(14 + dx), p(H - TB + 6 + dy), p(20 + dx),
                               p(H - TB + 12 + dy), fill="#4ba3ff", outline="")
        rrect(b, p(38), p(H - TB + 5), p(190), p(H - 5), p(4), fill="#2b3446",
              outline="")
        b.create_text(p(48), p(H - TB / 2), text="Rechercher", anchor="w",
                      font=Theme.f("petit"), fill="#8b95a7")
        # le PC distant a sa propre batterie (un portable, a 82 %)
        self._horloge(b, p(W - 10), p(H - TB), p(TB), "horloge_distante",
                      batterie=(82, False))
        b.create_text(p(W / 2), p(16), text=TELE_PC, font=Theme.f("mini"),
                      fill="#bcd3f5")
        self._dessiner_fichiers()
        if self.taches["malware"]:
            self._notif_menace()

    # --------------------------------------------- le bureau et ses fichiers
    def _tirer_fichiers(self):
        """7 fichiers sains et un virus deguise, melanges : tire au hasard a
        chaque partie."""
        virus = random.choice(DEGUISEMENTS_VIRUS)
        fichiers = [(f, False) for f in FICHIERS_SAINS] + [(virus, True)]
        random.shuffle(fichiers)
        self.fichiers_bureau = fichiers
        self.fichier_choisi = None

    def _dessiner_fichiers(self):
        p = L.p
        b = self.bureau
        b.delete("fichier")
        self.halos = {}
        self.fichier_choisi = None
        for i, (f, est_virus) in enumerate(self.fichiers_bureau):
            if est_virus and self.taches["malware"]:
                continue
            nom, emo, repli = f[0], f[1], f[2]
            col, rangee = i % 4, i // 4
            x, y = p(80 + col * 150), p(62 + rangee * 116)
            tag = "f%d" % i
            tags = ("fichier", tag)
            if est_virus:
                self.tag_virus = tag
            self.halos[i] = rrect(b, x - p(56), y - p(30), x + p(56), y + p(54),
                                  p(6), fill="", outline="", tags=tags)
            b.create_text(x, y, text=ico(emo, repli), font=Theme.f("ico2"),
                          fill=Theme.BLANC, tags=tags)
            b.create_text(x, y + p(36), text=nom, font=Theme.f("petit"),
                          fill=Theme.BLANC, tags=tags, width=p(108), justify="center")
            b.tag_bind(tag, "<Button-1>", lambda e, k=i: self.clic_fichier(k))
            b.tag_bind(tag, "<Enter>", lambda e: b.configure(cursor="hand2"))
            b.tag_bind(tag, "<Leave>", lambda e: b.configure(cursor=""))

    def clic_fichier(self, k):
        """Selectionne un fichier et ouvre sa fenetre « Proprietes ». Pas de
        penalite ici : on a le droit d'inspecter."""
        if self.taches["malware"] or self.bureau is None:
            return
        b = self.bureau
        for halo in self.halos.values():
            b.itemconfigure(halo, outline="", fill="")
        b.itemconfigure(self.halos[k], outline="#9cc3ff", width=2, fill="#4f7fc4")
        b.tag_raise("f%d" % k)
        self.fichier_choisi = k
        self._fenetre_proprietes(k)

    def _bouton_cv(self, x1, y1, x2, y2, texte, fond, couleur_txt, commande):
        b, tag = self.bureau, "btn%d" % random.randint(0, 10 ** 9)
        rrect(b, x1, y1, x2, y2, L.p(4), fill=fond, outline="", tags=("props", tag))
        b.create_text((x1 + x2) / 2, (y1 + y2) / 2, text=texte, font=Theme.f("h3"),
                      fill=couleur_txt, tags=("props", tag))
        b.tag_bind(tag, "<Button-1>", lambda e: commande())
        b.tag_bind(tag, "<Enter>", lambda e: b.configure(cursor="hand2"))
        b.tag_bind(tag, "<Leave>", lambda e: b.configure(cursor=""))

    def _fenetre_proprietes(self, k):
        """La fenetre « Proprietes » de Windows, dessinee sur le bureau distant."""
        p, b = L.p, self.bureau
        b.delete("props")
        nom, _, _, typ, taille, date, editeur = self.fichiers_bureau[k][0]
        x1, y1, x2, y2 = p(352), p(28), p(690), p(262)
        b.create_rectangle(x1 + p(5), y1 + p(5), x2 + p(5), y2 + p(5),
                           fill="#123058", outline="", tags="props")
        b.create_rectangle(x1, y1, x2, y2, fill=Theme.BLANC, outline="#9aa3b2",
                           tags="props")
        b.create_rectangle(x1, y1, x2, y1 + p(28), fill="#f0f2f5", outline="",
                           tags="props")
        b.create_text(x1 + p(12), y1 + p(14), anchor="w", tags="props",
                      text=tronquer("Propriétés de " + nom, Theme.f("petit"), p(290)),
                      font=Theme.f("petit"), fill=Theme.TXT)
        croix = b.create_text(x2 - p(14), y1 + p(14), text="✕", font=Theme.f("h3"),
                              fill=Theme.TXT2, tags="props")
        b.tag_bind(croix, "<Button-1>", lambda e: self._fermer_proprietes())
        lignes = [("Nom", nom), ("Type", typ), ("Taille", taille), ("Créé", date),
                  ("Éditeur", editeur)]
        for i, (lib, val) in enumerate(lignes):
            y = y1 + p(48) + i * p(26)
            b.create_text(x1 + p(16), y, anchor="w", text=lib + " :", tags="props",
                          font=Theme.f("petit"), fill=Theme.TXT3)
            b.create_text(x1 + p(88), y, anchor="w", tags="props",
                          text=tronquer(val, Theme.f("h3"), x2 - x1 - p(100)),
                          font=Theme.f("h3"), fill=Theme.TXT)
        self._bouton_cv(x1 + p(16), y2 - p(42), x1 + p(176), y2 - p(12),
                        ico("🗑 ") + "Supprimer", Theme.ROUGE_D, Theme.BLANC,
                        self.nettoyer)
        self._bouton_cv(x2 - p(116), y2 - p(42), x2 - p(16), y2 - p(12),
                        "Fermer", "#e3e7ee", Theme.TXT, self._fermer_proprietes)

    def _fermer_proprietes(self):
        if self.bureau is not None:
            self.bureau.delete("props")
            for halo in self.halos.values():
                self.bureau.itemconfigure(halo, outline="", fill="")
        self.fichier_choisi = None

    def _notif_menace(self):
        """Notification « Securite Windows » en bas a droite du PC distant."""
        p, b = L.p, self.bureau
        x2, y2 = p(690), p(262)
        rrect(b, x2 - p(250), y2 - p(58), x2, y2, p(6), fill="#2b3446",
              outline="", tags="notif")
        b.create_text(x2 - p(236), y2 - p(40), anchor="w", tags="notif",
                      text="Sécurité Windows", font=Theme.f("mini"), fill="#8b95a7")
        b.create_text(x2 - p(236), y2 - p(20), anchor="w", tags="notif",
                      text=ico("✅ ") + "Menace supprimée. PC propre !",
                      font=Theme.f("h3"), fill=Theme.BLANC)

    def reset_distant(self):
        """Nouvelle partie : le PC distant est a nouveau infecte, la session
        fermee, un nouveau deguisement tire au hasard."""
        self._tirer_fichiers()
        self._viewer_fermer()
        self.local_cv.itemconfigure("bulle", state="normal")
        self.status_distant.configure(text="")

    def _memo_extensions(self, parent):
        """Le petit rectangle a cote de l'ecran : ce que dit la fin d'un nom
        de fichier, et pourquoi un programme est dangereux. Court, lisible."""
        p = L.p
        memo = tk.Frame(parent, bg=Theme.AMBRE_FND, highlightbackground="#f0dca0",
                        highlightthickness=1, width=p(290))
        tk.Label(memo, text=ico("🔎 ") + "La fin du nom dit ce qu'est le fichier",
                 bg=Theme.AMBRE_FND, fg="#7a5c00", font=Theme.f("h3"),
                 anchor="w", wraplength=p(260), justify="left").pack(
            fill="x", padx=p(12), pady=(p(10), p(6)))
        lignes = [
            (".jpg  .png", "une image", False),
            (".docx  .pdf  .txt", "un document", False),
            (".mp3  .mp4", "un son, une vidéo", False),
            (".exe  .scr  .bat", "un PROGRAMME", True),
        ]
        for ext, sens, danger in lignes:
            l = tk.Frame(memo, bg=Theme.AMBRE_FND)
            l.pack(fill="x", padx=p(12))
            tk.Label(l, text=ext, bg=Theme.AMBRE_FND,
                     fg=Theme.ROUGE_D if danger else Theme.TXT,
                     font=Theme.f("mono"), anchor="w", width=18).pack(side="left")
            tk.Label(l, text="→ " + sens, bg=Theme.AMBRE_FND,
                     fg=Theme.ROUGE_D if danger else Theme.TXT2,
                     font=Theme.f("petit"), anchor="w").pack(side="left")
        tk.Frame(memo, bg="#f0dca0", height=1).pack(fill="x", padx=p(12), pady=p(8))
        tk.Label(memo, text="Une image ou un document s'ouvre, et c'est tout. "
                            "Un programme, lui, donne des ordres à l'ordinateur : "
                            "il peut lire, copier, effacer ou envoyer tes fichiers.",
                 bg=Theme.AMBRE_FND, fg=Theme.TXT, font=Theme.f("petit"),
                 wraplength=p(260), justify="left").pack(fill="x", padx=p(12))
        tk.Label(memo, text="Un virus est un programme déguisé : "
                            "« photo.jpg.exe » n'est pas une photo. "
                            "Regarde toujours ce qu'il y a après le DERNIER point.",
                 bg=Theme.AMBRE_FND, fg=Theme.ROUGE_D, font=Theme.f("petit"),
                 wraplength=p(260), justify="left").pack(fill="x", padx=p(12),
                                                         pady=(p(8), p(12)))
        return memo

    def _degrade(self, cv, w, h, c1, c2):
        """Faux degrade : une ligne par pixel (le CSS ferait un linear-gradient)."""
        r1, g1, b1 = self.winfo_rgb(c1)
        r2, g2, b2 = self.winfo_rgb(c2)
        for i in range(h):
            t = i / max(1, h - 1)
            cv.create_line(0, i, w, i, fill="#%02x%02x%02x" % (
                int((r1 + (r2 - r1) * t) / 256), int((g1 + (g2 - g1) * t) / 256),
                int((b1 + (b2 - b1) * t) / 256)))

    def nettoyer(self):
        if (self.fichier_choisi is None or self.taches["malware"]
                or getattr(self, "suppression_en_cours", False)):
            return
        k = self.fichier_choisi
        f, est_virus = self.fichiers_bureau[k]
        if not est_virus:
            # un fichier sain supprime : c'est une erreur, et ca coute une vie
            self._fermer_proprietes()
            self.bureau.itemconfigure(self.halos[k], outline=Theme.ROUGE, width=3,
                                      fill="#7a2a3a")
            self.status_distant.configure(
                text="« %s » était un fichier sain ! Regarde mieux ses propriétés."
                     % f[0], fg=Theme.ROUGE_D)
            self.erreur("Fichier sain supprimé")
            return
        self.suppression_en_cours = True
        self.status_distant.configure(text="Suppression en cours…", fg=Theme.TXT2)

        def fini(res):
            self.suppression_en_cours = False
            if res.get("error"):
                self.status_distant.configure(text="Impossible de supprimer.",
                                              fg=Theme.ROUGE_D)
                return
            self.status_distant.configure(text=ico("✅ ") + "Virus supprimé, PC propre !",
                                          fg=Theme.VERT_TXT)
            TEMOIN.evenement("Fichier « virus » supprimé du poste infecté")
            self.taches["malware"] = True
            if self.bureau is not None:
                self._fermer_proprietes()
                self.bureau.delete(self.tag_virus)
                self._notif_menace()
            self.maj_taches()

        self.en_fond(action_delete_malware, fini)

    # ---------------------------------------------------- mission 5 : NTFS
    def _ecran_ntfs(self, f):
        p = L.p
        centre = tk.Frame(f, bg=Theme.BLANC)
        centre.place(relx=.5, rely=.5, anchor="center")
        tk.Label(centre, text=ico("📁 ") + "Dossier « %s »" % NOM_DOSSIER,
                 bg=Theme.BLANC, fg=Theme.TXT, font=Theme.f("titre")).pack()
        tk.Label(centre, text="Les droits NTFS décident qui peut LIRE et qui peut "
                              "ÉCRIRE dans un dossier.", bg=Theme.BLANC,
                 fg=Theme.TXT2, font=Theme.f("petit")).pack(pady=(p(6), p(10)))
        but = tk.Frame(centre, bg=Theme.AMBRE_FND, highlightbackground="#f0dca0",
                       highlightthickness=1)
        but.pack(fill="x")
        tk.Label(but, text="Le règlement de l'entreprise est dans ce dossier. Aujourd'hui, "
                           "n'importe qui peut le modifier, même un inconnu ! Donne à "
                           "chacun le bon niveau d'accès : ni trop, ni trop peu.",
                 bg=Theme.AMBRE_FND, fg="#7a5c00", font=Theme.f("petit"),
                 wraplength=p(520), justify="left").pack(padx=p(16), pady=p(9))

        tableau = tk.Frame(centre, bg=Theme.BLANC)
        tableau.pack(fill="x", pady=(p(12), 0))
        self.btns_droits = {}
        self.lignes_droits = {}
        for g in GROUPES:
            ligne = tk.Frame(tableau, bg=Theme.BLANC)
            self.lignes_droits[g["id"]] = ligne
            ligne.pack(fill="x")
            # l'icone dans une case de largeur fixe : les noms s'alignent
            # (certains emoji sont plus larges que d'autres)
            case = tk.Frame(ligne, bg=Theme.BLANC, width=p(34), height=p(30))
            case.pack(side="left")
            case.pack_propagate(False)
            tk.Label(case, text=ico(*g["ico"]), bg=Theme.BLANC, fg=Theme.TXT,
                     font=Theme.f("h3")).pack(expand=True)
            tk.Label(ligne, text=g["nom"], bg=Theme.BLANC, fg=Theme.TXT,
                     font=Theme.f("h3"), anchor="w",
                     width=19).pack(side="left", pady=p(7))
            self.btns_droits[g["id"]] = {}
            for niveau, libelle in reversed(NIVEAUX_DROITS):
                b = BoutonWidget(ligne, libelle,
                                 lambda gid=g["id"], n=niveau:
                                 self.choisir_droit(gid, n), Theme.BLANC,
                                 couleur=Theme.GRIS_CLR, texte_couleur=Theme.TXT,
                                 police="petit", padx=p(12), pady=p(8))
                b.pack(side="right", padx=p(3))
                self.btns_droits[g["id"]][niveau] = b
            tk.Frame(tableau, bg="#eeeeee", height=1).pack(fill="x")

        self.ntfs_btn = BoutonWidget(centre, "Valider (choisis pour chacun)",
                                     self.valider_ntfs, Theme.BLANC,
                                     couleur=Theme.GRIS, largeur=p(320))
        self.ntfs_btn.pack(pady=p(16))
        self.ntfs_btn.configurer(actif=False)
        self.ntfs_status = tk.Label(centre, text="", bg=Theme.BLANC, fg=Theme.TXT2,
                                    font=Theme.f("petit"))
        self.ntfs_status.pack()
        self.ntfs_indice_lbl = tk.Label(centre, text="", bg=Theme.BLANC,
                                        font=Theme.f("petit"), wraplength=p(520),
                                        justify="left")
        self.ntfs_indice_lbl.pack(pady=(p(4), 0))
        self.ntfs_indice_btn = self.bouton_indice(centre, INDICES_NTFS,
                                                  self.ntfs_indice_lbl)
        self.ntfs_indice_btn.pack(pady=(p(6), p(4)), before=self.ntfs_indice_lbl)

    def choisir_droit(self, gid, niveau):
        if self.taches["ntfs"]:
            return
        self.choix_droits[gid] = niveau
        for n, b in self.btns_droits[gid].items():
            actif = n == niveau
            b.configurer(couleur=Theme.BLEU if actif else Theme.GRIS_CLR,
                         texte_couleur=Theme.BLANC if actif else Theme.TXT,
                         actif=True)
        # pas de penalite ici : on a le droit d'hesiter. On paie en VALIDANT.
        self.ntfs_status.configure(text="")
        self.maj_bouton_ntfs()

    def melanger_droits(self):
        """Les boutons Aucun / Lecture / Lecture + Ecriture changent de place
        a chaque partie (et chaque manche) : pas de clics par habitude."""
        for gid, boutons in self.btns_droits.items():
            ordre = list(boutons)
            random.shuffle(ordre)
            for b in boutons.values():
                b.pack_forget()
            for n in reversed(ordre):       # side="right" : on pose de droite a gauche
                boutons[n].pack(side="right", padx=L.p(3))

    def droits_corrects(self):
        return all(self.choix_droits.get(g) == n
                   for g, n in DROITS_ATTENDUS.items())

    def maj_bouton_ntfs(self):
        if self.taches["ntfs"]:
            self.ntfs_btn.configurer(texte="✓ Droits appliqués", couleur=Theme.VERT,
                                     actif=False)
        elif all(g["id"] in self.choix_droits for g in GROUPES):
            self.ntfs_btn.configurer(texte="Valider les droits", couleur=Theme.VERT,
                                     actif=True)
        else:
            self.ntfs_btn.configurer(texte="Valider (choisis pour chacun)",
                                     couleur=Theme.GRIS, actif=False)

    def valider_ntfs(self):
        if self.taches["ntfs"] or getattr(self, "ntfs_en_cours", False):
            return
        if not all(g["id"] in self.choix_droits for g in GROUPES):
            return
        if not self.droits_corrects():
            # mauvaise configuration validee : la, on perd une vie
            self.ntfs_status.configure(
                text=ico("⚠ ") + "Ce n'est pas la bonne configuration. Quelqu'un a "
                     "trop de droits, ou pas assez. Corrige et revalide.",
                fg=Theme.ROUGE_D)
            TEMOIN.evenement("Droits NTFS : mauvaise configuration validée")
            self.erreur("Mauvaise configuration")
            return
        self.ntfs_en_cours = True
        self.ntfs_status.configure(text="Application des droits…", fg=Theme.TXT2)
        regles = [(g["id"], self.choix_droits[g["id"]]) for g in GROUPES]

        def fini(res):
            self.ntfs_en_cours = False
            if res.get("error"):
                self.ntfs_status.configure(text="Échec : " + res["error"][:80],
                                           fg=Theme.ROUGE_D)
                return
            self.ntfs_status.configure(text="✓ Droits appliqués avec succès !",
                                       fg=Theme.VERT_TXT)
            TEMOIN.evenement("Droits NTFS appliqués sur le dossier partagé")
            self.taches["ntfs"] = True
            self.maj_taches()
            self.maj_bouton_ntfs()

        self.en_fond(lambda: action_apply_ntfs(regles), fini)

    # ------------------------------------ mission 6 : portail d'applications
    def _ecran_apps(self, f):
        """Deux zones : les cartes des applications (liste qui defile) et le
        guide (conseils, indices, bouton Installer)."""
        p = L.p
        tk.Label(f, text=ico("💻 ") + "Portail d'applications ATRE", bg=Theme.BLANC,
                 fg=Theme.TXT, font=Theme.f("titre")).pack(pady=(p(12), p(2)))
        tk.Label(f, text="Ton nouvel ordinateur pour l'école est tout neuf. "
                         "Choisis les applications à installer.", bg=Theme.BLANC,
                 fg=Theme.TXT2, font=Theme.f("petit")).pack(pady=(0, p(10)))
        ligne = tk.Frame(f, bg=Theme.BLANC)
        ligne.pack()

        # --- zone 1 : les cartes, dans une liste qui defile ---------------
        self.APP_CW, self.APP_CH, self.APP_G = p(262), p(126), p(12)
        largeur = 3 * self.APP_CW + 4 * self.APP_G
        gauche = tk.Frame(ligne, bg=Theme.ROSE_FOND, highlightthickness=1,
                          highlightbackground=Theme.ROSE_BORD)
        gauche.pack(side="left", anchor="n")
        self.apps_cv = tk.Canvas(gauche, width=largeur, height=p(440),
                                 bg=Theme.ROSE_FOND, highlightthickness=0,
                                 yscrollincrement=p(34))
        self.apps_barre = tk.Scrollbar(gauche, orient="vertical",
                                       command=self.apps_cv.yview)
        self.apps_cv.configure(yscrollcommand=self.apps_barre.set)
        self.apps_cv.pack(side="left")
        self.apps_barre.pack(side="left", fill="y")
        # la molette ne fait defiler la liste que quand la souris est dessus
        self.apps_cv.bind("<Enter>", lambda e: self._apps_molette(True))
        self.apps_cv.bind("<Leave>", lambda e: self._apps_molette(False))
        self.apps_particules = Particules(self.moteur, self.apps_cv)

        # --- zone 2 : le guide ---------------------------------------------
        droite = tk.Frame(ligne, bg=Theme.BLANC, width=p(330), height=p(548))
        droite.pack(side="left", anchor="n", padx=(p(16), 0))
        droite.pack_propagate(False)
        guide = tk.Frame(droite, bg=Theme.AMBRE_FND, highlightthickness=1,
                         highlightbackground="#f0dca0")
        guide.pack(fill="x")
        tk.Label(guide, text=ico("🧭 ") + "Ton guide", bg=Theme.AMBRE_FND,
                 fg="#7a5c00", font=Theme.f("h2"), anchor="w").pack(
            fill="x", padx=p(14), pady=(p(10), p(4)))
        self.apps_conseil = tk.Label(guide, text="", bg=Theme.AMBRE_FND,
                                     fg=Theme.TXT, font=Theme.f("base"),
                                     wraplength=p(296), justify="left", anchor="w",
                                     height=3)
        self.apps_conseil.pack(fill="x", padx=p(14))
        self.apps_compteur = tk.Label(guide, text="", bg=Theme.AMBRE_FND,
                                      fg=Theme.TXT2, font=Theme.f("h3"), anchor="w")
        self.apps_compteur.pack(fill="x", padx=p(14), pady=(p(4), 0))
        # le quota : combien d'applications de travail il faut, combien sont
        # trouvees (mis a jour a chaque validation, pas a chaque clic)
        quota = tk.Frame(guide, bg=Theme.BLANC, highlightthickness=1,
                         highlightbackground="#f0dca0")
        quota.pack(fill="x", padx=p(14), pady=(p(8), p(12)))
        nb = sum(1 for a in APPS if a[6])
        tk.Label(quota, text="Applications de travail nécessaires : %d" % nb,
                 bg=Theme.BLANC, fg=Theme.TXT, font=Theme.f("h3"), anchor="w").pack(
            fill="x", padx=p(10), pady=(p(6), p(4)))
        self.apps_quota_cv = tk.Canvas(quota, width=p(280), height=p(24),
                                       bg=Theme.BLANC, highlightthickness=0)
        self.apps_quota_cv.pack(anchor="w", padx=p(10))
        self.apps_quota_cases = []
        for i in range(nb):
            x = i * p(46)
            self.apps_quota_cases.append(rrect(
                self.apps_quota_cv, x + 1, 1, x + p(40), p(23), p(6),
                fill=Theme.GRIS_CLR, outline=Theme.BORD2))
        self.apps_quota_txt = tk.Label(quota, text="", bg=Theme.BLANC,
                                       fg=Theme.TXT2, font=Theme.f("petit"),
                                       anchor="w", wraplength=p(270), justify="left")
        self.apps_quota_txt.pack(fill="x", padx=p(10), pady=(p(4), p(8)))

        self.apps_btn = BoutonWidget(droite, "Installer ma sélection",
                                     self.valider_apps, Theme.BLANC,
                                     couleur=Theme.VERT, police="h2",
                                     largeur=p(330), pady=p(13))
        self.apps_btn.pack(pady=(p(14), 0))
        self.apps_status = tk.Label(droite, text="", bg=Theme.BLANC,
                                    fg=Theme.ROUGE_D, font=Theme.f("petit"),
                                    wraplength=p(326), justify="left")
        self.apps_status.pack(fill="x", pady=(p(8), 0))
        # indices (le systeme commun a tous les mini-jeux)
        self.apps_aide = tk.Frame(droite, bg=Theme.BLANC)
        self.apps_aide.pack(fill="x")
        self.apps_indice_lbl = tk.Label(self.apps_aide, text="", bg=Theme.BLANC,
                                        font=Theme.f("petit"), wraplength=p(326),
                                        justify="left")
        self.apps_indice_btn = self.bouton_indice(self.apps_aide, INDICES_APPS,
                                                  self.apps_indice_lbl)
        self.apps_indice_btn.pack(pady=(p(6), p(4)))
        self.apps_indice_lbl.pack(fill="x")
        # l'ecran de reussite, cache jusqu'a la victoire
        self.apps_bravo = tk.Frame(droite, bg=Theme.VERT_FOND, highlightthickness=2,
                                   highlightbackground=Theme.VERT)
        tk.Label(self.apps_bravo, text=ico("🎉 ") + "Ordinateur prêt !",
                 bg=Theme.VERT_FOND, fg=Theme.VERT_TXT, font=Theme.f("h2")).pack(
            anchor="w", padx=p(14), pady=(p(10), p(4)))
        tk.Label(self.apps_bravo, text=MSG_REUSSITE_APPS, bg=Theme.VERT_FOND,
                 fg=Theme.TXT, font=Theme.f("petit"), wraplength=p(296),
                 justify="left").pack(anchor="w", padx=p(14), pady=(0, p(12)))

        self.apps_choix = set()
        self.apps_verdicts, self.apps_trouvees = {}, None
        self.apps_ordre = [a[0] for a in APPS]
        self.reset_apps()

    def _apps_molette(self, actif):
        if actif:
            self.bind_all("<MouseWheel>", lambda e: self.apps_cv.yview_scroll(
                -1 if e.delta > 0 else 1, "units"))
            self.bind_all("<Button-4>", lambda e: self.apps_cv.yview_scroll(-1, "units"))
            self.bind_all("<Button-5>", lambda e: self.apps_cv.yview_scroll(1, "units"))
        else:
            for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                self.unbind_all(seq)

    def _dessiner_apps(self):
        """Une carte par application : icone, nom, a quoi elle sert, et une
        pastille de selection en haut a droite."""
        p, cv = L.p, self.apps_cv
        cv.delete("all")
        CW, CH, G = self.APP_CW, self.APP_CH, self.APP_G
        donnees = {a[0]: a for a in APPS}
        self.apps_items = {}
        for i, cle in enumerate(self.apps_ordre):
            _, nom, emo, repli, teinte, desc, _utile = donnees[cle]
            x, y = G + (i % 3) * (CW + G), G + (i // 3) * (CH + G)
            t = "app_" + cle
            it = {"x": x, "y": y}
            it["fond"] = rrect(cv, x, y, x + CW, y + CH, L.RAYON, fill=Theme.BLANC,
                               outline=Theme.BORD2, width=1, tags=(t,))
            rrect(cv, x + p(14), y + p(16), x + p(70), y + p(72), p(12), fill=teinte,
                  outline="", tags=(t,))
            cv.create_text(x + p(42), y + p(44), text=ico(emo, repli), tags=(t,),
                           font=Theme.f("ico") if Theme.EMOJI else Theme.f("h2"),
                           fill=Theme.TXT)
            n = cv.create_text(x + p(82), y + p(14), anchor="nw", text=nom, tags=(t,),
                               font=Theme.f("h3"), fill=Theme.TXT,
                               width=CW - p(82) - p(38))
            bas_nom = cv.bbox(n)[3]
            cv.create_text(x + p(82), bas_nom + p(4), anchor="nw", text=desc,
                           tags=(t,), font=Theme.f("petit"), fill=Theme.TXT2,
                           width=CW - p(82) - p(12))
            cx, cy, r = x + CW - p(20), y + p(22), p(10)
            it["centre"] = (cx, cy, r)
            it["rond"] = cv.create_oval(cx - r, cy - r, cx + r, cy + r, width=2,
                                        fill=Theme.BLANC, outline=Theme.GRIS, tags=(t,))
            # la coche est dessinee (un trait), pas un caractere : elle
            # s'affiche quelle que soit la police de la machine
            it["coche"] = cv.create_line(cx - r * .45, cy, cx - r * .1, cy + r * .4,
                                         cx + r * .5, cy - r * .4, fill="",
                                         width=max(2, p(3)), capstyle="round",
                                         joinstyle="round", tags=(t,))
            it["etat"] = cv.create_text(x + p(14), y + CH - p(16), anchor="w",
                                        text="+ Choisir", font=Theme.f("mini"),
                                        fill=Theme.TXT3, tags=(t,))
            it["barre"] = None
            self.apps_items[cle] = it
            cv.tag_bind(t, "<Button-1>", lambda e, c=cle: self.basculer_app(c))
            cv.tag_bind(t, "<Enter>", lambda e, c=cle: self._survol_app(c, True))
            cv.tag_bind(t, "<Leave>", lambda e, c=cle: self._survol_app(c, False))
        lignes = (len(self.apps_ordre) + 2) // 3
        cv.configure(scrollregion=(0, 0, 3 * CW + 4 * G, lignes * (CH + G) + G))

    def _style_app(self, cle, survol=False):
        it, cv = self.apps_items[cle], self.apps_cv
        choisie = cle in self.apps_choix
        verdict = self.apps_verdicts.get(cle) if choisie else None
        if verdict is not None:
            # resultat de la derniere validation, garde tant qu'on n'y touche pas
            cv.itemconfigure(it["fond"], fill=Theme.VERT_FOND if verdict else Theme.ROUGE_FND,
                             outline=Theme.VERT if verdict else Theme.ROUGE, width=3)
            cv.itemconfigure(it["rond"], fill=Theme.VERT if verdict else Theme.ROUGE,
                             outline=Theme.VERT if verdict else Theme.ROUGE)
            cv.itemconfigure(it["coche"], fill=Theme.BLANC)
            cv.itemconfigure(it["etat"], fill=Theme.VERT_TXT if verdict else Theme.ROUGE_D,
                             text="Bon choix" if verdict else "Pas utile pour l'école")
        elif choisie:
            cv.itemconfigure(it["fond"], fill="#eef4ff", outline=Theme.BLEU, width=3)
            cv.itemconfigure(it["rond"], fill=Theme.BLEU, outline=Theme.BLEU)
            cv.itemconfigure(it["coche"], fill=Theme.BLANC)
            cv.itemconfigure(it["etat"], text="Choisie", fill=Theme.BLEU)
        else:
            cv.itemconfigure(it["fond"], fill=Theme.ROSE_PALE if survol else Theme.BLANC,
                             outline=Theme.ROSE if survol else Theme.BORD2, width=1)
            cv.itemconfigure(it["rond"], fill=Theme.BLANC, outline=Theme.GRIS)
            cv.itemconfigure(it["coche"], fill="")
            cv.itemconfigure(it["etat"], text="+ Choisir", fill=Theme.TXT3)

    def _survol_app(self, cle, entre):
        if self.taches["apps"]:
            return
        self.apps_cv.configure(cursor="hand2" if entre else "")
        self._style_app(cle, survol=entre)

    def basculer_app(self, cle):
        """1er clic : l'application est choisie. 2e clic : elle est retiree."""
        if self.taches["apps"] or cle not in self.apps_items:
            return
        self.apps_verdicts.pop(cle, None)       # on y touche : le cadre s'efface
        if cle in self.apps_choix:
            self.apps_choix.discard(cle)
        else:
            self.apps_choix.add(cle)
            self._pop_app(cle)
        # la souris est-elle encore sur la carte ? (clic reel ou appel direct)
        self._style_app(cle, survol="app_" + cle in self.apps_cv.gettags("current"))
        self.apps_status.configure(text="")
        self.maj_apps()

    def _pop_app(self, cle):
        """Petite animation : la pastille grossit avec un rebond, et une
        gerbe de points bleus."""
        cv = self.apps_cv
        cx, cy, r = self.apps_items[cle]["centre"]
        rond = self.apps_items[cle]["rond"]

        def maj(t):
            rr = r * (.4 + .6 * t)
            try:
                cv.coords(rond, cx - rr, cy - rr, cx + rr, cy + rr)
            except tk.TclError:
                pass

        self.moteur.animer(.32, maj, courbe=ease_ressort, cle="pop_" + cle)
        self.apps_particules.gerbe(cx, cy, Theme.BLEU, n=9, duree=.45)

    def maj_apps(self):
        n = len(self.apps_choix)
        conseil = CONSEILS_APPS[0][1]
        for seuil, texte in CONSEILS_APPS:
            if n >= seuil:
                conseil = texte
        if self.taches["apps"]:
            conseil = "Ton ordinateur est prêt : il a tout ce qu'il faut pour travailler !"
        self.apps_conseil.configure(text=conseil)
        self.apps_compteur.configure(
            text="Applications choisies : %d" % n if n else "Aucune application choisie")
        self._maj_quota()
        if self.taches["apps"]:
            self.apps_btn.configurer(texte="✓ Applications installées",
                                     couleur=Theme.VERT, actif=False)
        elif n:
            self.apps_btn.configurer(texte="Installer ma sélection (%d)" % n,
                                     couleur=Theme.VERT, actif=True)
        else:
            self.apps_btn.configurer(texte="Installer ma sélection",
                                     couleur=Theme.GRIS, actif=False)

    def _maj_quota(self):
        """Les cases du quota : remplies selon la DERNIERE validation."""
        nb = len(self.apps_quota_cases)
        trouvees = self.apps_trouvees
        for i, case in enumerate(self.apps_quota_cases):
            plein = trouvees is not None and i < trouvees
            self.apps_quota_cv.itemconfigure(
                case, fill=Theme.VERT if plein else Theme.GRIS_CLR,
                outline=Theme.VERT if plein else Theme.BORD2)
        if trouvees is None:
            texte, couleur = "Valide ta sélection pour savoir combien tu en as trouvé.", Theme.TXT2
        elif trouvees >= nb:
            texte, couleur = "Toutes trouvées !", Theme.VERT_TXT
        else:
            reste = nb - trouvees
            texte = "Trouvées : %d / %d. Il t'en manque %d." % (trouvees, nb, reste)
            couleur = Theme.ROUGE_D
        self.apps_quota_txt.configure(text=texte, fg=couleur)

    def apps_correctes(self):
        utiles = {a[0] for a in APPS if a[6]}
        return utiles - self.apps_choix, self.apps_choix - utiles

    def valider_apps(self):
        """Verifie la selection sans jamais dire QUELLE carte est fausse."""
        if self.taches["apps"] or not self.apps_choix:
            return
        oubliees, en_trop = self.apps_correctes()
        utiles = {a[0] for a in APPS if a[6]}
        self.apps_trouvees = len(utiles & self.apps_choix)
        # chaque application choisie est encadree : vert = juste, rouge = faux
        self.apps_verdicts = {c: c in utiles for c in self.apps_choix}
        for c in self.apps_items:
            self._style_app(c)
        self.maj_apps()
        if oubliees or en_trop:
            if len(self.apps_choix) == len(APPS):
                msg = "Tu as tout installé ! Un ordinateur de travail n'a pas besoin de tout."
            elif oubliees and en_trop:
                msg = ("Il manque des outils de travail, et certaines applications "
                       "choisies ne servent pas pour l'école.")
            elif oubliees:
                msg = "Il manque encore %d outil%s pour travailler." % (
                    len(oubliees), "s" if len(oubliees) > 1 else "")
            else:
                msg = "Certaines applications choisies ne servent pas pour l'école."
            self.apps_status.configure(
                text=ico("⚠ ") + "Il reste des éléments à corriger. " + msg +
                     " Les cadres rouges sont à retirer. Modifie tes choix et "
                     "réessaie.", fg=Theme.ROUGE_D)
            TEMOIN.evenement("Portail d'applications : sélection incorrecte")
            self.erreur("Mauvaise installation")
            return
        # tout est juste : petite installation animee, puis l'ecran de reussite
        self.taches["apps"] = True
        self.apps_status.configure(text="")
        self.apps_cv.configure(cursor="")
        self.apps_cv.yview_moveto(0)
        for cle in self.apps_items:
            self._style_app(cle)
        self._installer_anime()
        self.apps_aide.pack_forget()
        self.apps_bravo.pack(fill="x", pady=(L.p(10), 0))
        TEMOIN.evenement("Portail d'applications : ordinateur préparé")
        self.maj_apps()
        self.maj_taches()

    def _installer_anime(self):
        """Une barre verte se remplit sous chaque application choisie, puis
        elle passe en « Installée », et des confettis tombent."""
        p, cv = L.p, self.apps_cv
        for j, cle in enumerate(c for c in self.apps_ordre if c in self.apps_choix):
            it = self.apps_items[cle]
            x, y = it["x"], it["y"]
            x1, x2 = x + p(96), x + self.APP_CW - p(14)
            yb = y + self.APP_CH - p(16)
            cv.create_line(x1, yb, x2, yb, fill=Theme.RAIL, width=p(6),
                           capstyle="round")
            barre = cv.create_line(x1, yb, x1 + 1, yb, fill=Theme.VERT, width=p(6),
                                   capstyle="round")

            def maj(t, b=barre, x1=x1, x2=x2, yb=yb):
                try:
                    cv.coords(b, x1, yb, x1 + 1 + (x2 - x1 - 1) * t, yb)
                except tk.TclError:
                    pass

            def fin(it=it):
                try:
                    cv.itemconfigure(it["etat"], text="Installée", fill=Theme.VERT_TXT)
                    cv.itemconfigure(it["fond"], outline=Theme.VERT, fill=Theme.VERT_FOND)
                    cv.itemconfigure(it["rond"], fill=Theme.VERT, outline=Theme.VERT)
                except tk.TclError:
                    pass

            self.after(120 * j, lambda m=maj, fi=fin, k=cle: self.moteur.animer(
                .6, m, fin=fi, cle="inst_" + k))
        self.after(900, lambda: self.apps_particules.confettis(
            0, 3 * self.APP_CW + 4 * self.APP_G, n=70))

    def reset_apps(self):
        """Nouvelle partie : aucune application choisie, cartes melangees."""
        self.apps_choix = set()
        self.apps_verdicts = {}
        self.apps_trouvees = None
        random.shuffle(self.apps_ordre)
        self._dessiner_apps()
        self.apps_cv.yview_moveto(0)
        self.apps_status.configure(text="")
        self.apps_bravo.pack_forget()
        self.apps_aide.pack(fill="x", after=self.apps_status)
        self.apps_indice_btn.reset()
        self.maj_apps()

    # =====================================================================
    #  MOTEUR DE PARTIE
    # =====================================================================
    def en_fond(self, fonction, rappel):
        """Commande longue dans un thread, retour dans l'interface.

        Le thread ne touche JAMAIS a Tk : il depose le resultat dans une
        file, que la boucle principale vide toutes les 100 ms. Appeler
        after() depuis un thread marchait "souvent", pas toujours.
        """
        def run():
            try:
                res = fonction()
            except Exception as e:
                res = {"error": str(e)}
            self.retours.put((rappel, res))

        threading.Thread(target=run, daemon=True).start()

    def _vider_retours(self):
        try:
            while True:
                rappel, res = self.retours.get_nowait()
                try:
                    rappel(res)
                except tk.TclError:
                    pass
        except queue.Empty:
            pass
        self.after(100, self._vider_retours)

    def toast(self, msg, couleur=None):
        cv = self.toast_cv
        couleur = couleur or Theme.TXT
        cv.delete("all")
        w = Theme.f("h3").measure(msg) + L.p(44)
        cv.configure(width=w)
        rrect(cv, 0, L.p(2), w, L.p(34), L.p(16), fill=couleur, outline="")
        cv.create_text(w / 2, L.p(18), text=msg, fill=Theme.BLANC,
                       font=Theme.f("h3"))
        cv.place(relx=.5, y=L.p(70), anchor="n")
        # ATTENTION : sur un Canvas, cv.lift() est tag_raise (un element du
        # canvas) et plante sans argument. C'est ce plantage qui empechait
        # fin_partie() de s'executer quand la derniere vie partait.
        tk.Misc.lift(cv)
        if self.job_toast:
            self.after_cancel(self.job_toast)
        self.job_toast = self.after(1800, cv.place_forget)

    def niveau(self):
        return self.score // 500

    def ajouter_points(self, n, raison=""):
        avant = self.niveau()
        self.score += n
        self.maj_hud()
        self.toast("+%d pts%s" % (n, (" — " + raison) if raison else ""), Theme.VERT)
        if self.niveau() > avant:
            self.after(900, lambda: self.toast(
                "Niveau %d : ça accélère !" % self.niveau(), Theme.AMBRE))

    def erreur(self, raison="Erreur"):
        if not self.en_cours or self.vies <= 0:
            return
        self.vies = max(0, self.vies - 1)
        self.maj_hud()
        if self.vies <= 0:
            # mort immediate : fin_partie d'abord, le toast ensuite, pour
            # qu'un souci d'affichage ne puisse jamais empecher la fin
            self.fin_partie("perdu")
            try:
                self.toast(raison + " — plus de vie !", Theme.ROUGE)
            except tk.TclError:
                pass
            return
        self.toast("%s  (−1 vie)" % raison, Theme.ROUGE)

    def maj_hud(self):
        m, s = divmod(max(0, self.temps), 60)
        alerte = self.en_cours and self.mode != "libre" and self.temps <= 30
        if self.mode == "libre":
            texte = ico("⏱ ") + "libre  %d:%02d" % (m, s)
        elif self.mode == "stress":
            texte = "Manche %d · %d:%02d" % (self.manche, m, s)
        else:
            texte = ico("⏱ ") + "%d:%02d" % (m, s)
        self.p_timer.set(texte, fill=Theme.ROUGE_FND if alerte else Theme.GRIS_CLR,
                         fg=Theme.ROUGE_D if alerte else Theme.TXT)
        self.p_score.set(ico("⭐ ", "★ ") + str(self.score), fill=Theme.GRIS_CLR,
                         fg=Theme.TXT)
        # coeurs en caracteres simples (pas d'emoji) : certains Tk affichent
        # un emoji en deux glyphes, ce qui faisait "apparaitre" des coeurs
        vivants = max(0, min(VIES_MAX, self.vies))
        self.p_vies.coeurs(vivants, VIES_MAX)
        if alerte and self.job_pulse is None:
            self._pulse(True)

    def _pulse(self, visible):
        if not (self.en_cours and self.temps <= 30):
            self.job_pulse = None
            return
        if self.p_timer.label:
            self.p_timer.itemconfigure(self.p_timer.label,
                                       fill=Theme.ROUGE_D if visible else "#f0a0a0")
        self.job_pulse = self.after(500, lambda: self._pulse(not visible))

    def maj_taches(self):
        faites = 0
        for k in MISSIONS:
            ok = self.taches[k]
            etat, lbl = self.lignes_taches[k]
            etat.configure(text=ico("🟢", "●") if ok else ico("🔴", "○"),
                           fg=Theme.VERT if ok else Theme.ROUGE)
            lbl.configure(fg=Theme.VERT_TXT if ok else Theme.TXT)
            if hasattr(self, "tuiles") and k in self.tuiles:
                self.tuiles[k].itemconfigure(self.tuiles[k].coche,
                                             text="✓" if ok else "")
            if ok:
                faites += 1
        total = len(MISSIONS)
        self.lbl_progres.configure(text="%d / %d tâches terminées" % (faites, total))
        if faites == total:
            self.banniere.configure(text=ico("🎉 ") + "Réseau sécurisé, bravo !")
            self.banniere.pack(fill="x")
        else:
            self.banniere.pack_forget()
        reste = total - faites
        self.burger.itemconfigure(self.badge_txt, text="✓" if not reste else str(reste))
        self.burger.itemconfigure(self.badge,
                                  fill=Theme.VERT if not reste else Theme.ROUGE)
        self.verifier_gains()

    def verifier_gains(self):
        if not self.en_cours:
            self.taches_prev = dict(self.taches)
            return
        for k in MISSIONS:
            # une mission ne rapporte ses points qu'UNE fois par partie,
            # meme si on la defait puis la refait
            if self.taches[k] and k not in self.points_donnes:
                self.points_donnes.add(k)
                self.ajouter_points(POINTS_MISSION, NOM_MISSION[k])
            self.taches_prev[k] = self.taches[k]
        self.publier_partie()
        if all(self.taches[k] for k in MISSIONS):
            if self.mode == "stress":
                if self.manche == 1:
                    self.duree_partie = DUREE - self.temps     # pauses exclues
                # une seule manche suivante, et seulement pour CETTE partie
                cle = (self.id_partie, self.manche)
                if getattr(self, "manche_prevue", None) != cle:
                    self.manche_prevue = cle
                    self.after(1200, lambda c=cle: self.nouvelle_manche(c))
            else:
                self.fin_partie("win")

    # =====================================================================
    #  DEMARRAGE / FIN
    # =====================================================================
    def _carte_overlay(self):
        self.overlay = tk.Frame(self, bg="#1a0219")
        self.overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
        carte = tk.Frame(self.overlay, bg=Theme.BLANC)
        carte.place(relx=.5, rely=.5, anchor="center")
        interieur = tk.Frame(carte, bg=Theme.BLANC)
        interieur.pack(padx=L.p(46), pady=L.p(32))
        return interieur

    def _taille_fenetre(self):
        """Taille utile de la fenetre, plein ecran ou non."""
        if self.attributes("-fullscreen"):
            return self.winfo_screenwidth(), self.winfo_screenheight()
        return L.W + L.p(26), L.H + L.p(26)

    def ecran_demarrage(self):
        """Ecran d'accueil : titre, astuce qui pulse, trois boutons, fond anime."""
        p = L.p
        W, H = self._taille_fenetre()
        self.overlay = tk.Frame(self, bg=Accueil.FOND)
        self.overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
        cv = tk.Canvas(self.overlay, bg=Accueil.FOND, highlightthickness=0,
                       width=W, height=H)
        cv.pack(fill="both", expand=True)
        self.accueil = Accueil(cv, W, H)

        # ---- titre, avec une ombre pour le relief ----
        tx, ty = W / 2, p(118)
        for dx, dy, coul in ((p(6), p(6), "#0a0f1a"), (p(3), p(3), Theme.ROSE_D),
                             (0, 0, "#f4f4f8")):
            cv.create_text(tx + dx, ty + dy, text="THE LAST FIREWALL",
                           font=Accueil.police_titre(), fill=coul,
                           tags="titre")
        cv.create_text(tx, ty + p(52), text="CEJEF  ·  DIVISION TECHNIQUE",
                       font=Theme.f("h3"), fill="#8f9bb3")

        # ---- l'astuce de cybersecurite, en jaune, penchee, qui pulse ----
        self.astuce_police = tkfont.Font(family="Segoe UI", size=max(8, p(13)),
                                         weight="bold")
        self.astuce_pos = (tx + p(300), ty + p(28))
        self.astuce = cv.create_text(self.astuce_pos[0], self.astuce_pos[1],
                                     text=random.choice(ASTUCES),
                                     font=self.astuce_police, fill="#ffff55",
                                     angle=18, anchor="center", justify="center",
                                     width=p(340))
        cv.tag_bind(self.astuce, "<Button-1>", lambda e: self._nouvelle_astuce())
        cv.tag_bind(self.astuce, "<Enter>", lambda e: cv.configure(cursor="hand2"))
        cv.tag_bind(self.astuce, "<Leave>", lambda e: cv.configure(cursor=""))

        # ---- les trois boutons, empiles ----
        bw, bh, gap = p(400), p(42), p(10)
        by = H / 2 - p(20)
        x1, x2 = W / 2 - bw / 2, W / 2 + bw / 2
        self.btn_start = BoutonBloc(cv, x1, by, x2, by + bh, "Jouer", self.ecran_modes)
        BoutonBloc(cv, x1, by + bh + gap, x2, by + 2 * bh + gap, "Classement",
                   self.ecran_classement)
        BoutonBloc(cv, x1, by + 2 * (bh + gap), x2, by + 3 * bh + 2 * gap,
                   "Quitter", self._quitter)

        # ---- sous les boutons : record, et avertissement admin ----
        y = by + 3 * bh + 2 * gap + p(26)
        scores = charger_scores()
        if scores:
            m = scores[0]
            cv.create_text(W / 2, y, text="Record : %s — %d pts" % (m["nom"], m["score"]),
                           font=Theme.f("petit"), fill="#ffff55")
            y += p(22)
        if MODE_DEMO:
            cv.create_text(W / 2, y, font=Theme.f("petit"), fill="#8fd8ff",
                           text="Version démo : rien n'est modifié sur cet ordinateur.")
            y += p(22)
        elif not MODE_TEST and not est_admin():
            cv.create_text(W / 2, y, font=Theme.f("petit"), fill="#ff6b6b",
                           text="⚠ Lance l'application EN ADMINISTRATEUR, "
                                "sinon les vraies commandes échoueront.")
            y += p(22)

        # ---- l'avis des visiteurs : trois boutons, puis la barre des resultats ----
        y += p(22)
        self.vote_titre = cv.create_text(
            W / 2, y, font=Theme.f("petit"), fill="#c9d1e3",
            text=("Tu viens de jouer ? Pour toi, le jeu était…" if self.peut_voter
                  else "Merci pour ton avis ! Rejoue pour voter à nouveau."))
        y += p(20)
        vw, vh, vg = p(150), p(32), p(8)
        x = W / 2 - (3 * vw + 2 * vg) / 2
        self.btn_votes = {}
        for cle, libelle, _ in VOTES:
            b = BoutonBloc(cv, x, y, x + vw, y + vh, libelle,
                           (lambda k=cle: self.voter(k)), police="h3")
            if not self.peut_voter:
                b.configurer(actif=False)
            self.btn_votes[cle] = b
            x += vw + vg
        self.vote_y = y + vh + p(14)
        self._dessiner_avis()

        # ---- pied ----
        cv.create_text(p(14), H - p(12), anchor="sw", font=Theme.f("petit"),
                       fill="#6b7590", text="The Last Firewall  ·  %d min, %d vies"
                       % (DUREE // 60, VIES_MAX))
        cv.create_text(W - p(14), H - p(12), anchor="se", font=Theme.f("petit"),
                       fill="#6b7590",
                       text="clique l'astuce pour en voir une autre  ·  "
                            "F11 plein écran  ·  Échap accueil  ·  Ctrl+Z annuler")
        self._animer_accueil()

    def _dessiner_avis(self):
        """La barre des votes : un segment par choix, et la ligne de chiffres."""
        cv, p = self.accueil.cv, L.p
        cv.delete("avis")
        total, comptes, pct = stats_avis()
        W, _ = self._taille_fenetre()
        if not total:
            cv.create_text(W / 2, self.vote_y + p(6), font=Theme.f("petit"),
                           fill="#6b7590", tags="avis",
                           text="aucun avis pour l'instant — le tien sera le premier")
            return
        larg, h = p(466), p(10)
        x = W / 2 - larg / 2
        for cle, _, couleur in VOTES:
            w = larg * comptes[cle] / total
            if w > 0:
                cv.create_rectangle(x, self.vote_y, x + w, self.vote_y + h,
                                    fill=couleur, outline="", tags="avis")
            x += w
        cv.create_rectangle(W / 2 - larg / 2, self.vote_y, W / 2 + larg / 2,
                            self.vote_y + h, outline="#2a3350", tags="avis")
        detail = "   ·   ".join("%d %% %s" % (round(pct[cle]), libelle.lower())
                                for cle, libelle, _ in VOTES)
        cv.create_text(W / 2, self.vote_y + h + p(12), font=Theme.f("petit"),
                       fill="#8f9bb3", tags="avis",
                       text="%d avis   ·   %s" % (total, detail))

    def voter(self, choix):
        if not self.peut_voter or not self.accueil.cv.winfo_exists():
            return
        score, cause = self.derniere_partie
        sauver_avis(choix, score, cause)
        self.peut_voter = False
        for cle, b in self.btn_votes.items():
            b.configurer(actif=False)
        couleur = next(c for k, _, c in VOTES if k == choix)
        self.accueil.cv.itemconfigure(self.btn_votes[choix].fond, fill=couleur)
        self.accueil.cv.itemconfigure(self.btn_votes[choix].label, fill="#ffffff")
        self.accueil.cv.itemconfigure(self.vote_titre,
                                      text="Merci pour ton avis ! Rejoue pour "
                                           "voter à nouveau.", fill="#ffff55")
        self._dessiner_avis()
        TEMOIN.evenement("Avis d'un visiteur : %s"
                         % next(l for k, l, _ in VOTES if k == choix))

    def _nouvelle_astuce(self):
        actuelle = self.accueil.cv.itemcget(self.astuce, "text")
        choix = [a for a in ASTUCES if a != actuelle] or ASTUCES
        self.accueil.cv.itemconfigure(self.astuce, text=random.choice(choix))

    def _animer_accueil(self):
        """Une image toutes les 60 ms : pluie, terminal, pulsation de l'astuce."""
        try:
            if not self.accueil.cv.winfo_exists():
                return
            # l'astuce respire fort, se balance et sautille
            t = time.perf_counter()
            taille = L.p(13) + 3.5 * math.sin(t * 6.5)
            self.astuce_police.configure(size=max(8, int(round(taille))))
            x0, y0 = self.astuce_pos
            self.accueil.cv.coords(self.astuce, x0 + L.p(10) * math.sin(t * 2.1),
                                   y0 + L.p(6) * math.sin(t * 3.3))
            self.accueil.cv.itemconfigure(self.astuce,
                                          angle=18 + 5 * math.sin(t * 1.7))
        except tk.TclError:
            return
        self.job_accueil = self.after(80, self._animer_accueil)

    def ecran_modes(self):
        """Le choix du mode, par-dessus l'accueil."""
        p = L.p
        self.overlay.destroy()
        c = self._carte_overlay()
        tk.Label(c, text="Comment veux-tu jouer ?", bg=Theme.BLANC, fg=Theme.ROSE,
                 font=Theme.f("score")).pack(pady=(0, p(14)))
        couleurs = {"classique": Theme.ROSE, "stress": Theme.ROUGE_D, "libre": Theme.BLEU}
        for cle, (titre, desc) in MODES.items():
            ligne = tk.Frame(c, bg=Theme.BLANC)
            ligne.pack(fill="x", pady=p(6))
            BoutonWidget(ligne, titre.upper(), (lambda k=cle: self.demarrer(k)),
                         Theme.BLANC, couleur=couleurs[cle], police="h2",
                         pady=p(12), largeur=p(170)).pack(side="left")
            tk.Label(ligne, text=desc, bg=Theme.BLANC, fg=Theme.TXT2,
                     font=Theme.f("base"), anchor="w", justify="left",
                     wraplength=p(360)).pack(side="left", padx=(p(16), 0))
        if not MODE_TEST and not est_admin():
            tk.Label(c, text="⚠ Lance l'application EN ADMINISTRATEUR, sinon les "
                             "vraies commandes échoueront.", bg=Theme.ROUGE_FND,
                     fg=Theme.ROUGE_D, font=Theme.f("petit"), padx=p(14),
                     pady=p(8)).pack(pady=(p(12), 0))
        self.btn_start = BoutonWidget(c, "←  RETOUR", self._retour_accueil, Theme.BLANC,
                                      couleur=Theme.GRIS_CLR, texte_couleur=Theme.TXT2,
                                      police="h3", padx=p(24), pady=p(9))
        self.btn_start.pack(pady=(p(18), 0))

    def ecran_classement(self, categorie="points"):
        """Le tableau des meilleurs : par points, ou par temps (speedrun)."""
        p = L.p
        self.overlay.destroy()
        c = self._carte_overlay()

        # ---- en-tete : le trophee a gauche, le titre et les deux onglets ----
        tete = tk.Frame(c, bg=Theme.BLANC)
        tete.pack(fill="x", pady=(0, p(10)))
        try:
            if not hasattr(self, "_img_trophee"):
                self._img_trophee = tk.PhotoImage(data=TROPHEE_PNG)
                if L.K < 0.85:
                    self._img_trophee = self._img_trophee.subsample(2, 2)
            tk.Label(tete, image=self._img_trophee, bg=Theme.BLANC).pack(
                side="left", padx=(0, p(22)))
        except tk.TclError:
            pass          # vieux Tk sans PNG : on fait sans l'image
        textes = tk.Frame(tete, bg=Theme.BLANC)
        textes.pack(side="left", fill="y")
        tk.Label(textes, text="CLASSEMENT", bg=Theme.BLANC, fg=Theme.ROSE,
                 font=Theme.f("score"), anchor="w").pack(anchor="w", pady=(p(8), 0))
        tk.Label(textes, text="Les %d meilleures parties" % SCORES_MAX,
                 bg=Theme.BLANC, fg=Theme.TXT3, font=Theme.f("petit"),
                 anchor="w").pack(anchor="w", pady=(0, p(10)))
        onglets = tk.Frame(textes, bg=Theme.BLANC)
        onglets.pack(anchor="w")
        for cle, libelle in (("points", ico("⭐ ", "★ ") + "Points"),
                             ("speedrun", ico("⏱ ", "") + "Speedrun"),
                             ("avis", ico("🗳 ", "") + "Avis")):
            actif = cle == categorie
            BoutonWidget(onglets, libelle,
                         (lambda k=cle: self.ecran_classement(k)), Theme.BLANC,
                         couleur=Theme.ROSE if actif else Theme.GRIS_CLR,
                         texte_couleur=Theme.BLANC if actif else Theme.TXT2,
                         police="h3", padx=p(18), pady=p(8),
                         largeur=p(150)).pack(side="left", padx=(0, p(8)))

        # ---- l'onglet Avis : des barres, pas un tableau ----
        if categorie == "avis":
            self._tableau_avis(c)
            BoutonWidget(c, "←  RETOUR", self._retour_accueil, Theme.BLANC,
                         couleur=Theme.ROSE, police="h2", padx=p(28),
                         pady=p(11)).pack(pady=(p(20), 0))
            return

        # ---- le tableau ----
        if categorie == "speedrun":
            scores = speedruns()
            entetes = ("#", "Joueur", "Temps", "Score", "Date")
            vide = ("Aucune partie gagnée pour l'instant.\n"
                    "Le speedrun compte le temps mis à sécuriser le réseau.")
        else:
            scores = charger_scores()
            entetes = ("#", "Joueur", "Score", "Résultat", "Date")
            vide = ("Aucune partie enregistrée pour l'instant.\n"
                    "Sois le premier à sécuriser le réseau !")

        if not scores:
            tk.Label(c, text=vide, bg=Theme.BLANC, fg=Theme.TXT2,
                     font=Theme.f("base"), justify="center", pady=p(20)).pack()
        else:
            tableau = tk.Frame(c, bg=Theme.BLANC)
            tableau.pack()
            for j, h in enumerate(entetes):
                tk.Label(tableau, text=h, bg=Theme.BLANC, fg=Theme.TXT3,
                         font=Theme.f("mini"), anchor="w" if j else "e",
                         padx=p(10)).grid(row=0, column=j, sticky="ew",
                                          pady=(0, p(4)))
            medailles = {0: "🥇", 1: "🥈", 2: "🥉"}
            resultats = {"win": "réseau sécurisé", "perdu": "vies épuisées",
                         "temps": "temps écoulé"}
            for i, s in enumerate(scores[:SCORES_MAX]):
                fond = Theme.ROSE_FOND if i == 0 else Theme.BLANC
                rang = (medailles.get(i, "") if Theme.EMOJI else "") or str(i + 1)
                if categorie == "speedrun":
                    cellules = (rang, s.get("nom", "?"), mmss(s["duree"]),
                                "%d pts" % s.get("score", 0), s.get("date", ""))
                else:
                    res = resultats.get(s.get("cause"), "")
                    if s.get("mode") == "stress":
                        res = "stress · %d manche%s" % (s.get("manches", 1),
                                                       "s" if s.get("manches", 1) > 1 else "")
                    elif s.get("mode") == "libre":
                        res = "libre · " + res
                    cellules = (rang, s.get("nom", "?"), "%d pts" % s.get("score", 0),
                                res, s.get("date", ""))
                for j, txt in enumerate(cellules):
                    tk.Label(tableau, text=txt, bg=fond,
                             fg=Theme.TXT if j in (1, 2) else Theme.TXT2,
                             font=Theme.f("h3" if j in (1, 2) else "petit"),
                             anchor="w" if j else "e", padx=p(10),
                             pady=p(4)).grid(row=i + 1, column=j, sticky="ew")

        BoutonWidget(c, "←  RETOUR", self._retour_accueil, Theme.BLANC,
                     couleur=Theme.ROSE, police="h2", padx=p(28),
                     pady=p(11)).pack(pady=(p(20), 0))

    def _tableau_avis(self, c):
        """Statistiques des votes : part de chaque avis, et selon le resultat."""
        p = L.p
        avis = charger_avis()
        total, comptes, pct = stats_avis()
        if not total:
            tk.Label(c, text="Aucun avis pour l'instant.\nLes visiteurs votent sur "
                             "l'écran d'accueil après leur partie.",
                     bg=Theme.BLANC, fg=Theme.TXT2, font=Theme.f("base"),
                     justify="center", pady=p(20)).pack()
            return

        tk.Label(c, text=("%d visiteurs ont donné leur avis" % total if total > 1
                          else "1 visiteur a donné son avis"),
                 bg=Theme.BLANC, fg=Theme.TXT, font=Theme.f("h2")).pack(anchor="w")
        tk.Label(c, text="Objectif : une majorité « équilibré ». Si « trop compliqué » "
                         "domine, baisser NIVEAU_FIREWALL ou allonger DUREE.",
                 bg=Theme.BLANC, fg=Theme.TXT3, font=Theme.f("petit")).pack(
            anchor="w", pady=(0, p(12)))

        larg = p(420)
        grille = tk.Frame(c, bg=Theme.BLANC)
        grille.pack(anchor="w")
        for i, (cle, libelle, couleur) in enumerate(VOTES):
            tk.Label(grille, text=libelle, bg=Theme.BLANC, fg=Theme.TXT,
                     font=Theme.f("h3"), anchor="w", width=16).grid(
                row=i, column=0, sticky="w", pady=p(4))
            barre = tk.Canvas(grille, width=larg, height=p(18), bg=Theme.GRIS_CLR,
                              highlightthickness=0)
            barre.grid(row=i, column=1, padx=p(10))
            w = larg * comptes[cle] / total
            if w > 0:
                barre.create_rectangle(0, 0, w, p(18), fill=couleur, outline="")
            tk.Label(grille, text="%d %%" % round(pct[cle]), bg=Theme.BLANC,
                     fg=Theme.TXT, font=Theme.f("h3"), anchor="e", width=5).grid(
                row=i, column=2)
            tk.Label(grille, text="(%d)" % comptes[cle], bg=Theme.BLANC,
                     fg=Theme.TXT3, font=Theme.f("petit"), anchor="w").grid(
                row=i, column=3, sticky="w")

        # ---- croisement avec le resultat de la partie ----
        lignes = []
        for cause, nom in (("win", "après une victoire"), ("perdu", "après une défaite"),
                           ("temps", "après le temps écoulé")):
            sous = [a for a in avis if a.get("cause") == cause]
            if sous:
                n_dur = sum(1 for a in sous if a["choix"] == "dur")
                n_eq = sum(1 for a in sous if a["choix"] == "equilibre")
                n_fac = sum(1 for a in sous if a["choix"] == "facile")
                lignes.append("%s (%d) : %d trop compliqué · %d équilibré · %d trop facile"
                              % (nom, len(sous), n_dur, n_eq, n_fac))
        sans = sum(1 for a in avis if not a.get("cause"))
        if sans:
            lignes.append("sans avoir joué (%d)" % sans)
        if lignes:
            tk.Label(c, text="\n".join(lignes), bg=Theme.BLANC, fg=Theme.TXT2,
                     font=Theme.f("petit"), justify="left").pack(anchor="w",
                                                                  pady=(p(14), 0))
        tk.Label(c, text="Détail dans avis.json, à côté du jeu (un vote par ligne, "
                         "avec la date et le score).",
                 bg=Theme.BLANC, fg=Theme.TXT3, font=Theme.f("petit")).pack(
            anchor="w", pady=(p(8), 0))

    def _retour_accueil(self):
        self.overlay.destroy()
        self.ecran_demarrage()

    def duree_manche(self, manche):
        """Chrono d'une manche selon le mode. None = pas de chrono."""
        if self.mode == "libre":
            return None
        if self.mode == "stress":
            return max(STRESS_DUREE_MIN, DUREE - STRESS_PERTE_PAR_MANCHE * (manche - 1))
        return DUREE

    def reset_mini_jeux(self):
        """Remet les 6 mini-jeux a zero (ecrans et taches), sans toucher a la
        machine. Sert au debut de chaque partie et de chaque manche."""
        for k in MISSIONS:
            self.taches[k] = self.taches_prev[k] = False
        self.points_donnes = set()
        self.choix_droits = {}
        self.cables_valides = False
        self.reset_cables()
        # en mode stress, le plateau pare-feu monte d'un niveau par manche
        niveau = NIVEAU_FIREWALL
        if self.mode == "stress":
            niveau = min(5, max(NIVEAU_FIREWALL, self.manche))
        self.plateau.changer_niveau(niveau)
        self.dns_status.configure(text="")
        self.dns_entry.delete(0, "end")
        self.dns_cadre.configure(bg=Theme.BORD2)
        self.dns_indice_btn.reset()
        self.cab_indice_btn.reset()
        self.ntfs_indice_btn.reset()
        self.reset_distant()
        self.reset_apps()
        for gid in self.btns_droits:
            for b in self.btns_droits[gid].values():
                b.configurer(couleur=Theme.GRIS_CLR, texte_couleur=Theme.TXT)
        self.ntfs_en_cours = False
        self.ntfs_status.configure(text="")
        self.melanger_droits()
        self.maj_bouton_ntfs()
        self.maj_taches()
        self.maj_hud()
        self.montrer("home")

    def lancer_reset(self):
        """Remise a zero de la machine, en fond. Appelee a l'ouverture du jeu
        et a chaque fin de partie, quelle qu'en soit la raison."""
        global SIMULATION
        if getattr(self, "reset_en_cours", False):
            return
        SIMULATION = False           # sinon la remise a zero serait simulee
        self.reset_en_cours = True

        def fini(_res):
            self.reset_en_cours = False
            attente, self.apres_reset = self.apres_reset, []
            for rappel in attente:
                rappel(_res)

        self.en_fond(action_reset, fini)

    def demarrer(self, mode=None):
        global SIMULATION
        if self.en_cours or getattr(self, "demarrage", False):
            return                   # double-clic : une seule partie a la fois
        self.demarrage = True
        self.mode = mode or self.mode or "classique"
        SIMULATION = False           # la 1re manche agit toujours pour de vrai

        def pret(_res):
            self.demarrage = False
            for job in ("job_timer", "job_piege", "job_poll"):
                if getattr(self, job, None):
                    try:
                        self.after_cancel(getattr(self, job))
                    except Exception:
                        pass
                    setattr(self, job, None)
            try:
                self.overlay.destroy()
            except tk.TclError:
                pass
            self.manche = 1
            TEMOIN.nouvelle_partie()
            TEMOIN.evenement("Nouvelle partie")
            self.score, self.vies = 0, VIES_MAX
            self.temps = self.duree_manche(1) or 0
            self.debut_partie = time.time()
            self.id_partie += 1
            self.intros_vues = set()
            self.popups_avant_vrai = random.randint(3, 5)
            self.en_pause = False
            self.en_cours = True
            self.reset_mini_jeux()
            TEMOIN.evenement("Mode %s" % MODES[self.mode][0])
            self.publier_partie()
            self.job_timer = self.after(1000, self.tic)
            self.planifier_piege()
            self.planifier_poll()

        if getattr(self, "reset_en_cours", False):
            # la remise a zero de la fin de partie precedente n'est pas
            # finie : on attend (quelques secondes au plus)
            try:
                self.btn_start.configurer(texte="Remise à zéro de la machine…",
                                          actif=False)
            except tk.TclError:
                pass
            self.apres_reset.append(pret)
        else:
            pret(None)

    def nouvelle_manche(self, cle=None):
        """Mode stress : les 6 missions sont faites, on repart plus vite, en
        simulation (le serveur reste securise)."""
        global SIMULATION
        if (not self.en_cours or self.mode != "stress"
                or (cle is not None and cle != (self.id_partie, self.manche))):
            return                   # partie finie ou changee entre-temps
        SIMULATION = True
        self.manche += 1
        self.temps = self.duree_manche(self.manche)
        self.fermer_piege()
        self.toast("Manche %d — %d s, ça accélère !" % (self.manche, self.temps),
                   Theme.AMBRE)
        TEMOIN.evenement("Manche %d commencée — %d s (simulation, le serveur reste "
                         "sécurisé)" % (self.manche, self.temps))
        self.reset_mini_jeux()
        self.publier_partie()
        self.planifier_piege()

    def publier_partie(self):
        """L'etat du jeu, pour le superviseur."""
        TEMOIN.maj_partie(mode=self.mode, manche=self.manche, vies=self.vies,
                          score=self.score, temps=self.temps, en_cours=self.en_cours,
                          simulation=SIMULATION,
                          missions={k: bool(self.taches[k]) for k in MISSIONS})

    def tic(self):
        if not self.en_cours:
            return
        if self.en_pause:                    # explication ouverte : on attend
            self.job_timer = self.after(1000, self.tic)
            return
        if self.mode == "libre":
            self.temps += 1                  # pas de limite : on compte le temps passe
        else:
            self.temps -= 1
        self.maj_hud()
        if self.mode != "libre" and self.temps <= 0:
            self.fin_partie("temps")
            return
        if self.temps % 5 == 0:
            self.publier_partie()
        self.job_timer = self.after(1000, self.tic)

    def fin_partie(self, cause):
        if not self.en_cours:
            return
        self.en_cours = False
        self.peut_voter = True
        for job in (self.job_timer, self.job_piege, self.job_poll, self.job_pulse):
            if job:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
        self.job_pulse = None
        self.fermer_intro()
        self.fermer_piege()
        self.fermer_quetes()

        TEMOIN.evenement({"win": "Partie gagnée — les %d missions sont validées" % len(MISSIONS),
                          "perdu": "Partie perdue — plus aucune vie",
                          "temps": "Temps écoulé — partie terminée"}
                         .get(cause, "Fin de partie"))
        self.publier_partie()
        ecoule = self.temps if self.mode == "libre" else int(time.time() - self.debut_partie)
        if cause == "win":
            emo, titre = "🏆", "Réseau sécurisé !"
            if self.mode == "libre":
                msg = ("Bravo, tu as réussi les %d missions\nen %d:%02d, sans chrono."
                       % ((len(MISSIONS),) + divmod(ecoule, 60)))
                self.duree_partie = ecoule
            else:
                msg = ("Bravo, tu as réussi les %d missions\navec %d:%02d au compteur."
                       % (len(MISSIONS), self.temps // 60, self.temps % 60))
                self.duree_partie = DUREE - self.temps
                self.score += self.temps
        elif cause == "perdu":
            emo, titre = "💀", "Partie terminée"
            if self.mode == "stress":
                msg = ("Plus aucune vie. Tu as tenu %d manche%s —\nle serveur, lui, "
                       "est resté sécurisé." % (self.manche, "s" if self.manche > 1 else ""))
            else:
                msg = "Tu as perdu tes %d vies.\nLe réseau n'a pas été sécurisé." % VIES_MAX
        else:
            emo, titre = "⏱", "Temps écoulé !"
            if self.mode == "stress":
                msg = "Tu as tenu %d manche%s, de plus en plus vite." % (
                    self.manche, "s" if self.manche > 1 else "")
            else:
                msg = "La partie est terminée."
        if self.mode == "stress" and not hasattr(self, "duree_partie"):
            self.duree_partie = None
        global SIMULATION
        SIMULATION = False
        self.lancer_reset()          # pret pour le visiteur suivant

        p = L.p
        c = self._carte_overlay()
        if Theme.EMOJI:
            tk.Label(c, text=emo, bg=Theme.BLANC, font=Theme.f("geant")).pack()
        tk.Label(c, text=titre, bg=Theme.BLANC, fg=Theme.ROSE,
                 font=Theme.f("score")).pack(pady=(0, p(8)))
        tk.Label(c, text=msg, bg=Theme.BLANC, fg=Theme.TXT2, font=Theme.f("base"),
                 justify="center").pack()
        tk.Label(c, text="%d pts" % self.score, bg=Theme.BLANC, fg=Theme.TXT,
                 font=Theme.f("geant")).pack(pady=p(8))

        # --- rangs obtenus (points, et speedrun si gagne), saisie du prenom ---
        if cause != "win" and not (self.mode == "stress" and self.manche > 1):
            self.duree_partie = None
        rangs = []
        rang = rang_du_score(self.score)
        if rang <= SCORES_MAX:
            rangs.append("Nouveau record de points !" if rang == 1
                         else "%de au classement par points" % rang)
        if self.duree_partie is not None:
            rs = rang_speedrun(self.duree_partie)
            if rs <= SCORES_MAX:
                rangs.append("Meilleur temps : %s !" % mmss(self.duree_partie)
                             if rs == 1 else "%de en speedrun (%s)"
                             % (rs, mmss(self.duree_partie)))
        if rangs:
            tk.Label(c, text="   ·   ".join(rangs), bg=Theme.ROSE_PALE,
                     fg=Theme.ROSE_D, font=Theme.f("h3"), padx=p(14),
                     pady=p(5)).pack()
        saisie = tk.Frame(c, bg=Theme.BLANC)
        saisie.pack(pady=(p(14), p(4)))
        tk.Label(saisie, text="Ton prénom :", bg=Theme.BLANC, fg=Theme.TXT2,
                 font=Theme.f("base")).pack(side="left", padx=(0, p(8)))
        tk.Label(c, text="lettres seulement, 10 au maximum", bg=Theme.BLANC,
                 fg=Theme.TXT3, font=Theme.f("petit")).pack()
        valide = (self.register(prenom_valide), "%P")
        self.nom_entry = tk.Entry(saisie, font=Theme.f("h2"), width=12,
                                  relief="flat", bg=Theme.GRIS_CLR, fg=Theme.TXT,
                                  insertbackground=Theme.ROSE,
                                  highlightthickness=2,
                                  highlightbackground=Theme.BORD,
                                  highlightcolor=Theme.ROSE,
                                  validate="key", validatecommand=valide)
        self.nom_entry.pack(side="left", ipady=p(5), ipadx=p(6))
        self.nom_entry.bind("<Return>", lambda e: self.enregistrer_score())
        self.nom_entry.focus_set()
        self.score_enregistre = False
        self.cause_partie = cause
        self.derniere_partie = (self.score, cause)
        self.score_status = tk.Label(c, text="", bg=Theme.BLANC, fg=Theme.VERT_TXT,
                                     font=Theme.f("petit"))
        self.score_status.pack()

        boutons = tk.Frame(c, bg=Theme.BLANC)
        boutons.pack(pady=(p(10), 0))
        self.btn_enregistrer = BoutonWidget(boutons, "ENREGISTRER",
                                            self.enregistrer_score, Theme.BLANC,
                                            couleur=Theme.BLEU, police="h2",
                                            padx=p(22), pady=p(12))
        self.btn_enregistrer.pack(side="left", padx=(0, p(8)))
        self.btn_rejouer = BoutonWidget(boutons, "↺  REJOUER", self.rejouer,
                                        Theme.BLANC, couleur=Theme.ROSE,
                                        police="h2", padx=p(22), pady=p(12))
        self.btn_rejouer.pack(side="left", padx=(0, p(8)))
        BoutonWidget(boutons, "ACCUEIL", self.rejouer_vers_accueil, Theme.BLANC,
                     couleur=Theme.GRIS_CLR, texte_couleur=Theme.TXT2,
                     police="h3", padx=p(18), pady=p(13)).pack(side="left")
        self.maj_hud()

    def enregistrer_score(self):
        """Ajoute la partie au classement, une seule fois."""
        if self.score_enregistre:
            return
        nom = "".join(ch for ch in self.nom_entry.get() if ch.isalpha())[:PRENOM_MAX]
        if not nom:
            self.score_status.configure(text="Écris ton prénom d'abord.",
                                        fg=Theme.ROUGE_D)
            self.nom_entry.focus_set()
            return
        sauver_score(nom, self.score, self.cause_partie,
                     getattr(self, "duree_partie", None), self.mode, self.manche)
        self.score_enregistre = True
        self.nom_entry.configure(state="disabled")
        self.btn_enregistrer.configurer(texte="✓  ENREGISTRÉ", couleur=Theme.VERT,
                                        actif=False)
        self.score_status.configure(text="%s, ta partie est dans le classement."
                                    % nom, fg=Theme.VERT_TXT)
        TEMOIN.evenement("Score enregistré : %s, %d pts" % (nom, self.score))

    def rejouer(self):
        """Nouvelle partie directement, sans repasser par l'accueil."""
        if self.en_cours or getattr(self, "retour_accueil", False):
            return                   # double-clic : on ignore
        self.overlay.destroy()
        self.ecran_demarrage()
        self.demarrer(self.mode)     # meme mode, remise a zero comprise

    def rejouer_vers_accueil(self):
        if self.en_cours or getattr(self, "retour_accueil", False):
            return                   # double-clic : on ignore
        self.retour_accueil = True
        try:
            self.btn_rejouer.configurer(actif=False)
        except tk.TclError:
            pass

        # la machine a deja ete remise a zero a la fin de la partie
        self.retour_accueil = False
        try:
            self.overlay.destroy()
        except tk.TclError:
            pass
        self.ecran_demarrage()

    # --- relecture periodique de l'etat REEL de la machine ---
    def planifier_poll(self):
        if self.en_cours:
            # 15 s : chaque relecture lance PowerShell (~1 s de CPU sur la VM)
            self.job_poll = self.after(15000, self.poll_status)

    def poll_status(self):
        """Relit l'etat reel du serveur pour la supervision. Ne valide JAMAIS
        une mission : seul le joueur valide, par ses propres actions. (Avant,
        une relecture lancee pendant la partie precedente, ou le DNS deja
        bon sur le PC, cochait une mission que le visiteur n'avait pas faite.)"""
        if not self.en_cours:
            return
        partie = self.id_partie

        def fini(res):
            if partie != self.id_partie:       # resultat d'une autre partie
                return
            if res and self.en_cours:
                TEMOIN.publier(res)
            self.planifier_poll()

        self.en_fond(lire_status, fini)

    # =====================================================================
    #  POP-UPS PIEGES
    # =====================================================================
    def planifier_piege(self):
        if self.en_cours:
            delai = max(8000, 30000 - self.niveau() * 5000)
            if self.mode == "stress":
                delai = max(5000, int(delai / (1 + 0.5 * (self.manche - 1))))
            elif self.mode == "libre":
                delai = int(delai * 1.5)
            if self.job_piege:
                try:
                    self.after_cancel(self.job_piege)
                except Exception:
                    pass
            self.job_piege = self.after(delai, self.montrer_piege)

    def montrer_piege(self):
        """Une fenetre surprise. La plupart sont des arnaques (refuser), mais
        une sur 3 a 5 est un vrai message utile (accepter). Elle reste a
        l'ecran tant que le visiteur n'a pas repondu."""
        if not self.en_cours:
            return
        if self.en_pause or self.popup is not None:
            self.job_piege = self.after(1500, self.montrer_piege)
            return
        if "popups" not in self.intros_vues:
            # la toute premiere fenetre : on explique d'abord
            self.intros_vues.add("popups")
            self.montrer_intro("popups")
            self.job_piege = self.after(1500, self.montrer_piege)
            return

        self.popups_avant_vrai -= 1
        vrai = self.popups_avant_vrai <= 0
        if vrai:
            self.popups_avant_vrai = random.randint(3, 5)
            i = random.randrange(len(VRAIS_POPUPS))
            while len(VRAIS_POPUPS) > 1 and ("v", i) == self.dernier_piege:
                i = random.randrange(len(VRAIS_POPUPS))
            self.dernier_piege = ("v", i)
            titre, texte, bon, mauvais = VRAIS_POPUPS[i]
        else:
            i = random.randrange(len(PIEGES))
            while len(PIEGES) > 1 and ("p", i) == self.dernier_piege:
                i = random.randrange(len(PIEGES))
            self.dernier_piege = ("p", i)
            titre, texte, mauvais, bon = PIEGES[i]
        self.popup_vrai = vrai
        self.popup_titre = titre

        pu = tk.Toplevel(self)
        pu.overrideredirect(True)
        pu.attributes("-topmost", True)
        pu.configure(bg=Theme.SOMBRE2)
        x = self.winfo_rootx() + random.randint(60, max(80, self.winfo_width() - 380))
        y = self.winfo_rooty() + random.randint(90, max(120, self.winfo_height() - 300))
        pu.geometry("+%d+%d" % (x, y))
        self.popup = pu

        # meme habillage pour les arnaques et les vrais messages : il faut LIRE
        corps = tk.Frame(pu, bg=Theme.BLANC)
        corps.pack(padx=2, pady=2)
        tete = tk.Frame(corps, bg=Theme.SOMBRE2)
        tete.pack(fill="x")
        tk.Label(tete, text=titre.upper(), bg=Theme.SOMBRE2, fg=Theme.BLANC,
                 font=Theme.f("mini")).pack(side="left", padx=L.p(12), pady=L.p(6))
        croix = tk.Label(tete, text="✕", bg=Theme.SOMBRE2, fg=Theme.BLANC,
                         font=Theme.f("mini"), cursor="hand2")
        croix.pack(side="right", padx=L.p(10))
        # la croix = refuser : juste pour une arnaque, faux pour un vrai message
        croix.bind("<Button-1>", lambda e: self.repondre_piege(not vrai))
        tk.Label(corps, text=texte, bg=Theme.BLANC, fg=Theme.TXT,
                 font=Theme.f("petit"), wraplength=L.p(260),
                 justify="left").pack(padx=L.p(14), pady=(L.p(12), L.p(8)))
        actions = tk.Frame(corps, bg=Theme.BLANC)
        actions.pack(padx=L.p(14), pady=(0, L.p(12)))
        choix = [(bon, True), (mauvais, False)]
        random.shuffle(choix)                  # la bonne reponse change de place
        for libelle, juste in choix:
            BoutonWidget(actions, libelle, (lambda j=juste: self.repondre_piege(j)),
                         Theme.BLANC, couleur=Theme.GRIS_CLR, texte_couleur=Theme.TXT,
                         police="petit", largeur=L.p(262), pady=L.p(8)).pack(pady=L.p(3))

    def repondre_piege(self, juste):
        vrai = self.popup_vrai
        titre = getattr(self, "popup_titre", "")
        self.fermer_piege()
        if not self.en_cours:
            return
        if juste:
            self.ajouter_points(POINTS_PIEGE, "bon réflexe" if vrai else "piège évité")
            TEMOIN.evenement("Fenêtre « %s » : bonne réponse" % titre.capitalize())
        else:
            TEMOIN.evenement("Fenêtre « %s » : mauvaise réponse" % titre.capitalize())
            self.erreur("C'était un vrai message utile !" if vrai else "Piège !")
        self.planifier_piege()                 # la suivante, apres un delai

    def fermer_piege(self):
        if self.popup is not None:
            try:
                self.popup.destroy()
            except Exception:
                pass
            self.popup = None

    def _quitter(self, attente=0):
        """Fermeture propre. Si une remise a zero tourne encore (PowerShell),
        on l'attend : sinon elle remettrait le faux DNS APRES la restauration."""
        if getattr(self, "fermeture", False) and not attente:
            return                       # deja en cours (double clic sur la croix)
        self.fermeture = True
        if getattr(self, "reset_en_cours", False) and attente < 200:   # 40 s max
            if not attente:
                try:
                    self.withdraw()      # la fenetre disparait tout de suite
                except tk.TclError:
                    pass
            self.after(200, lambda: self._quitter(attente + 1))
            return
        try:
            restaurer_reseau()          # le serveur retrouve son vrai DNS
        except Exception:
            pass
        TEMOIN.arreter()
        self.moteur.tout_arreter()
        for job in (self.job_timer, self.job_piege, self.job_poll, self.job_toast,
                    self.job_pulse, self.job_accueil):
            if job:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
        self.destroy()


# =============================================================================
if __name__ == "__main__":
    preparer_dossier()
    preparer_virus()
    print("=" * 62)
    print(" THE LAST FIREWALL — CEJEF Division Technique")
    print(" Mode démo      :", MODE_DEMO, "(rien n'est modifié sur ce PC)" if MODE_DEMO else "")
    print(" Mode test      :", MODE_TEST)
    print(" Administrateur :", est_admin())
    print(" Interface      :", INTERFACE)
    print(" DNS attendu    :", DNS_ATTENDU)
    print(" Fichier virus  :", MALWARE_PATH)
    print(" Dossier NTFS   :", DOSSIER_NTFS)
    if TEMOIN_ACTIF:
        print(" Poste de supervision : activé")
        TEMOIN.demarrer()
    print("=" * 62)
    App().mainloop()
    # Sortie immediate : sans ca, Python 3.13+ peut afficher « Fatal Python
    # error » a la fermeture, quand un fil en arriere-plan (service temoin,
    # remise a zero) ecrit encore dans la console pendant l'arret.
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    except Exception:
        pass
    os._exit(0)
