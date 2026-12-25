document.querySelectorAll("button.del").forEach((b) => b.addEventListener("click", async () => {
  if (!confirm("Delete this meeting and its files? This cannot be undone.")) return;
  const r = await fetch(`/api/meetings/${b.dataset.id}/delete`, { method: "POST" });
  if (r.ok) b.closest("tr").remove();
}));
