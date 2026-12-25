(() => {
  const drop = document.getElementById("drop"), input = document.getElementById("file"), msg = document.getElementById("msg");
  const say = (t, bad) => { msg.textContent = t; msg.classList.toggle("error", !!bad); };

  async function send(file) {
    say("Uploading " + file.name + " ...");
    const form = new FormData();
    form.append("file", file);
    try {
      const r = await fetch("/api/upload", { method: "POST", body: form });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) return say(data.error || "The upload failed. Try again.", true);
      window.location = data.url;
    } catch (e) { say("The upload failed. Check that the app is still running and try again.", true); }
  }

  input.addEventListener("change", () => input.files[0] && send(input.files[0]));
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => e.dataTransfer.files[0] && send(e.dataTransfer.files[0]));
})();
