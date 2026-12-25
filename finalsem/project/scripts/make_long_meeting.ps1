# Speaks data\long_meeting.txt with Windows' built-in voice and saves it as a WAV file.
param([string]$Text = "$PSScriptRoot\..\data\long_meeting.txt", [string]$Out = "$PSScriptRoot\..\data\long_meeting.wav")
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$synth.Rate = -1
$synth.SetOutputToWaveFile($Out)
$synth.Speak((Get-Content $Text -Raw -Encoding UTF8))
$synth.Dispose()
Write-Host "wrote $Out"
