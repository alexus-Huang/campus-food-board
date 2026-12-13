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
                // 1. Update "X/Y left" text on this card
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