# Run only the NSIS download-directory hook, without installing or elevating.
$ErrorActionPreference='Stop'
if (!$env:NSISDIR) { throw 'Set NSISDIR to the folder containing makensis.exe.' }
$compiler=Join-Path $env:NSISDIR 'makensis.exe'
$cache=Join-Path (Split-Path -Parent $PSScriptRoot) '.cache'
$work=Join-Path $cache ('install-paths-'+[guid]::NewGuid().ToString('N'))
$created='fresh\models','fresh\components','existing\components'
New-Item -ItemType Directory -Path $work | Out-Null
try {
    $package=Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'package.json') | ConvertFrom-Json
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $package.build.nsis.include) -Destination (Join-Path $work 'hook.nsh')
    $script=Join-Path $work 'check.nsi'
    @'
Unicode true
RequestExecutionLevel user
SilentInstall silent
!include LogicLib.nsh
!include "hook.nsh"
Name "Caption Workbench storage test"
OutFile "check.exe"
Var installMode
Section
  StrCpy $installMode "all"
  StrCpy $INSTDIR "$EXEDIR\fresh"
  !insertmacro customInstall
  StrCpy $INSTDIR "$EXEDIR\existing"
  !insertmacro customInstall
SectionEnd
'@ | Set-Content -LiteralPath $script -Encoding ascii
    & $compiler /V2 $script
    if ($LASTEXITCODE) { throw 'NSIS compilation failed.' }
    $fresh=New-Item -ItemType Directory -Path (Join-Path $work 'fresh')
    $parentAcl=(Get-Acl -LiteralPath $fresh.FullName).Sddl
    $existing=New-Item -ItemType Directory -Path (Join-Path $work 'existing\models')
    $originalAcl=(Get-Acl -LiteralPath $existing.FullName).Sddl
    $marker=Join-Path $existing.FullName 'keep.txt'
    Set-Content -LiteralPath $marker -Value 'keep'
    $process=Start-Process -FilePath (Join-Path $work 'check.exe') -WindowStyle Hidden -Wait -PassThru
    if ($process.ExitCode) { throw 'NSIS install hook failed.' }
    if ((Get-Acl -LiteralPath $fresh.FullName).Sddl -ne $parentAcl) { throw 'Changed application permissions.' }
    if ((Get-Acl -LiteralPath $existing.FullName).Sddl -ne $originalAcl -or
        (Get-Content -LiteralPath $marker) -ne 'keep') { throw 'Changed existing user data.' }

    $user=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    foreach ($name in $created) {
        $dir=Join-Path $work $name
        $acl=Get-Acl -LiteralPath $dir
        $rules=$acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])
        $unexpected=$rules | Where-Object { $_.IdentityReference.Value -notin $user,'S-1-5-18','S-1-5-32-544' }
        $own=$rules | Where-Object { $_.IdentityReference.Value -eq $user -and $_.AccessControlType -eq 'Allow' }
        $rights=$own.FileSystemRights -as [int[]]
        if (!$acl.AreAccessRulesProtected -or $unexpected -or $rights -notcontains 0x1201bf -or
            $rights -notcontains 0x1301bf) { throw "Unexpected permissions on $name." }
        $probe=New-Item -ItemType Directory -Path (Join-Path $dir 'probe')
        Remove-Item -LiteralPath $probe.FullName
    }
    Write-Output 'Verified new and existing model and component directories.'
} finally {
    if ((Resolve-Path -LiteralPath $work).Path -eq $work -and (Split-Path -Parent $work) -eq $cache) {
        # The installer intentionally omits Delete on the two roots. Restore
        # inheritance on the temporary copies so this test can remove them.
        foreach ($name in $created) {
            $dir=Join-Path $work $name
            if (Test-Path -LiteralPath $dir -PathType Container) {
                & "$env:SystemRoot\System32\icacls.exe" $dir /inheritance:e /Q | Out-Null
                if ($LASTEXITCODE) { throw "Cannot restore temporary directory permissions: $dir" }
            }
        }
        Remove-Item -LiteralPath $work -Recurse -Force
    }
}
