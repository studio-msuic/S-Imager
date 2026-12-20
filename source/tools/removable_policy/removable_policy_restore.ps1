# 確認ツールが途中で終わったとき用: リムーバブル ディスクの読み取り拒否ポリシーを確認ツールの実行前に戻す。
# 実行前の記録がなければ、読み取り拒否の値を消す（未設定に戻す）。
. (Join-Path $PSScriptRoot 'removable_policy_common.ps1')

if (-not (Test-Admin)) {
    Restart-AsAdmin $PSCommandPath
    exit
}

Write-Host ("今のポリシー: {0}" -f (Format-PolicyState (Get-PolicyState)))
if (Test-Path $BackupFile) {
    $saved = Get-Content -Path $BackupFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $before = [pscustomobject]@{ KeyExists = [bool]$saved.KeyExists; Value = $(if ($null -ne $saved.Value) { [int]$saved.Value } else { $null }) }
    Write-Host ("確認ツールの実行前: {0}" -f (Format-PolicyState $before))
} else {
    $before = [pscustomobject]@{ KeyExists = $false; Value = $null }
    Write-Host '確認ツールの実行前の記録がないため、読み取り拒否の値を消して未設定に戻します。'
}
Restore-PolicyState $before
$after = Get-PolicyState
Write-Host ("戻した後: {0}" -f (Format-PolicyState $after))
if ($null -eq $after.Value -or $after.Value -eq $before.Value) {
    if (Test-Path $BackupFile) { Remove-Item -Path $BackupFile }
    Write-Host '戻しました。USB メモリを抜き差しすると、元どおり使えます。'
} else {
    Write-Host '戻せませんでした。上の表示を控えて連絡してください。'
}
Read-Host 'Enter で閉じます' | Out-Null
