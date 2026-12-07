(() => {
    const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

    function validatePasswordStrength(password) {
        if (!password || !password.trim()) {
            return "Password is required.";
        }
        if (password.length < 8) {
            return "Password must be at least 8 characters long.";
        }
        if (password.length > 256) {
            return "Password must not exceed 256 characters.";
        }
        if (!/[A-Z]/.test(password)) {
            return "Password must include at least one uppercase letter.";
        }
        if (!/[a-z]/.test(password)) {
            return "Password must include at least one lowercase letter.";
        }
        if (!/\d/.test(password)) {
            return "Password must include at least one number.";
        }
        return "";
    }

    function bindPasswordToggle(input, button, showLabel, hideLabel) {
        button.addEventListener("click", () => {
            const isHidden = input.type === "password";
            input.type = isHidden ? "text" : "password";
            button.textContent = isHidden ? "Hide" : "Show";
            button.setAttribute("aria-pressed", String(isHidden));
            button.setAttribute("aria-label", isHidden ? hideLabel : showLabel);
        });
    }

    document.addEventListener("DOMContentLoaded", () => {
        const form = document.getElementById("register-form");
        const fullNameInput = document.getElementById("full_name");
        const emailInput = document.getElementById("email");
        const passwordInput = document.getElementById("password");
        const confirmPasswordInput = document.getElementById("confirm_password");
        const togglePasswordBtn = document.getElementById("toggle-password");
        const toggleConfirmBtn = document.getElementById("toggle-confirm-password");
        const submitBtn = document.getElementById("register-submit-btn");
        const spinner = document.getElementById("register-spinner");
        const btnText = document.getElementById("register-btn-text");
        const alertBox = document.getElementById("register-alert");
        const fullNameError = document.getElementById("full-name-error");
        const emailError = document.getElementById("email-error");
        const passwordError = document.getElementById("password-error");
        const confirmPasswordError = document.getElementById("confirm-password-error");

        if (
            !form ||
            !fullNameInput ||
            !emailInput ||
            !passwordInput ||
            !confirmPasswordInput ||
            !togglePasswordBtn ||
            !toggleConfirmBtn ||
            !submitBtn ||
            !spinner ||
            !btnText ||
            !alertBox ||
            !fullNameError ||
            !emailError ||
            !passwordError ||
            !confirmPasswordError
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
                errorEl.classList.add("d-block");
            } else {
                input.classList.remove("is-invalid");
                errorEl.classList.add("d-none");
                errorEl.classList.remove("d-block");
            }
        }

        function setLoading(isLoading) {
            submitBtn.disabled = isLoading;
            fullNameInput.disabled = isLoading;
            emailInput.disabled = isLoading;
            passwordInput.disabled = isLoading;
            confirmPasswordInput.disabled = isLoading;
            togglePasswordBtn.disabled = isLoading;
            toggleConfirmBtn.disabled = isLoading;
            spinner.classList.toggle("d-none", !isLoading);
            btnText.textContent = isLoading ? "Creating account..." : "Create Member Account";
        }

        function validateInputs() {
            let valid = true;

            const nameVal = fullNameInput.value.trim();
            if (!nameVal) {
                setFieldError(fullNameInput, fullNameError, "Full name is required.");
                valid = false;
            } else {
                setFieldError(fullNameInput, fullNameError, "");
            }

            const emailVal = emailInput.value.trim();
            if (!emailVal) {
                setFieldError(emailInput, emailError, "Email address is required.");
                valid = false;
            } else if (!EMAIL_REGEX.test(emailVal)) {
                setFieldError(emailInput, emailError, "Please enter a valid email address.");
                valid = false;
            } else {
                setFieldError(emailInput, emailError, "");
            }

            const passwordVal = passwordInput.value;
            const pwMsg = validatePasswordStrength(passwordVal);
            if (pwMsg) {
                setFieldError(passwordInput, passwordError, pwMsg);
                valid = false;
            } else {
                setFieldError(passwordInput, passwordError, "");
            }

            const confirmVal = confirmPasswordInput.value;
            if (!confirmVal) {
                setFieldError(
                    confirmPasswordInput,
                    confirmPasswordError,
                    "Please confirm your password."
                );
                valid = false;
            } else if (confirmVal !== passwordVal) {
                setFieldError(
                    confirmPasswordInput,
                    confirmPasswordError,
                    "Passwords do not match."
                );
                valid = false;
            } else {
                setFieldError(confirmPasswordInput, confirmPasswordError, "");
            }

            return valid;
        }

        bindPasswordToggle(
            passwordInput,
            togglePasswordBtn,
            "Show password",
            "Hide password"
        );
        bindPasswordToggle(
            confirmPasswordInput,
            toggleConfirmBtn,
            "Show confirm password",
            "Hide confirm password"
        );

        [
            [fullNameInput, fullNameError],
            [emailInput, emailError],
            [passwordInput, passwordError],
            [confirmPasswordInput, confirmPasswordError],
        ].forEach(([input, errorEl]) => {
            input.addEventListener("input", () => {
                if (input.classList.contains("is-invalid")) {
                    setFieldError(input, errorEl, "");
                }
                clearAlert();
            });
        });

        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            clearAlert();

            if (!validateInputs()) {
                return;
            }

            setLoading(true);

            try {
                const response = await fetch("/api/auth/register", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        Accept: "application/json",
                    },
                    credentials: "same-origin",
                    body: JSON.stringify({
                        full_name: fullNameInput.value.trim(),
                        email: emailInput.value.trim(),
                        password: passwordInput.value,
                    }),
                });

                const payload = await response.json().catch(() => ({}));

                if (!response.ok) {
                    showAlert(
                        payload.message || "Unable to complete registration. Please check your details.",
                        "danger"
                    );
                    setLoading(false);
                    return;
                }

                form.reset();
                showAlert(
                    "Registration successful! Your Member account is ready. Please sign in.",
                    "success"
                );
            } catch (_error) {
                showAlert(
                    "Unable to reach the server. Please check your connection and try again.",
                    "danger"
                );
            } finally {
                setLoading(false);
            }
        });
    });
})();
