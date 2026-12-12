"use client";

import { CircleHalfIcon } from "@phosphor-icons/react";
import { useSyncExternalStore } from "react";
import { currentTheme, subscribeTheme, switchTheme, type Theme } from "@/lib/theme";

const onServer = (): Theme => "light";

// "Switch theme" in the account menu: flips between light and dark and remembers the choice.
export function ThemeSwitch() {
  const theme = useSyncExternalStore(subscribeTheme, currentTheme, onServer);
  return (
    <button type="button" className="btn btn-ghost btn-block menu-item" onClick={switchTheme}>
      <CircleHalfIcon size={18} aria-hidden="true" />
      <span className="grow">Switch theme</span>
      <span className="badge badge-neutral" aria-live="polite">{theme === "dark" ? "Dark" : "Light"}</span>
    </button>
  );
}
