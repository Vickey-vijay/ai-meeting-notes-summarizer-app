(() => {
  // Tabs on the notes page
  document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll(".tabs button").forEach((x) => x.classList.toggle("on", x === b));
    document.querySelectorAll(".tab").forEach((t) => { t.hidden = t.id !== "tab-" + b.dataset.tab; });
  }));

  // A link such as /meetings/3#actions opens that tab
  const wanted = document.querySelector(`.tabs button[data-tab="${location.hash.slice(1)}"]`);
  if (wanted) wanted.click();

  // Status without a page reload
  const box = document.getElementById("progress");
  if (!box) return;
  const id = box.dataset.id, order = ["uploading", "transcribing", "summarizing", "done"];
  const retry = document.getElementById("retry"), err = document.getElementById("error");

  function paint(status) {
    const at = order.indexOf(status);
    document.querySelectorAll(".stages li").forEach((li) => {
      const i = order.indexOf(li.dataset.stage);
      li.className = status === "failed" ? "" : i < at ? "past" : i === at ? "now" : "";
    });
  }
  let timer = null;
  async function poll() {
    try {
      const m = await (await fetch(`/api/meetings/${id}`)).json();
      paint(m.status);
      err.textContent = m.status === "failed" ? (m.error || "Processing failed. Press Retry.") : "";
      retry.hidden = m.status !== "failed";
      if (m.status === "done") { clearInterval(timer); window.location.reload(); }
      if (m.status === "failed") clearInterval(timer);
    } catch (e) { err.textContent = "Lost contact with the app. Check that it is still running."; }
  }
  retry.addEventListener("click", async () => {
    retry.hidden = true; err.textContent = "";
    await fetch(`/api/meetings/${id}/retry`, { method: "POST" });
    timer = setInterval(poll, 1500); poll();
  });
  paint(box.dataset.status);
  if (!["done", "failed"].includes(box.dataset.status)) { timer = setInterval(poll, 1500); poll(); }
})();
