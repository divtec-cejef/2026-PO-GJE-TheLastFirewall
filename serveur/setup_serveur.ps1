<#
==============================================================================
 INSTALLATION DU SERVEUR  -  tout préparer en une fois
 CEJEF / Division Technique  -  portes ouvertes ATRE
==============================================================================
 À lancer UNE FOIS sur le Windows Server, EN ADMINISTRATEUR :

     double-clic sur installer_serveur.bat
     (ou : powershell -ExecutionPolicy Bypass -File setup_serveur.ps1)

 Ce que fait le script, dans l'ordre :
   1. carte réseau       nomme la carte "Ethernet", IP fixe 192.168.100.51/24,
                         passerelle 192.168.100.1, DNS 192.168.100.1 + 8.8.8.8
   2. comptes            admin_atre et employe_atre
   3. dossier partagé    Documents\Reglement_Entreprise_ATRE (le règlement interne)
   4. faux virus         C:\PosteInfecte\virus.exe (un fichier texte)
   5. pare-feu           autorise le partage de fichiers, pour que le poste
                         client voie encore le dossier quand le visiteur
                         allume le pare-feu
   6. Python             vérifie qu'il est là, propose winget sinon
   7. Bureau à distance  activé, sans NLA, règle pare-feu ouverte
   8. Vérification       relit tout et affiche un tableau OK / KO

 Relançable sans risque : ce qui existe déjà est laissé en place.
 Les valeurs ci-dessous doivent rester identiques à the_last_firewall.py.
==============================================================================
#>

param(
    [string]$Interface  = "Ethernet",
    [string]$IpServeur  = "192.168.100.51",
    [string]$Passerelle = "192.168.100.1",  # le routeur de la salle
    [string[]]$Dns      = @("192.168.100.1", "8.8.8.8"),   # vraie config de la salle
    [int]   $Prefixe    = 24,
    [string]$MotDePasse = "Atre2026!",      # pour admin_atre et employe_atre
    [string]$Dossier    = "$env:USERPROFILE\Documents\Reglement_Entreprise_ATRE",
    [string]$NomPartage = "Reglement_Entreprise_ATRE",
    [string]$Virus      = "C:\PosteInfecte\virus.exe"
)

$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$Host.UI.RawUI.WindowTitle = "Installation du serveur - CEJEF"

function OK   ($t) { Write-Host ("  [OK]  " + $t) -ForegroundColor Green }
function INFO ($t) { Write-Host ("  [..]  " + $t) -ForegroundColor Gray }
function WARN ($t) { Write-Host ("  [!!]  " + $t) -ForegroundColor Yellow }
function KO   ($t) { Write-Host ("  [KO]  " + $t) -ForegroundColor Red }
function Etape($t) { Write-Host ""; Write-Host ("  " + $t) -ForegroundColor Cyan
                     Write-Host ("  " + ("-" * 60)) -ForegroundColor DarkGray }

Write-Host ""
Write-Host "  INSTALLATION DU SERVEUR  -  The Last Firewall" -ForegroundColor Cyan
Write-Host "  CEJEF / Division Technique" -ForegroundColor DarkGray
Write-Host ("  " + ("=" * 60)) -ForegroundColor DarkGray

