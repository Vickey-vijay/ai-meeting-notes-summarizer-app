// Records the shared tab/window/screen audio mixed with the microphone, and saves it to the server in chunks.
(() => {
  const $ = (id) => document.getElementById(id);
  const msg = $("msg"), timerEl = $("timer");
  let meetingId = null, recorder = null, streams = [], ctx = null, tick = null, startedAt = 0;
  let queue = Promise.resolve(), failed = false, index = 0;

  const say = (t, bad) => { msg.textContent = t; msg.classList.toggle("error", !!bad); };
  const fmt = (s) => String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");

  async function post(url, body) {
    for (let attempt = 1; attempt <= 3; attempt++) {
      try {
        const r = await fetch(url, { method: "POST", body });
        const data = await r.json().catch(() => ({}));
        if (r.ok) return data;
        if (r.status < 500) throw new Error(data.error || "The server refused the request.");
      } catch (e) { if (attempt === 3) throw e; }
      await new Promise((ok) => setTimeout(ok, 800 * attempt));
    }
  }

  function sendChunk(blob) {
    if (!blob.size) return;
    queue = queue.then(() => post(`/api/recordings/${meetingId}/chunk?i=${index++}`, blob)).catch((e) => {
      failed = true; say("A part of the recording could not be saved: " + e.message, true);
    });
  }

  async function start() {
    say("");
    let display, mic;
    try {
      display = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: true });
    } catch (e) { return say("Sharing was cancelled. Press Start and pick a screen, window or tab.", true); }
    try {
      mic = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (e) { mic = null; say("The microphone is blocked, so only the shared audio is recorded.", true); }
    streams = [display, mic].filter(Boolean);

    ctx = new AudioContext();
    const dest = ctx.createMediaStreamDestination();
    let sources = 0;
    if (display.getAudioTracks().length) { ctx.createMediaStreamSource(new MediaStream(display.getAudioTracks())).connect(dest); sources++; }
    else say("No system audio was shared. Press Cancel and start again with Share system audio ticked, or only your microphone is recorded.", true);
    if (mic) { ctx.createMediaStreamSource(mic).connect(dest); sources++; }
    if (!sources) { stopStreams(); return say("There is no sound to record. Share system audio or allow the microphone.", true); }

    const created = await post("/api/recordings", new Blob([]));
    meetingId = created.id; index = 0; failed = false; queue = Promise.resolve();
    const type = MediaRecorder.isTypeSupported("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : "audio/webm";
    recorder = new MediaRecorder(dest.stream, { mimeType: type });
    recorder.ondataavailable = (e) => sendChunk(e.data);
    recorder.start(5000); // a chunk every 5 seconds, so a crash loses at most the last few seconds
    display.getVideoTracks()[0]?.addEventListener("ended", () => { if (recorder && recorder.state !== "inactive") finish(); });
    startedAt = Date.now();
    tick = setInterval(() => { timerEl.textContent = fmt(Math.floor((Date.now() - startedAt) / 1000)); }, 500);
    $("start").hidden = true; $("stop").hidden = false; $("cancel").hidden = false;
  }

  function stopStreams() {
    clearInterval(tick);
    streams.forEach((s) => s.getTracks().forEach((t) => t.stop()));
    if (ctx) ctx.close();
    streams = []; ctx = null;
  }

  async function finish() {
    if (!recorder) return;
    const r = recorder; recorder = null;
    await new Promise((ok) => { r.onstop = ok; r.stop(); });
    stopStreams();
    say("Saving the recording...");
    await queue;
    if (failed) return say("Some parts could not be saved. The meeting was not processed. Press Start to record again.", true);
    try {
      const res = await post(`/api/recordings/${meetingId}/finish`, new Blob([]));
      window.location = res.url;
    } catch (e) { say(e.message, true); }
  }

  async function cancel() {
    if (recorder) { recorder.ondataavailable = null; try { recorder.stop(); } catch (e) {} recorder = null; }
    stopStreams();
    if (meetingId) await post(`/api/recordings/${meetingId}/cancel`, new Blob([])).catch(() => {});
    meetingId = null; timerEl.textContent = "00:00";
    $("start").hidden = false; $("stop").hidden = true; $("cancel").hidden = true;
    say("Recording cancelled and removed.");
  }

  $("start").addEventListener("click", start);
  $("stop").addEventListener("click", finish);
  $("cancel").addEventListener("click", cancel);
})();
