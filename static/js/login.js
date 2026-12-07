(() => {
    const ROLE_REDIRECTS = {
        Admin: "/admin",
        Librarian: "/librarian/operations",
        Member: "/member",
    };

    const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

    function resolveRedirectUrl(role) {
        return ROLE_REDIRECTS[role] || "/";
    }

    document.addEventListener("DOMContentLoaded", () => {
        const form = document.getElementById("login-form");
        const emailInput = document.getElementById("email");
        const passwordInput = document.getElementById("password");
        const togglePasswordBtn = document.getElementById("toggle-password");
        const submitBtn = document.getElementById("login-submit-btn");
        const spinner = document.getElementById("login-spinner");
        const btnText = document.getElementById("login-btn-text");
        const alertBox = document.getElementById("login-alert");
        const emailError = document.getElementById("email-error");
        const passwordError = document.getElementById("password-error");

        if (
            !form ||
            !emailInput ||
            !passwordInput ||
            !togglePasswordBtn ||
            !submitBtn ||
            !spinner ||
            !btnText ||
            !alertBox ||
            !emailError ||
            !passwordError
        ) {
            return;
        }

        function showAlert(message, type = "danger") {
            alertBox.className = `alert alert-${type} small py-2 px-3 mb-3`;
            alertBox.textContent = message;
        }

        function clearAlert() {
            alertBox.className = "alert d-none small py-2 px-3 mb-3";
            alertBox.textContent = "";
        }

        function setFieldError(input, errorEl, message) {
            if (message) {
                input.classList.add("is-invalid");
                errorEl.textContent = message;
                errorEl.classList.remove("d-none");
            } else {
                input.classList.remove("is-invalid");
                errorEl.classList.add("d-none");
            }
        }

        function setLoading(isLoading) {
            submitBtn.disabled = isLoading;
            emailInput.disabled = isLoading;
            passwordInput.disabled = isLoading;
            togglePasswordBtn.disabled = isLoading;
            spinner.classList.toggle("d-none", !isLoading);
            btnText.textContent = isLoading ? "Signing in..." : "Sign In";
        }

        function validateInputs() {
            let valid = true;
            const emailVal = emailInput.value.trim();
            const passwordVal = passwordInput.value;

            if (!emailVal) {
                setFieldError(emailInput, emailError, "Email address is required.");
                valid = false;
            } else if (!EMAIL_REGEX.test(emailVal)) {
                setFieldError(emailInput, emailError, "Please enter a valid email address.");
                valid = false;
            } else {
                setFieldError(emailInput, emailError, "");
            }

            if (!passwordVal) {
                setFieldError(passwordInput, passwordError, "Password is required.");
                valid = false;
            } else {
                setFieldError(passwordInput, passwordError, "");
            }

            return valid;
        }

        togglePasswordBtn.addEventListener("click", () => {
            const isHidden = passwordInput.type === "password";
            passwordInput.type = isHidden ? "text" : "password";
            togglePasswordBtn.textContent = isHidden ? "Hide" : "Show";
            togglePasswordBtn.setAttribute("aria-pressed", String(isHidden));
            togglePasswordBtn.setAttribute(
                "aria-label",
                isHidden ? "Hide password" : "Show password"
            );
        });

        emailInput.addEventListener("input", () => {
            if (emailInput.classList.contains("is-invalid")) {
                setFieldError(emailInput, emailError, "");
            }
            clearAlert();
        });

        passwordInput.addEventListener("input", () => {
            if (passwordInput.classList.contains("is-invalid")) {
                setFieldError(passwordInput, passwordError, "");
            }
            clearAlert();
        });

        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            clearAlert();

            if (!validateInputs()) {
                return;
            }

            setLoading(true);

            try {
                const response = await fetch("/api/auth/login", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        Accept: "application/json",
                    },
                    credentials: "same-origin",
                    body: JSON.stringify({
                        email: emailInput.value.trim(),
                        password: passwordInput.value,
                    }),
                });

                const payload = await response.json().catch(() => ({}));

                if (!response.ok) {
                    showAlert(
                        payload.message || "Unable to sign in. Please check your credentials.",
                        "danger"
                    );
                    setLoading(false);
                    return;
                }

                const role = payload.user && payload.user.role;
                showAlert("Login successful. Redirecting...", "success");
                window.location.assign(resolveRedirectUrl(role));
            } catch (_error) {
                showAlert(
                    "Unable to reach the server. Please check your connection and try again.",
                    "danger"
                );
                setLoading(false);
            }
        });
    });
})();
