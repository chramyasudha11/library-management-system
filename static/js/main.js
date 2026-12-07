document.addEventListener("DOMContentLoaded", () => {
    const checkBtn = document.getElementById("check-health-btn");
    const statusBox = document.getElementById("health-status-box");
    const statusTitle = document.getElementById("health-status-title");
    const statusDetails = document.getElementById("health-status-details");

    if (!checkBtn || !statusBox || !statusTitle || !statusDetails) {
        return;
    }

    checkBtn.addEventListener("click", async () => {
        checkBtn.disabled = true;
        statusBox.className = "alert alert-secondary mb-0";
        statusTitle.textContent = "Checking system health...";
        statusDetails.textContent = "";

        try {
            const response = await fetch("/health", {
                headers: { Accept: "application/json" },
            });
            const payload = await response.json();

            if (!response.ok) {
                throw new Error(payload.message || `HTTP ${response.status}`);
            }

            statusBox.className = "alert alert-success mb-0";
            statusTitle.textContent = `Status: ${payload.status.toUpperCase()} (${payload.service})`;
            statusDetails.textContent = `Timestamp: ${payload.timestamp}`;
        } catch (error) {
            statusBox.className = "alert alert-danger mb-0";
            statusTitle.textContent = "Health check failed";
            statusDetails.textContent = error instanceof Error ? error.message : "Unknown error";
        } finally {
            checkBtn.disabled = false;
        }
    });
});
