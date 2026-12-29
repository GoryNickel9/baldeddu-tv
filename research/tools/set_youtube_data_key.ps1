[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9_.-]*$')]
    [string] $SshAlias
)

# Store only on the Raspberry. Never put the key on a command line.
$ErrorActionPreference = 'Stop'
$secret = Read-Host "Incolla la chiave API YouTube Data API v3 e premi Invio (testo nascosto)" -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try {
    $value = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr).Trim()
    if ($value -cnotmatch '^[a-zA-Z0-9_-]{25,200}$') { throw 'Formato della chiave non valido' }
    $value | ssh.exe -4 -o BatchMode=yes -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes -- "$SshAlias" 'set -eu; umask 077; mkdir -p ~/.config/baldeddu-tv; cd ~/.config/baldeddu-tv; tmp=$(mktemp ./youtube.XXXXXX); cat > $tmp; test -s $tmp; mv $tmp youtube-data.key'
    if ($LASTEXITCODE) { throw 'Salvataggio non riuscito' }
    Write-Host 'Chiave salvata sul Raspberry.'
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
    $value = $null
    $secret.Dispose()
}
