const API_URL = "http://127.0.0.1:5000";

function validateEmail(email) {
    return /^[A-Za-z0-9]+(?:\.[A-Za-z0-9]+)*@[A-Za-z0-9]+(?:\.[A-Za-z0-9]+)*\.[A-Za-z]{2,}$/.test(email.trim());
}

function validateRegistration(payload) {
    if (!payload.full_name.trim()) {
        return "Please enter your full name.";
    }
    if (payload.full_name.length > 30) {
        return "Full name must be 30 characters or fewer.";
    }
    if (!/^[\p{L} ]+$/u.test(payload.full_name.trim()) || !/\p{L}/u.test(payload.full_name)) {
        return "Full name can contain letters and spaces only.";
    }
    if (!validateEmail(payload.email)) {
        return "Enter a valid email address, such as name@example.com.";
    }
    if (payload.email.length > 50) {
        return "Email address must be 50 characters or fewer.";
    }
    if (!payload.password.trim()) {
        return "Please enter a password.";
    }
    if (payload.password.length > 20) {
        return "Password must be 20 characters or fewer.";
    }
    if (!/[A-Z]/.test(payload.password)) {
        return "Password must include at least one uppercase letter.";
    }
    if (!/[a-z]/.test(payload.password)) {
        return "Password must include at least one lowercase letter.";
    }
    if (!/[0-9]/.test(payload.password)) {
        return "Password must include at least one digit.";
    }
    if (!/[^A-Za-z0-9\s]/.test(payload.password)) {
        return "Password must include at least one special character.";
    }
    return "";
}

function validateLogin(payload) {
    if (!validateEmail(payload.email)) {
        return "Enter a valid email address, such as name@example.com.";
    }
    if (!payload.password.trim()) {
        return "Please enter your password.";
    }
    return "";
}

async function submitAuthForm(event, endpoint, payload, messageElement, validator, successRedirect) {
    event.preventDefault();
    messageElement.textContent = "";
    messageElement.classList.remove("text-danger", "text-success");

    const validationError = validator(payload);
    if (validationError) {
        messageElement.textContent = validationError;
        messageElement.classList.add("text-danger");
        return;
    }

    messageElement.textContent = "Please wait...";

    let response;
    try {
        response = await fetch(`${API_URL}/${endpoint}`, {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
    } catch (error) {
        messageElement.textContent = "Could not connect to the backend. Make sure server.py is running on port 5000.";
        messageElement.classList.add("text-danger");
        return;
    }

    let data = {};
    if (response.headers.get("content-type")?.includes("application/json")) {
        try {
            data = await response.json();
        } catch (error) {
            if (!(error instanceof SyntaxError)) {
                throw error;
            }
            messageElement.textContent = `The backend returned invalid JSON (HTTP ${response.status}).`;
            messageElement.classList.add("text-danger");
            return;
        }
    }

    messageElement.textContent = data.message ||
        `The server returned an unexpected response (HTTP ${response.status}). Check the backend terminal for details.`;
    messageElement.classList.add(response.ok ? "text-success" : "text-danger");

    if (response.ok) {
        event.target.reset();
        if (successRedirect) {
            window.location.href = successRedirect;
        }
    }
}

document.getElementById("registerForm")?.addEventListener("submit", (event) => {
    submitAuthForm(
        event,
        "register",
        {
            full_name: document.getElementById("fullName").value,
            email: document.getElementById("regEmail").value,
            password: document.getElementById("regPassword").value
        },
        document.getElementById("registerMessage"),
        validateRegistration,
        "login.html"
    );
});

document.getElementById("loginForm")?.addEventListener("submit", (event) => {
    submitAuthForm(
        event,
        "login",
        {
            email: document.getElementById("loginEmail").value,
            password: document.getElementById("loginPassword").value
        },
        document.getElementById("loginMessage"),
        validateLogin,
        "index.html#admin-portal"
    );
});
