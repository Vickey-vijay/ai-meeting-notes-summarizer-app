# AI Meeting Notes Summarizer

A web application that turns a recorded meeting, an uploaded audio or video file, or a transcript into minutes: a summary, key points, decisions and action items with owner and deadline. Anything the meeting did not say is shown as "Not mentioned". Notes are saved in a history and can be exported as PDF or Word.

## What you need

- Windows 10 or 11
- Chrome or Edge
- Python 3.10 or newer (tick "Add python.exe to PATH" when installing)
- ffmpeg (`winget install Gyan.FFmpeg` in Command Prompt)
- For the finished application: Ollama (https://ollama.com/download), an NVIDIA graphics card is recommended, 16 GB of memory and about 10 GB of free disk space for the models and packages (an estimate)
- For the progress-review build only: a free Gemini API key from https://aistudio.google.com/apikey

## Two builds

- `finalsem/project` is the finished application. It runs entirely on the laptop: faster-whisper for speech and a Llama model through Ollama for the notes. No key and no internet are needed after setup. Start here.
- `midsem/project` is the build shown at the progress review. It uses the Gemini API (and NVIDIA NIM as a fallback) and needs a free key.

## Start (finished application)

1. Install Ollama from https://ollama.com/download.
2. Open the folder `finalsem/project`. Double-click `setup.bat`. It checks everything, downloads the speech model and the notes model once, and tells you what to fix. The first run can take several minutes because of the downloads.
3. Double-click `run.bat`. The browser opens at http://127.0.0.1:5000.

## Start (progress-review build, needs a Gemini key)

To get a key: open https://aistudio.google.com/apikey, sign in with a Google account, click "Create API key" and copy it.

1. Open the folder `midsem/project`.
2. Double-click `setup.bat`. It checks everything, creates the `.env` file from `.env.example` and tells you what to fix. It will say the key is missing the first time. The first run takes about a minute.
3. Open the file `.env` with Notepad. On the line `GEMINI_API_KEY=` paste your key straight after the equals sign, with no spaces or quotes. Save the file, then run `setup.bat` once more. Never share or upload the `.env` file.
4. Double-click `run.bat`. The browser opens at http://127.0.0.1:5000.

## Using it

- **Record:** press Start, pick the screen, window or tab, and tick *Share system audio*. Press Stop when the meeting ends. The notes appear by themselves.
- **Upload:** drag a video (mp4, mkv, webm, mov), an audio file (mp3, wav, m4a, ogg, flac) or a transcript (vtt, srt, txt) onto the page.
- **Notes page:** four tabs (Summary, Decisions, Action items, Transcript) and buttons to export PDF or Word.
- **History:** open or delete past meetings. A failed meeting shows what went wrong and a Retry button.

## Stopping the application

Close the run window, or double-click `stop.bat` in the same project folder. Both stop the server completely (nothing keeps running in the background). `stop.bat` also closes the run window and any second copy started from that folder. If port 5000 is busy, the application starts on the next free port and the run window shows the address. The browser tab of a stopped application stays open and shows that the page is not responding; close it by hand.

## Folders

| Folder | Contents |
|---|---|
| `midsem/project/` | The application |
| `finalsem/project/` | The finished application |

## Limits

- Finished application: without a graphics card the speech and notes steps are much slower. The notes model chosen for a 6 GB card (Llama 3.1 8B) was run once, end to end, on the 40-second test meeting. Every measured result in the report used Llama 3.2 3B.
- Progress-review build: the Gemini free tier allows only a limited number of requests per day, and the audio and text of a meeting are sent to Google, so use it for demonstration meetings.
- System audio capture works in Chrome or Edge on Windows. Other setups may record only the microphone.
