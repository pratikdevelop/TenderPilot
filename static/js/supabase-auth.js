import { createClient } from "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.120.1/+esm";

const config = window.TENDERPILOT_SUPABASE || {};
if (!config.url || !config.publishableKey) {
  throw new Error("TenderPilot Supabase Auth is not configured.");
}

const supabase = createClient(config.url, config.publishableKey, {
  auth: {
    flowType: "pkce",
    autoRefreshToken: true,
    persistSession: true,
    detectSessionInUrl: true
  }
});
const authMessage = document.querySelector("[data-auth-message]");

function getPostLoginRedirect() {
  const next = new URLSearchParams(window.location.search).get("next");
  if (!next) return "/dashboard/";

  try {
    const target = new URL(next, window.location.origin);
    if (target.origin !== window.location.origin) return "/dashboard/";
    return target.pathname + target.search + target.hash;
  } catch {
    return "/dashboard/";
  }
}

function getAuthCallbackUrl() {
  const callback = new URL("/auth/callback/", window.location.origin);
  const next = new URLSearchParams(window.location.search).get("next");
  if (next) callback.searchParams.set("next", next);
  return callback.toString();
}

function showMessage(message, kind = "info") {
  if (!authMessage) return;
  authMessage.hidden = false;
  authMessage.textContent = message;
  authMessage.dataset.kind = kind;
}

function getCsrfToken() {
  const input = document.querySelector('input[name="csrfmiddlewaretoken"]');
  if (input?.value && input.value !== "NOTPROVIDED") return input.value;
  const match = document.cookie.match(/(?:^|; )csrftoken=([^;]*)/);
  return match ? decodeURIComponent(match[1]) : "";
}

async function postJson(url, payload = {}) {
  const response = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": getCsrfToken()
    },
    body: JSON.stringify(payload)
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.error || "The request could not be completed.");
  return result;
}

function establishDjangoSession(accessToken) {
  return postJson("/auth/session/", { access_token: accessToken });
}

function clearDjangoSession() {
  return postJson("/auth/logout/");
}

function setBusy(form, busy) {
  const button = form.querySelector('button[type="submit"]');
  if (button) button.disabled = busy;
}

function formData(form) {
  return Object.fromEntries(new FormData(form).entries());
}

const loginForm = document.querySelector('[data-auth-form="login"]');
if (loginForm) {
  loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    setBusy(loginForm, true);
    try {
      const values = formData(loginForm);
      const { data, error } = await supabase.auth.signInWithPassword({
        email: values.email,
        password: values.password
      });
      if (error) throw error;
      if (!data.session?.access_token) throw new Error("Supabase did not return a sign-in session.");
      await establishDjangoSession(data.session.access_token);
      window.location.assign(getPostLoginRedirect());
    } catch (error) {
      showMessage(error.message || "Sign-in failed. Check your details and try again.", "error");
    } finally {
      setBusy(loginForm, false);
    }
  });
}

const signupForm = document.querySelector('[data-auth-form="signup"]');
if (signupForm) {
  signupForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    setBusy(signupForm, true);
    try {
      const values = formData(signupForm);
      const { data, error } = await supabase.auth.signUp({
        email: values.email,
        password: values.password,
        options: {
          emailRedirectTo: getAuthCallbackUrl(),
          data: { full_name: values.full_name }
        }
      });
      if (error) throw error;
      if (data.session?.access_token) {
        await establishDjangoSession(data.session.access_token);
        window.location.assign(getPostLoginRedirect());
      } else {
        showMessage("Account request received. Check your email and confirm the address before signing in.");
      }
    } catch (error) {
      showMessage(error.message || "Account creation failed. Please try again.", "error");
    } finally {
      setBusy(signupForm, false);
    }
  });
}

const forgotForm = document.querySelector('[data-auth-form="forgot"]');
if (forgotForm) {
  forgotForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    setBusy(forgotForm, true);
    try {
      const values = formData(forgotForm);
      const { error } = await supabase.auth.resetPasswordForEmail(values.email, {
        redirectTo: window.location.origin + "/auth/reset-password/"
      });
      if (error) throw error;
      showMessage("If an account exists for that email, a password recovery link has been sent.");
    } catch (error) {
      showMessage(error.message || "Could not send the recovery email. Please try again.", "error");
    } finally {
      setBusy(forgotForm, false);
    }
  });
}

const resetForm = document.querySelector('[data-auth-form="reset"]');
if (resetForm) {
  resetForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    setBusy(resetForm, true);
    try {
      const values = formData(resetForm);
      if (values.password !== values.password_confirm) throw new Error("The passwords do not match.");
      const { data: sessionData } = await supabase.auth.getSession();
      if (!sessionData.session) {
        throw new Error("This recovery link is invalid or expired. Request a new password reset email.");
      }
      const { error } = await supabase.auth.updateUser({ password: values.password });
      if (error) throw error;
      await supabase.auth.signOut({ scope: "local" });
      await clearDjangoSession();
      showMessage("Your password has been updated. You can now sign in with your new password.");
      window.setTimeout(() => window.location.assign("/auth/login/"), 1800);
    } catch (error) {
      showMessage(error.message || "Could not update the password.", "error");
    } finally {
      setBusy(resetForm, false);
    }
  });
}

if (document.body.dataset.authPage === "callback") {
  try {
    const { data, error } = await supabase.auth.getSession();
    if (error) throw error;
    if (!data.session?.access_token) {
      throw new Error("The confirmation link is invalid or expired. Please request a new link.");
    }
    await establishDjangoSession(data.session.access_token);
    window.location.replace(getPostLoginRedirect());
  } catch (error) {
    showMessage(error.message || "Could not complete email confirmation.", "error");
  }
}

document.querySelectorAll("[data-auth-logout]").forEach((form) => {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    if (button) button.disabled = true;
    try {
      await supabase.auth.signOut({ scope: "local" });
    } catch (error) {
      console.error("Supabase sign-out failed; clearing the Django session anyway.", error);
    }
    try {
      await clearDjangoSession();
    } finally {
      window.location.assign("/auth/login/");
    }
  });
});

// Re-establish the Django session whenever Supabase rotates its access token.
supabase.auth.onAuthStateChange((event, session) => {
  if (event === "TOKEN_REFRESHED" && session?.access_token) {
    window.setTimeout(() => {
      establishDjangoSession(session.access_token).catch((error) => {
        console.error("Could not refresh the TenderPilot web session.", error);
      });
    }, 0);
  }
});

async function syncExistingBrowserSession() {
  const page = document.body.dataset.authPage;
  if (page === "callback" || document.body.dataset.djangoAuthenticated === "true") return;
  try {
    const { data, error } = await supabase.auth.getSession();
    if (error) throw error;
    if (!data.session?.access_token) return;
    await establishDjangoSession(data.session.access_token);
    if (page === "login" || page === "signup") {
      window.location.replace(getPostLoginRedirect());
    }
  } catch (error) {
    console.warn("Stored Supabase session could not be synced.", error);
  }
}

syncExistingBrowserSession();
