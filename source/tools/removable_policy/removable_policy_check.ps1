# 「リムーバブル ディスク: 読み取りアクセスの拒否」で、Windows が USB メモリを開けなくなり、
# S-Imager と同じ読み方（読み取り専用ハンドルでの直接読み取り）では読めるかを確かめる。
# USB メモリには何も書き込まない。終了時（途中で止めた場合も）にポリシーを実行前の値に戻す。
. (Join-Path $PSScriptRoot 'removable_policy_common.ps1')

if (-not (Test-Admin)) {
    Restart-AsAdmin $PSCommandPath
    exit
}

New-Item -ItemType Directory -Force $LogDir | Out-Null
$LogFile = Join-Path $LogDir ('removable_policy_check_{0}.txt' -f (Get-Date -Format 'yyyyMMdd_HHmmss'))
$Utf8Bom = New-Object System.Text.UTF8Encoding($true)

function Say([string]$msg) {
    Write-Host $msg
    [IO.File]::AppendAllText($LogFile, $msg + "`r`n", $Utf8Bom)
}

function Pause-Step([string]$msg) {
    Say ''
    Say "■ $msg"
    Read-Host '終わったら Enter を押してください' | Out-Null
}

Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

public static class SImagerRawRead {
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern SafeFileHandle CreateFileW(string name, uint access, uint share, IntPtr sa, uint disposition, uint flags, IntPtr template);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool ReadFile(SafeFileHandle h, IntPtr buffer, uint size, out uint read, IntPtr overlapped);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern IntPtr VirtualAlloc(IntPtr address, UIntPtr size, uint type, uint protect);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool VirtualFree(IntPtr address, UIntPtr size, uint type);

    static string Fail(string what, int err) {
        return "NG（" + what + " エラー " + err + ": " + new Win32Exception(err).Message + "）";
    }

    // GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, OPEN_EXISTING, FILE_FLAG_NO_BUFFERING
    public static string Read(string path, uint size) {
        using (SafeFileHandle h = CreateFileW(path, 0x80000000, 3, IntPtr.Zero, 3, 0x20000000, IntPtr.Zero)) {
            if (h.IsInvalid) return Fail("開けない", Marshal.GetLastWin32Error());
            IntPtr buf = VirtualAlloc(IntPtr.Zero, (UIntPtr)size, 0x3000, 4);
            try {
                uint got;
                if (!ReadFile(h, buf, size, out got, IntPtr.Zero)) return Fail("読めない", Marshal.GetLastWin32Error());
                return "OK（" + got + " バイト読めた）";
            } finally {
                VirtualFree(buf, UIntPtr.Zero, 0x8000);
            }
        }
    }
}
'@

function Get-SystemDiskNumbers {
    @(Get-Partition -ErrorAction SilentlyContinue | Where-Object { $_.IsBoot -or $_.IsSystem } |
        Select-Object -ExpandProperty DiskNumber -Unique)
}

function Get-UsbDisks {
    $system = Get-SystemDiskNumbers
    $usb = @(Get-Disk -ErrorAction SilentlyContinue | Where-Object { [string]$_.BusType -eq 'USB' } | ForEach-Object { [int]$_.Number })
    @(Get-CimInstance Win32_DiskDrive | Where-Object {
        ($usb -contains [int]$_.Index -or $_.InterfaceType -eq 'USB') -and $system -notcontains [int]$_.Index } | Sort-Object Index)
}

function Find-Disk($target) {
    for ($i = 0; $i -lt 30; $i++) {
        $d = Get-UsbDisks | Where-Object {
            ($_.SerialNumber -as [string]).Trim() -eq ($target.SerialNumber -as [string]).Trim() -and $_.Size -eq $target.Size
        } | Select-Object -First 1
        if ($d) { return $d }
        Start-Sleep -Seconds 1
    }
    return $null
}

