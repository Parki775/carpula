// Light or dark. The app follows the device until someone presses "Switch theme"; from then on
// their choice is kept in localStorage and set as data-theme on <html>, and globals.css does the rest.

export type Theme = "light" | "dark";

const KEY = "carpula.theme";
const EVENT = "carpula-theme";
// The browser toolbar colour on phones, the same as --bg.
const TOOLBAR: Record<Theme, string> = { light: "#fff6ec", dark: "#121517" };

// Runs in <head> before the page paints, so a saved theme never flashes the other one first.
// It also keeps every open tab in step when the theme is switched in one of them.
export const THEME_SCRIPT = `(function(){
var k=${JSON.stringify(KEY)},c=${JSON.stringify(TOOLBAR)},d=document.documentElement;
function a(t){if(t!=="light"&&t!=="dark")return;d.setAttribute("data-theme",t);
document.querySelectorAll('meta[name="theme-color"]').forEach(function(m){m.setAttribute("content",c[t])});
window.dispatchEvent(new Event(${JSON.stringify(EVENT)}))}
function s(){try{a(localStorage.getItem(k))}catch(e){}}
s();document.addEventListener("DOMContentLoaded",s);
window.addEventListener("storage",function(e){if(e.key===k)a(e.newValue)});
})();`;

const darkQuery = () => window.matchMedia("(prefers-color-scheme: dark)");

// The theme on screen right now.
export function currentTheme(): Theme {
  const chosen = document.documentElement.getAttribute("data-theme");
  if (chosen === "light" || chosen === "dark") return chosen;
  return darkQuery().matches ? "dark" : "light";
}

export function setTheme(theme: Theme) {
  document.documentElement.setAttribute("data-theme", theme);
  document.querySelectorAll('meta[name="theme-color"]').forEach((m) => m.setAttribute("content", TOOLBAR[theme]));
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // Storage blocked: the switch lasts until the page reloads.
  }
  window.dispatchEvent(new Event(EVENT));
}

export function switchTheme() {
  setTheme(currentTheme() === "dark" ? "light" : "dark");
}

// For useSyncExternalStore: fires when someone switches, in this tab or another, or the device setting changes.
export function subscribeTheme(onChange: () => void) {
  const mq = darkQuery();
  mq.addEventListener("change", onChange);
  window.addEventListener(EVENT, onChange);
  return () => {
    mq.removeEventListener("change", onChange);
    window.removeEventListener(EVENT, onChange);
  };
}
