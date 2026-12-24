const timeFormatter = new Intl.DateTimeFormat([], {
    hour: "numeric",
    minute: "2-digit",
});

function formatLocalRanges() {
    document.querySelectorAll(".card[data-start-at][data-end-at]").forEach((card) => {
        const el = card.querySelector("[data-time-range]");
        if (!el) return;
        const start = new Date(card.dataset.startAt);
        const end = new Date(card.dataset.endAt);
        if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return;
        el.textContent = `🕒 ${timeFormatter.format(start)} - ${timeFormatter.format(end)}`;
    });
}

function updateExpiryCountdowns() {
    const now = Date.now();
    document.querySelectorAll(".card[data-end-at]").forEach((card) => {
        const badge = card.querySelector(".expiry-badge");
        const endMs = Date.parse(card.dataset.endAt);
        if (Number.isNaN(endMs)) return;

        const secsLeft = (endMs - now) / 1000;
        const minsLeft = secsLeft / 60;
        const isExpired = secsLeft <= 0;
        const isExpiring = !isExpired && minsLeft <= 20;

        card.classList.toggle("card--expired", isExpired);
        card.classList.toggle("card--expiring", isExpiring);

        if (!badge) return;
        if (!isExpiring) {
            badge.hidden = true;
            return;
        }
        const wholeMins = Math.floor(minsLeft);
        const remSecs = Math.max(0, Math.floor(secsLeft % 60));
        badge.textContent = wholeMins < 1 ? `${remSecs}s left` : `${wholeMins}m ${remSecs}s left`;
        badge.hidden = false;
    });
}

const userMenuBtn = document.getElementById("userMenuBtn");
const userDropdown = document.getElementById("userDropdown");

function setUserMenuOpen(isOpen) {
    if (!userMenuBtn || !userDropdown) return;
    userDropdown.hidden = !isOpen;
    userMenuBtn.setAttribute("aria-expanded", String(isOpen));
}

if (userMenuBtn && userDropdown) {
    userMenuBtn.addEventListener("click", (event) => {
        event.stopPropagation();
        const isOpen = userMenuBtn.getAttribute("aria-expanded") === "true";
        setUserMenuOpen(!isOpen);
    });

    document.addEventListener("click", (event) => {
        if (userDropdown.hidden) return;
        if (!userDropdown.contains(event.target) && !userMenuBtn.contains(event.target)) {
            setUserMenuOpen(false);
        }
    });

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !userDropdown.hidden) {
            setUserMenuOpen(false);
            userMenuBtn.focus();
        }
    });
}

document.addEventListener("click", async (event) => {
    const btn = event.target.closest(".foodCount, [data-delta]");
    if (!btn) return;

    // Stop <summary> from toggling <details> open/closed when adjusting counts.
    event.preventDefault();
    event.stopPropagation();

    const card = btn.closest(".card");
    const foodId = card?.dataset.foodId || card?.dataset.id || btn.dataset.foodId;
    if (!foodId) return;

    const delta = Number(btn.dataset.delta);
    if (delta !== 1 && delta !== -1) return;

    const stepper = btn.closest(".stepper");
    const buttons = stepper ? [...stepper.querySelectorAll("button")] : [btn];
    buttons.forEach((b) => { b.disabled = true; });

    try {
        const res = await fetch(`/${encodeURIComponent(foodId)}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ delta }),
        });

        if (res.status === 401) {
            window.location.href = "/login";
            return;
        }
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            console.warn("Count update failed:", res.status, err.error || "");
            return;
        }

        const data = await res.json();
        const remaining = Number(data.remaining);
        const total = Number(data.total);

        const leftEl = card.querySelector(".left");
        if (leftEl && Number.isFinite(remaining) && Number.isFinite(total)) {
            leftEl.dataset.remaining = String(remaining);
            leftEl.dataset.total = String(total);
            leftEl.textContent = `${remaining}/${total} left`;
        }

        const barFill = card.querySelector(".bar > div");
        if (barFill && Number.isFinite(remaining) && Number.isFinite(total) && total > 0) {
            const pct = Math.max(0, Math.min(100, (remaining / total) * 100));
            barFill.dataset.pct = String(Math.round(pct));
            barFill.style.width = `${pct}%`;
        }

        card.classList.toggle("card--soldout", remaining <= 0);
    } finally {
        buttons.forEach((b) => { b.disabled = false; });
    }
});

formatLocalRanges();
updateExpiryCountdowns();
setInterval(updateExpiryCountdowns, 1000);