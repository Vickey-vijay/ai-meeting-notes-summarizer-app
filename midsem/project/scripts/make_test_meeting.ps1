# Makes a short spoken test meeting (WAV) with Windows' built-in voice.
# The meeting contains exactly three action items, so the notes can be checked against a known answer.
param([string]$Out = "$PSScriptRoot\..\data\test_meeting.wav")
Add-Type -AssemblyName System.Speech
$text = @"
Good morning everyone. Let us plan the product launch.
We decided to launch on the twelfth of December.
Priya will send the invitations to the customers by Friday.
Ravi will book the venue. He did not say when he will do it.
Anita will update the budget sheet by the end of next week.
The budget itself is already approved, so nobody needs to do anything about it.
That is all for today. Thank you.
"@
$dir = Split-Path -Parent $Out
if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$synth.Rate = 0
$synth.SetOutputToWaveFile($Out)
$synth.Speak($text)
$synth.Dispose()
Write-Host "wrote $Out"
