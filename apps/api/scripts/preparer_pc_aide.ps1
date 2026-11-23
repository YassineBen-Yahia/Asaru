# Prépare un PC qui prête sa carte graphique au calcul réparti d'Asaru (docs/calcul-reparti.md, « Pas à pas »).
#
# À lancer UNE FOIS sur PC 2, PC 3… (pas sur le PC principal), dans PowerShell ouvert « en tant qu'administrateur » :
#     powershell -ExecutionPolicy Bypass -File preparer_pc_aide.ps1
# Tailscale doit déjà être installé et connecté au réseau de l'équipe (https://tailscale.com/download).
# Sans Tailscale (Wi-Fi privé) : ajoutez  -Adresse 192.168.x.y -PcPrincipal 192.168.x.z  (adresses de ipconfig).
#
# Ce que fait le script : installe ou met à jour Ollama, télécharge le modèle, fait écouter Ollama sur l'adresse
# privée seulement, ouvre le port 11434 au réseau privé seulement, garde le PC éveillé sur secteur, puis affiche la
# ligne à donner à la personne du PC principal. Il ne touche à rien d'autre.

param(
    [string]$Modele = "qwen3-vl:4b-instruct",  # le modèle de models.ollama dans apps/api/config/settings.yaml
    [string]$Adresse = "",                      # vide = l'adresse Tailscale de ce PC
    [string]$PcPrincipal = "100.64.0.0/10",     # qui peut joindre Ollama : tout le réseau Tailscale par défaut
    [string]$Nom = $env:COMPUTERNAME.ToLower()
)

$ErrorActionPreference = "Stop"
function Etape($texte) { Write-Host ""; Write-Host "== $texte" -ForegroundColor Cyan }

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw "Lancez PowerShell « en tant qu'administrateur » (règle du pare-feu)." }

Etape "Adresse de ce PC sur le réseau privé"
if (-not $Adresse) {
    $ts = Get-Command tailscale -ErrorAction SilentlyContinue
    if (-not $ts) { $ts = Get-Item "$env:ProgramFiles\Tailscale\tailscale.exe" -ErrorAction SilentlyContinue }
    if (-not $ts) { throw "Tailscale introuvable : installez-le et connectez-vous, ou passez -Adresse <ip>." }
    $Adresse = (& $ts.Source ip -4 | Select-Object -First 1).Trim()
    if (-not $Adresse) { throw "Tailscale n'a pas d'adresse : connectez-vous d'abord (icône près de l'horloge)." }
}
Write-Host "Adresse : $Adresse"

Etape "Ollama (installation ou mise à jour)"
winget install --id Ollama.Ollama -e --accept-source-agreements --accept-package-agreements --disable-interactivity
if ($LASTEXITCODE -ne 0) {
    winget upgrade --id Ollama.Ollama -e --accept-source-agreements --accept-package-agreements --disable-interactivity
}

Etape "Ollama écoute sur $Adresse seulement, et garde le modèle chargé"
[Environment]::SetEnvironmentVariable("OLLAMA_HOST", "${Adresse}:11434", "User")
[Environment]::SetEnvironmentVariable("OLLAMA_KEEP_ALIVE", "-1", "User")
# 4 096 jetons par défaut : trop court pour un lot de 40 répliques ou les notes culturelles d'un long extrait.
[Environment]::SetEnvironmentVariable("OLLAMA_CONTEXT_LENGTH", "8192", "User")
$env:OLLAMA_HOST = "${Adresse}:11434"
$env:OLLAMA_KEEP_ALIVE = "-1"
$env:OLLAMA_CONTEXT_LENGTH = "8192"
Get-Process "ollama app", "ollama" -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 2
Start-Process "$env:LOCALAPPDATA\Programs\Ollama\ollama app.exe"
$pret = $false
foreach ($i in 1..30) {
    try { Invoke-RestMethod "http://${Adresse}:11434/api/version" -TimeoutSec 2 | Out-Null; $pret = $true; break }
    catch { Start-Sleep -Seconds 1 }
}
if (-not $pret) { throw "Ollama ne répond pas sur ${Adresse}:11434 (Tailscale connecté avant Ollama ?)." }

Etape "Modèle $Modele (3,3 Go la première fois)"
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" pull $Modele
if ($LASTEXITCODE -ne 0) { throw "Téléchargement du modèle impossible." }

Etape "Pare-feu : port 11434 ouvert à $PcPrincipal seulement"
Get-NetFirewallRule -DisplayName "Ollama pour Asaru" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName "Ollama pour Asaru" -Direction Inbound -Protocol TCP -LocalPort 11434 `
    -RemoteAddress $PcPrincipal -Action Allow | Out-Null

Etape "Pas de mise en veille sur secteur"
powercfg /change standby-timeout-ac 0

Etape "Prêt"
Write-Host "Donnez cette ligne à la personne du PC principal (dans apps/api/.env, ASARU_OLLAMA_URLS) :" -ForegroundColor Green
Write-Host "    $Nom=$Adresse" -ForegroundColor Green
Write-Host ""
Write-Host "Elle vérifie ensuite depuis son PC :  curl.exe http://${Adresse}:11434/api/version"