# --- droits administrateur --------------------------------------------------
$admin = ([Security.Principal.WindowsPrincipal] `
          [Security.Principal.WindowsIdentity]::GetCurrent()
         ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) {
    KO "Ce script doit être lancé EN ADMINISTRATEUR (double-clic sur installer_serveur.bat)."
    Read-Host "  Entrée pour fermer"
    exit 1
}

# =============================================================================
Etape "1/8  Carte réseau"
# =============================================================================
$carte = Get-NetAdapter -Name $Interface -ErrorAction SilentlyContinue
if (-not $carte) {
    # on prend la première carte physique branchée et on la renomme
    $carte = Get-NetAdapter -Physical | Where-Object Status -eq "Up" |
             Sort-Object ifIndex | Select-Object -First 1
    if (-not $carte) {
        KO "Aucune carte réseau branchée. Brancher le câble puis relancer."
    } else {
        INFO ("carte trouvée : « " + $carte.Name + " » -> renommée en « " + $Interface + " »")
        Rename-NetAdapter -Name $carte.Name -NewName $Interface
        $carte = Get-NetAdapter -Name $Interface
    }
}
if ($carte) {
    $actuelle = Get-NetIPAddress -InterfaceAlias $Interface -AddressFamily IPv4 `
                                 -ErrorAction SilentlyContinue |
                Where-Object { $_.IPAddress -eq $IpServeur }
    if ($actuelle) {
        OK ("adresse déjà en place : " + $IpServeur + "/" + $Prefixe)
    } else {
        INFO "passage en adresse fixe"
        Set-NetIPInterface -InterfaceAlias $Interface -Dhcp Disabled -ErrorAction SilentlyContinue
        Get-NetIPAddress -InterfaceAlias $Interface -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue
        Get-NetRoute -InterfaceAlias $Interface -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object DestinationPrefix -eq "0.0.0.0/0" |
            Remove-NetRoute -Confirm:$false -ErrorAction SilentlyContinue
        try {
            New-NetIPAddress -InterfaceAlias $Interface -IPAddress $IpServeur `
                             -PrefixLength $Prefixe -DefaultGateway $Passerelle `
                             -ErrorAction Stop | Out-Null
            OK ("adresse fixée : " + $IpServeur + "/" + $Prefixe + ", passerelle " + $Passerelle)
        } catch {
            KO ("impossible de fixer l'adresse : " + $_.Exception.Message)
        }
    }
    # la passerelle (sans elle : plus d'Internet). Ajoutee si elle manque.
    $route = Get-NetRoute -InterfaceAlias $Interface -DestinationPrefix "0.0.0.0/0" `
                          -ErrorAction SilentlyContinue
    if (-not ($route | Where-Object NextHop -eq $Passerelle)) {
        $route | Remove-NetRoute -Confirm:$false -ErrorAction SilentlyContinue
        try {
            New-NetRoute -InterfaceAlias $Interface -DestinationPrefix "0.0.0.0/0" `
                         -NextHop $Passerelle -ErrorAction Stop | Out-Null
            OK ("passerelle remise : " + $Passerelle)
        } catch { KO ("passerelle : " + $_.Exception.Message) }
    } else {
        OK ("passerelle en place : " + $Passerelle)
    }
    try {
        Set-DnsClientServerAddress -InterfaceAlias $Interface -ServerAddresses $Dns -ErrorAction Stop
        OK ("DNS : " + ($Dns -join ", "))
    } catch { KO ("DNS : " + $_.Exception.Message) }
    INFO "(le jeu met un faux DNS pendant les parties et remet celui-ci en quittant)"
}

# =============================================================================
Etape "2/8  Comptes du jeu"
# =============================================================================
foreach ($nom in @("admin_atre", "employe_atre")) {
    if (Get-LocalUser -Name $nom -ErrorAction SilentlyContinue) {
        OK ("compte " + $nom + " déjà présent")
    } else {
        $secure = ConvertTo-SecureString $MotDePasse -AsPlainText -Force
        try {
            New-LocalUser -Name $nom -Password $secure -PasswordNeverExpires `
                          -UserMayNotChangePassword -Description "Compte du jeu The Last Firewall" `
                          -ErrorAction Stop | Out-Null
            OK ("compte " + $nom + " créé  (mot de passe : " + $MotDePasse + ")")
        } catch {
            KO ("compte " + $nom + " : " + $_.Exception.Message)
        }
    }
}

