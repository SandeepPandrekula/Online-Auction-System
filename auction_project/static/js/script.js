// Countdown timer for auction end times
function startTimer(endTimeStr, elementId) {
    const el = document.getElementById(elementId);
    if (!el) return;

    function update() {
        const now = new Date();
        const end = new Date(endTimeStr.replace("T", " ") + ":00");
        const diff = end - now;

        if (isNaN(diff) || diff <= 0) {
            el.textContent = "Auction Ended";
            el.style.color = "#ef4444";
            return;
        }

        const days    = Math.floor(diff / (1000 * 60 * 60 * 24));
        const hours   = Math.floor((diff / (1000 * 60 * 60)) % 24);
        const minutes = Math.floor((diff / (1000 * 60)) % 60);
        const seconds = Math.floor((diff / 1000) % 60);

        let display = "";
        if (days > 0)    display += days + "d ";
        if (hours > 0)   display += hours + "h ";
        display += minutes + "m " + seconds + "s";

        el.textContent = display;

        // Color based on urgency
        if (diff < 3600000) {          // < 1 hour
            el.style.color = "#ef4444";
        } else if (diff < 86400000) {  // < 1 day
            el.style.color = "#f59e0b";
        } else {
            el.style.color = "#22c55e";
        }
    }

    update();
    setInterval(update, 1000);
}

// Auto-dismiss flash messages after 4 seconds
document.addEventListener("DOMContentLoaded", function () {
    const flashes = document.querySelectorAll(".flash-msg");
    flashes.forEach(function (el) {
        setTimeout(function () {
            el.style.transition = "opacity .5s";
            el.style.opacity = "0";
            setTimeout(function () { el.remove(); }, 500);
        }, 4000);
    });
});
