let remaining = 25 * 60;
let timerId = null;
const display = document.getElementById("timerDisplay");
function paintTimer() {
  if (!display) return;
  const mins = String(Math.floor(remaining / 60)).padStart(2, "0");
  const secs = String(remaining % 60).padStart(2, "0");
  display.textContent = `${mins}:${secs}`;
}
document.getElementById("startTimer")?.addEventListener("click", () => {
  if (timerId) return;
  timerId = setInterval(() => {
    if (remaining > 0) { remaining--; paintTimer(); }
    else { clearInterval(timerId); timerId = null; alert("Focus session complete! Record your minutes below."); }
  }, 1000);
});
document.getElementById("pauseTimer")?.addEventListener("click", () => {
  clearInterval(timerId); timerId = null;
});
document.getElementById("resetTimer")?.addEventListener("click", () => {
  clearInterval(timerId); timerId = null; remaining = 25 * 60; paintTimer();
});
paintTimer();