function Test-Disk([string]$stage, $target) {
    Say ''
    Say "―― $stage ――"
    Say ("ポリシー: {0}" -f (Format-PolicyState (Get-PolicyState)))
    $d = Find-Disk $target
    if (-not $d) {
        Say 'USB メモリが見つかりません（抜いたまま、または認識されていません）。'
        return
    }
    $n = [int]$d.Index
    Start-Sleep -Seconds 3
    $letters = @(Get-Partition -DiskNumber $n -ErrorAction SilentlyContinue | Where-Object { $_.DriveLetter } |
        ForEach-Object { [string]$_.DriveLetter })
    Say ("ディスク: PhysicalDrive{0}  ドライブ文字: {1}" -f $n, $(if ($letters) { ($letters | ForEach-Object { "${_}:" }) -join ', ' } else { 'なし' }))
    Say ("S-Imager と同じ読み方でディスクを読む（\\.\PhysicalDrive{0}、1 MiB）: {1}" -f $n, [SImagerRawRead]::Read("\\.\PhysicalDrive$n", 1MB))
    foreach ($l in $letters) {
        Say ("S-Imager と同じ読み方でボリュームを読む（\\.\{0}:、64 KiB）: {1}" -f $l, [SImagerRawRead]::Read("\\.\${l}:", 64KB))
        try {
            $items = @(Get-ChildItem -LiteralPath "${l}:\" -Force -ErrorAction Stop)
            Say ("エクスプローラーと同じ方法でファイル一覧を開く（{0}:\）: OK（{1} 件）" -f $l, $items.Count)
            $file = $items | Where-Object { -not $_.PSIsContainer } | Select-Object -First 1
            if ($file) {
                try {
                    $fs = [IO.File]::Open($file.FullName, 'Open', 'Read', 'ReadWrite')
                    try { $buf = New-Object byte[] 512; $got = $fs.Read($buf, 0, 512) } finally { $fs.Close() }
                    Say ("ファイルを開いて読む（{0}）: OK（{1} バイト）" -f $file.Name, $got)
                } catch {
                    Say ("ファイルを開いて読む（{0}）: NG（{1}）" -f $file.Name, $_.Exception.Message)
                }
            } else {
                Say 'ファイルを開いて読む: 直下にファイルがないため試していません'
            }
        } catch {
            Say ("エクスプローラーと同じ方法でファイル一覧を開く（{0}:\）: NG（{1}）" -f $l, $_.Exception.Message)
        }
    }
}

Say ("リムーバブル ディスクの読み取り拒否ポリシーの確認  {0}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
Say ("PC: {0}  Windows: {1}" -f $env:COMPUTERNAME, (Get-CimInstance Win32_OperatingSystem).Caption)

$before = Get-PolicyState
Say ("実行前のポリシー: {0}" -f (Format-PolicyState $before))
if ((Test-Path $BackupFile) -and $before.Value -eq 1) {
    Say '前回の確認が途中で終わり、読み取り拒否が有効のまま残っている可能性があります。'
    Say '先に removable_policy_restore.bat で戻してから、もう一度実行してください。'
    Read-Host 'Enter で閉じます' | Out-Null
    exit 1
}

$disks = Get-UsbDisks
if (-not $disks) {
    Say 'USB 接続のディスクが見つかりません。USB メモリをつないでから、もう一度実行してください。'
    Read-Host 'Enter で閉じます' | Out-Null
    exit 1
}
Say ''
Say 'USB 接続のディスク:'
foreach ($d in $disks) {
    $removable = ($d.Capabilities -contains 7)
    Say ("  {0}: {1}  {2:N1} GB  {3}  リムーバブル={4}" -f $d.Index, $d.Model, ($d.Size / 1GB), $d.MediaType, $(if ($removable) { 'はい' } else { 'いいえ' }))
}
$num = Read-Host '試験に使う USB メモリのディスク番号を入力してください（証拠ではないもの）'
$target = $disks | Where-Object { [string]$_.Index -eq $num.Trim() } | Select-Object -First 1
if (-not $target) {
    Say "番号 $num のディスクは一覧にありません。終了します。"
    Read-Host 'Enter で閉じます' | Out-Null
    exit 1
}
Say ("試験に使うディスク: {0}  {1}  シリアル {2}" -f $target.Index, $target.Model, ($target.SerialNumber -as [string]).Trim())

$before | Select-Object KeyExists, Value | ConvertTo-Json | Set-Content -Path $BackupFile -Encoding UTF8
try {
    Test-Disk '1. 実行前（ポリシー未変更）' $target

    if (-not (Test-Path $PolicyKey)) { New-Item -Path $PolicyKey -Force | Out-Null }
    Set-ItemProperty -Path $PolicyKey -Name $PolicyValue -Value 1 -Type DWord
    Say ''
    Say "読み取り拒否を有効にしました（$PolicyValue=1）。"
    Test-Disk '2. 有効にした直後（抜き差しなし）' $target

    Pause-Step 'USB メモリを抜いて、5 秒ほど待ってから挿し直してください。'
    Test-Disk '3. 有効のまま抜き差しした後' $target
} finally {
    Restore-PolicyState $before
    $after = Get-PolicyState
    Say ''
    Say ("ポリシーを実行前に戻しました: {0}" -f (Format-PolicyState $after))
    if ((Format-PolicyState $after) -eq (Format-PolicyState $before)) {
        Remove-Item -Path $BackupFile -ErrorAction SilentlyContinue
    } else {
        Say '戻せていません。removable_policy_restore.bat を管理者として実行してください。'
    }
}

Test-Disk '4. 戻した直後（抜き差しなし）' $target
Pause-Step 'もう一度 USB メモリを抜いて、挿し直してください（元どおり使えるかの確認）。'
Test-Disk '5. 戻して抜き差しした後' $target

Say ''
Say "結果: $LogFile"
Read-Host 'Enter で閉じます' | Out-Null
