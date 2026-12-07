import { Monitor, Moon, Sun, type LucideIcon } from "lucide-react";

import { useThemePreference } from "@/hooks/useTheme";
import { cn } from "@/lib/cn";
import type { ThemePreference } from "@/lib/theme";

const OPTIONS: { value: ThemePreference; label: string; icon: LucideIcon }[] = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
  { value: "system", label: "Match system", icon: Monitor },
];

export function ThemeToggle() {
  const [preference, setPreference] = useThemePreference();
  return (
    <div role="radiogroup" aria-label="Theme" className="flex gap-0.5 rounded-md bg-subtle p-0.5">
      {OPTIONS.map(({ value, label, icon: Icon }) => (
        <button
          key={value}
          type="button"
          role="radio"
          aria-checked={preference === value}
          aria-label={label}
          title={label}
          onClick={() => setPreference(value)}
          className={cn(
            "rounded p-1",
            preference === value ? "bg-surface text-fg shadow-xs" : "text-fg-subtle hover:text-fg",
          )}
        >
          <Icon className="size-3.5" />
        </button>
      ))}
    </div>
  );
}