# =============================================================================
Etape "3/8  Dossier partagé"
# =============================================================================
if (-not (Test-Path $Dossier)) {
    New-Item -ItemType Directory -Path $Dossier -Force | Out-Null
    OK ("dossier créé : " + $Dossier)
} else {
    OK ("dossier présent : " + $Dossier)
}
$fichier = Join-Path $Dossier "reglement_interne.txt"
if (-not (Test-Path $fichier)) {
    @("REGLEMENT INTERNE - CEJEF",
      "",
      "1. Chaque employe verrouille sa session en quittant son poste.",
      "2. Les mots de passe ne s'ecrivent jamais sur un post-it.",
      "3. Seul l'administrateur modifie ce reglement.") |
        Set-Content -Path $fichier -Encoding UTF8
    OK "fichier reglement_interne.txt créé"
}
# l'ancien nom du partage (versions precedentes du jeu)
if (Get-SmbShare -Name "Partage_ATRE" -ErrorAction SilentlyContinue) {
    Remove-SmbShare -Name "Partage_ATRE" -Force -ErrorAction SilentlyContinue
    INFO "ancien partage « Partage_ATRE » retiré"
}
if (Get-SmbShare -Name $NomPartage -ErrorAction SilentlyContinue) {
    OK ("partage \\" + $env:COMPUTERNAME + "\" + $NomPartage + " déjà présent")
} else {
    try {
        # "Everyone" s'appelle "Tout le monde" sur un Windows en français :
        # on passe par son identifiant universel S-1-1-0, valable partout
        $toutLeMonde = (New-Object System.Security.Principal.SecurityIdentifier("S-1-1-0")
                       ).Translate([System.Security.Principal.NTAccount]).Value
        New-SmbShare -Name $NomPartage -Path $Dossier -FullAccess $toutLeMonde `
                     -Description "Dossier partage du jeu" -ErrorAction Stop | Out-Null
        OK ("partage créé : \\" + $IpServeur + "\" + $NomPartage)
    } catch {
        KO ("partage : " + $_.Exception.Message)
    }
}
# Droits NTFS de depart, volontairement mauvais : invites et employe ont tout,
# l'administrateur rien. Le poste client peut ouvrir le partage tout de suite,
# et c'est la mission 5 du jeu qui remet les bons droits.
$icacls = @(
    @("/remove", "*S-1-5-32-546"), @("/grant", "*S-1-5-32-546:(OI)(CI)M"),
    @("/remove", "employe_atre"),  @("/grant", "employe_atre:(OI)(CI)M"),
    @("/remove", "admin_atre")
)
$okAcl = $true
foreach ($a in $icacls) {
    $r = & icacls.exe $Dossier $a[0] $a[1] 2>&1
    if ($LASTEXITCODE -ne 0) { $okAcl = $false; INFO ("icacls " + $a[0] + " " + $a[1] + " : " + ($r -join " ")) }
}
if ($okAcl) { OK "droits NTFS de départ posés (invités et employé : tout, admin : rien — c'est la mission 5)" }
else { WARN "droits NTFS de départ incomplets (voir ci-dessus) ; le jeu les repose à chaque partie" }

# =============================================================================
Etape "4/8  Faux virus"
# =============================================================================
$dossierVirus = Split-Path $Virus -Parent
if (-not (Test-Path $dossierVirus)) {
    New-Item -ItemType Directory -Path $dossierVirus -Force | Out-Null
}
if (-not (Test-Path $Virus)) {
    "Ceci n'est pas un vrai virus : un simple fichier texte pour le jeu." |
        Set-Content -Path $Virus -Encoding ASCII
    OK ("créé : " + $Virus)
} else {
    OK ("présent : " + $Virus)
}
INFO "(le jeu le recrée de toute façon au début de chaque partie)"

# =============================================================================
Etape "5/8  Pare-feu : laisser passer le partage de fichiers"
# =============================================================================
# Quand le visiteur allume le pare-feu, le poste client doit encore voir le
# dossier. On active le groupe de règles intégré (nom FR ou EN selon Windows).
$groupes = @("Partage de fichiers et d'imprimantes", "File and Printer Sharing")
$fait = $false
foreach ($g in $groupes) {
    $regles = Get-NetFirewallRule -DisplayGroup $g -ErrorAction SilentlyContinue
    if ($regles) {
        $regles | Where-Object { $_.Direction -eq "Inbound" } |
            Enable-NetFirewallRule -ErrorAction SilentlyContinue
        OK ("groupe « " + $g + " » activé en entrée")
        $fait = $true
        break
    }
}
if (-not $fait) {
    # repli : une règle à nous sur le port SMB
    if (-not (Get-NetFirewallRule -DisplayName "TLF - Partage SMB" -ErrorAction SilentlyContinue)) {
        New-NetFirewallRule -DisplayName "TLF - Partage SMB" -Direction Inbound `
                            -Action Allow -Protocol TCP -LocalPort 445 | Out-Null
    }
    OK "règle « TLF - Partage SMB » (port 445) en place"
}
# le partage doit aussi être visible sur un réseau classé "Public"
Set-NetConnectionProfile -InterfaceAlias $Interface -NetworkCategory Private -ErrorAction SilentlyContinue
INFO ("réseau classé « Privé » sur la carte " + $Interface)

# =============================================================================
Etape "6/8  Python"
# =============================================================================
$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command python -ErrorAction SilentlyContinue }
if ($py) {
    $v = & $py.Source --version 2>&1
    OK ("Python trouvé : " + $v)
    $tk = & $py.Source -c "import tkinter; print(tkinter.TkVersion)" 2>&1
    if ($LASTEXITCODE -eq 0) { OK ("Tkinter présent (Tk " + $tk + ")") }
    else { KO "Tkinter manquant : réinstaller Python depuis python.org (installateur officiel)" }
} else {
    WARN "Python introuvable."
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        $rep = Read-Host "  Installer Python avec winget maintenant ? (o/n)"
        if ($rep -match "^[oOyY]") {
            winget install --id Python.Python.3.12 -e --accept-package-agreements --accept-source-agreements
            WARN "Ferme et rouvre une fenêtre après l'installation pour que « py » soit reconnu."
        }
    } else {
        WARN "Télécharge Python 3 sur https://www.python.org/downloads/windows/"
        WARN "et coche « Add python.exe to PATH » dans l'installateur."
    }
}

