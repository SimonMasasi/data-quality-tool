/**
 * Light / dark / system theme. The choice is per device (localStorage) and is
 * applied as a `dark` class on <html>; index.css maps colours from it.
 *
 * public/theme-init.js applies the saved choice before the bundle loads, so a
 * dark-mode user never sees a light flash. Keep its key and rules in step.
 */
import { isTauri } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";

export type ThemePreference = "light" | "dark" | "system";

const STORAGE_KEY = "dq.theme";

let preference: ThemePreference = readPreference();
const listeners = new Set<() => void>();

function readPreference(): ThemePreference {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    return saved === "light" || saved === "dark" ? saved : "system";
  } catch {
    return "system";
  }
}

// jsdom (tests) has no matchMedia.
function systemQuery(): MediaQueryList | null {
  return typeof window.matchMedia === "function" ? window.matchMedia("(prefers-color-scheme: dark)") : null;
}

function apply() {
  const dark = preference === "dark" || (preference === "system" && Boolean(systemQuery()?.matches));
  document.documentElement.classList.toggle("dark", dark);
}

/** Match the native title bar to the app; `null` hands it back to the OS. */
function applyNative() {
  if (!isTauri()) return;
  getCurrentWindow()
    .setTheme(preference === "system" ? null : preference)
    .catch((error: unknown) => console.warn("could not set the window theme", error));
}

/** Call once at startup, before rendering. */
export function initTheme() {
  apply();
  applyNative();
  systemQuery()?.addEventListener("change", () => {
    if (preference === "system") apply();
  });
}

export function getThemePreference(): ThemePreference {
  return preference;
}

export function setThemePreference(next: ThemePreference) {
  preference = next;
  try {
    localStorage.setItem(STORAGE_KEY, next);
  } catch {
    // Storage unavailable: the choice still holds for this session.
  }
  apply();
  applyNative();
  listeners.forEach((notify) => notify());
}

export function subscribeTheme(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
