document.addEventListener("DOMContentLoaded", () => {
    const alertBox = document.getElementById("account-alert");
    const showMessage = (message, success = false) => {
        alertBox.textContent = message;
        alertBox.className = `alert ${success ? "alert-success" : "alert-danger"}`;
    };
    const send = async (url, method, payload) => {
        const response = await fetch(url, {method, headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)});
        const data = await response.json();
        if (!response.ok) throw new Error(data.message || "Request failed.");
        return data;
    };
    document.getElementById("profile-form").addEventListener("submit", async (event) => {
        event.preventDefault();
        try {
            const data = await send("/api/account/profile", "PATCH", {
                full_name: document.getElementById("profile-name").value,
                email: document.getElementById("profile-email").value,
                current_password: document.getElementById("profile-current-password").value
            });
            document.getElementById("profile-current-password").value = "";
            showMessage(data.message, true);
        } catch (error) { showMessage(error.message); }
    });
    document.getElementById("password-form").addEventListener("submit", async (event) => {
        event.preventDefault();
        const next = document.getElementById("password-new").value;
        if (next !== document.getElementById("password-confirm").value) return showMessage("New password and confirmation do not match.");
        try {
            const data = await send("/api/account/password", "POST", {
                current_password: document.getElementById("password-current").value, new_password: next
            });
            event.target.reset();
            showMessage(data.message, true);
        } catch (error) { showMessage(error.message); }
    });
});
