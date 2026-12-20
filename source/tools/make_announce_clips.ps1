# Makes assets\announce\*.wav from assets\announce\sentences.json (Windows PowerShell 5.1).
# Without the WAV files S-Imager reads the whole sentence with an installed voice instead.
Add-Type -AssemblyName System.Speech
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$out = Join-Path (Split-Path -Parent $here) 'assets\announce'
$cfg = Get-Content -Raw -Encoding UTF8 (Join-Path $out 'sentences.json') | ConvertFrom-Json
foreach ($lang in 'ja', 'en') {
    $c = $cfg.$lang
    $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $s.SelectVoice($c.voice)
    foreach ($k in 'done', 'warn', 'fail', 'cancel', 'incomplete') {
        $s.SetOutputToWaveFile((Join-Path $out "$($lang)_$k.wav"))
        $s.Speak($c.$k)
    }
    $s.SetOutputToNull()
    $s.Dispose()
}
Get-ChildItem $out | Select-Object Name, Length
