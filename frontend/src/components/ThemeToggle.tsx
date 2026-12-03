import { Monitor, Moon, Sun } from "lucide-react"
import { useTheme, type ThemeMode } from "@/lib/theme"
import { cn } from "@/lib/utils"

const MODES: { value: ThemeMode; label: string; icon: typeof Sun }[] = [
    { value: "light", label: "Light theme", icon: Sun },
    { value: "dark", label: "Dark theme", icon: Moon },
    { value: "system", label: "System theme", icon: Monitor },
]

export default function ThemeToggle({ className }: { className?: string }) {
    const { theme, setTheme } = useTheme()
    return (
        <div role="group" aria-label="Theme"
            className={cn("inline-flex items-center rounded-lg border bg-muted/60 p-0.5", className)}>
            {MODES.map(({ value, label, icon: Icon }) => {
                const active = theme === value
                return (
                    <button
                        key={value}
                        type="button"
                        aria-label={label}
                        aria-pressed={active}
                        title={label}
                        onClick={() => setTheme(value)}
                        className={cn(
                            "inline-flex h-7 w-7 items-center justify-center rounded-md text-muted-foreground transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                            active ? "bg-card text-foreground shadow-subtle" : "hover:text-foreground",
                        )}
                    >
                        <Icon className="h-3.5 w-3.5" aria-hidden />
                    </button>
                )
            })}
        </div>
    )
}
