const buttons = document.querySelectorAll(".foodCount")
buttons.forEach((button) =>{
    button.addEventListener('click', (event) => {
        const card = event.target.closest(".card") // knows which food item to update based on the card the button is in
        event.preventDefault() //stops the button's default behavior
        event.stopPropagation() // stops the click event from bubbling up to the card's click event
        const foodId = card.dataset.id // any html attribute starting with "data" can be accessed with dataset
        const delta = parseInt(event.target.dataset.delta)
        fetch(`/${foodId}`, { // fetch sends a request to the server and the server responds
            method: "POST",
            headers: {
                "Content-Type": "application/json" // tells Flask the request is JSON format
            },
            body: JSON.stringify({ delta }) // creates a JS object with the delta value and converts it to JSON format
        }).then((response) => {
                if (!response.ok) {
                    throw new Error("Failed to update count");
                }
                return response.json();
            })
            .then((updated) => {
                const leftEl = card.querySelector(".left");
                if (leftEl) {
                    leftEl.textContent = `${updated.remaining}/${updated.total} left`;
                }

                // 2. Recalculate percentage (0 to 100) and update progress bar width
                const barFill = card.querySelector(".bar > div");
                if (barFill) {
                    const rawPct = updated.total > 0 ? (updated.remaining / updated.total) * 100 : 0;
                    const clampedPct = Math.max(0, Math.min(100, Math.round(rawPct)));
                    barFill.dataset.pct = clampedPct;
                    barFill.style.width = `${clampedPct}%`;
                }
            })
            .catch((err) => {
                console.error(err);
            });
    })
})


// Signup, login, logout buttons
const menuBtn = document.getElementById("userMenuBtn");
const dropdown = document.getElementById("userDropdown");

function closeMenu() {
        dropdown.hidden = true;
        menuBtn.setAttribute("aria-expanded", "false");
}

menuBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    const isOpen = !dropdown.hidden;
    dropdown.hidden = isOpen;
    menuBtn.setAttribute("aria-expanded", String(!isOpen));
});

document.addEventListener("click", (e) => {
    if (!e.target.closest(".user-menu")) {
        closeMenu();
    }
});

document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
        closeMenu();
    }
});

// Count down timer
function parseMinutesLeft(startStr, endStr, now = new Date()) {
    if (!endStr) return null;

    const match = endStr.trim().match(/^(\d{1,2}):(\d{2})$/);
    if (!match) return null;

    const endHour = Number(match[1]);
    const endMin = Number(match[2]);
    if (endHour > 23 || endMin > 59) return null;

    const endDt = new Date(
        now.getFullYear(),
        now.getMonth(),
        now.getDate(),
        endHour,
        endMin,
        0,
        0
    );

    const startMatch = (startStr || "").trim().match(/^(\d{1,2}):(\d{2})$/);
    if (startMatch) {
        const startTotal = Number(startMatch[1]) * 60 + Number(startMatch[2]);
        const endTotal = endHour * 60 + endMin;
        if (endTotal < startTotal) {
            endDt.setDate(endDt.getDate() + 1);
        }
    }

    return (endDt - now) / 60000;
}

function updateExpiryCountdowns() {
    const now = new Date();

    document.querySelectorAll(".card[data-end-time]").forEach((card) => {
        const badge = card.querySelector(".expiry-badge");
        const minsLeft = parseMinutesLeft(
            card.dataset.startTime,
            card.dataset.endTime,
            now
        );

        const isExpired = minsLeft !== null && minsLeft <= 0;
        const isExpiring = !isExpired && minsLeft !== null && minsLeft <= 20;

        card.classList.toggle("card--expired", isExpired);
        card.classList.toggle("card--expiring", isExpiring);

        if (!badge) return;

        if (!isExpiring) {
            badge.hidden = true;
            return;
        }

        const wholeMins = Math.floor(minsLeft);
        badge.textContent = wholeMins < 1 ? "<1m left" : `${wholeMins}m left`;
        badge.hidden = false;
    });
}

updateExpiryCountdowns();
setInterval(updateExpiryCountdowns, 30000);