# =============================================================================
Etape "7/8  Bureau à distance"
# =============================================================================
try {
    Set-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server" -Name fDenyTSConnections -Value 0 -ErrorAction Stop
    Set-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server\WinStations\RDP-Tcp" -Name UserAuthentication -Value 0 -ErrorAction Stop
    OK "connexions Bureau à distance autorisées (sans NLA)"
} catch {
    KO ("Bureau à distance : " + $_.Exception.Message)
}
$rdp = $false
foreach ($g in @("Bureau à distance", "Remote Desktop")) {
    $r = Get-NetFirewallRule -DisplayGroup $g -ErrorAction SilentlyContinue
    if ($r) { $r | Enable-NetFirewallRule -ErrorAction SilentlyContinue; $rdp = $true; break }
}
if ($rdp) { OK "règle pare-feu du Bureau à distance activée" }
else {
    if (-not (Get-NetFirewallRule -DisplayName "TLF - Bureau a distance" -ErrorAction SilentlyContinue)) {
        New-NetFirewallRule -DisplayName "TLF - Bureau a distance" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 3389 | Out-Null
    }
    OK "règle « TLF - Bureau a distance » (port 3389) en place"
}

# =============================================================================
Etape "8/8  Vérification finale"
# =============================================================================
function Verif($libelle, $test) {
    $ok = $false
    try { $ok = [bool](& $test) } catch { $ok = $false }
    if ($ok) { OK $libelle } else { KO $libelle }
    return $ok
}
$tout = $true
$tout = (Verif ("carte « " + $Interface + " » présente") { Get-NetAdapter -Name $Interface -ErrorAction Stop }) -and $tout
$tout = (Verif ("adresse " + $IpServeur) { (Get-NetIPAddress -InterfaceAlias $Interface -AddressFamily IPv4 -ErrorAction Stop).IPAddress -contains $IpServeur }) -and $tout
$tout = (Verif ("passerelle " + $Passerelle) { (Get-NetRoute -InterfaceAlias $Interface -DestinationPrefix "0.0.0.0/0" -ErrorAction Stop).NextHop -contains $Passerelle }) -and $tout
$tout = (Verif "un DNS est configuré sur la carte" { (Get-DnsClientServerAddress -InterfaceAlias $Interface -AddressFamily IPv4 -ErrorAction Stop).ServerAddresses.Count -gt 0 }) -and $tout
$tout = (Verif "compte admin_atre"   { Get-LocalUser -Name admin_atre -ErrorAction Stop }) -and $tout
$tout = (Verif "compte employe_atre" { Get-LocalUser -Name employe_atre -ErrorAction Stop }) -and $tout
$tout = (Verif ("dossier " + $Dossier) { Test-Path $Dossier }) -and $tout
$tout = (Verif ("partage " + $NomPartage) { Get-SmbShare -Name $NomPartage -ErrorAction Stop }) -and $tout
$tout = (Verif "droits NTFS : employe_atre peut lire le dossier" { ((Get-Acl $Dossier -ErrorAction Stop).Access | Where-Object { $_.IdentityReference.Value -like "*employe_atre" }).Count -gt 0 }) -and $tout
$tout = (Verif ("fichier " + $Virus) { Test-Path $Virus }) -and $tout
$tout = (Verif "icacls disponible (droits NTFS du jeu)" { Get-Command icacls.exe -ErrorAction Stop }) -and $tout
$tout = (Verif "Bureau à distance activé" { (Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server").fDenyTSConnections -eq 0 }) -and $tout
$tout = (Verif "Python (py ou python)" { (Get-Command py -ErrorAction SilentlyContinue) -or (Get-Command python -ErrorAction SilentlyContinue) }) -and $tout
$tout = (Verif "C:\TLF\the_last_firewall.py" { Test-Path "C:\TLF\the_last_firewall.py" }) -and $tout

# =============================================================================
Write-Host ""
Write-Host ("  " + ("=" * 60)) -ForegroundColor DarkGray
if ($tout) { Write-Host "  Serveur prêt : tout est en place." -ForegroundColor Green }
else { Write-Host "  Il reste des [KO] ci-dessus : corriger puis relancer ce script." -ForegroundColor Yellow }
Write-Host ""
Write-Host "  Depuis le poste client, ouvrir :  \\$IpServeur\$NomPartage" -ForegroundColor White
Write-Host ("  Identifiant : employe_atre     Mot de passe : " + $MotDePasse) -ForegroundColor White
Write-Host ""
Write-Host "  Ensuite :  lancer.bat (le jeu). Les écrans de supervision tournent sur le poste client." -ForegroundColor Gray
Write-Host ""
Read-Host "  Entrée pour fermer"
