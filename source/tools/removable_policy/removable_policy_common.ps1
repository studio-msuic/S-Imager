# 確認ツールと戻すスクリプトの共通部分
$PolicyKey = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\RemovableStorageDevices\{53f5630d-b6bf-11d0-94f2-00a0c91efb8b}'
$PolicyValue = 'Deny_Read'
$LogDir = Join-Path $PSScriptRoot 'logs'
$BackupFile = Join-Path $LogDir 'removable_policy_backup.json'

function Test-Admin {
    $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    return $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Restart-AsAdmin([string]$script) {
    Write-Host '管理者として起動し直します（ユーザー アカウント制御の確認が出ます）。'
    Start-Process powershell.exe -Verb RunAs -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$script`"")
}

function Get-PolicyState {
    $keyExists = Test-Path $PolicyKey
    $value = $null
    if ($keyExists) {
        $v = Get-ItemProperty -Path $PolicyKey -Name $PolicyValue -ErrorAction SilentlyContinue
        if ($null -ne $v) { $value = [int]$v.$PolicyValue }
    }
    return [pscustomobject]@{ KeyExists = $keyExists; Value = $value }
}

function Format-PolicyState($s) {
    if (-not $s.KeyExists) { return 'キーなし（未設定）' }
    if ($null -eq $s.Value) { return "キーあり・$PolicyValue なし（未設定）" }
    return "$PolicyValue=$($s.Value)"
}

function Restore-PolicyState($s) {
    if ($null -ne $s.Value) {
        if (-not (Test-Path $PolicyKey)) { New-Item -Path $PolicyKey -Force | Out-Null }
        Set-ItemProperty -Path $PolicyKey -Name $PolicyValue -Value $s.Value -Type DWord
        return
    }
    if (Test-Path $PolicyKey) {
        Remove-ItemProperty -Path $PolicyKey -Name $PolicyValue -ErrorAction SilentlyContinue
        if (-not $s.KeyExists -and -not (Get-Item $PolicyKey).Property -and -not (Get-ChildItem $PolicyKey)) {
            Remove-Item -Path $PolicyKey
        }
    }
}
