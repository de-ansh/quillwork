import { createContext, useContext, useEffect, useState, type ReactNode } from "react"

export type ThemeMode = "light" | "dark" | "system"

const STORAGE_KEY = "qw_theme"

type ThemeContextValue = {
    theme: ThemeMode
    resolved: "light" | "dark"
    setTheme: (next: ThemeMode) => void
}

const ThemeContext = createContext<ThemeContextValue | null>(null)

function systemPrefersDark(): boolean {
    return typeof window !== "undefined" && window.matchMedia("(prefers-color-scheme: dark)").matches
}

export function ThemeProvider({ children }: { children: ReactNode }) {
    const [theme, setThemeState] = useState<ThemeMode>(() => {
        try {
            const saved = localStorage.getItem(STORAGE_KEY)
            if (saved === "light" || saved === "dark" || saved === "system") return saved
        } catch {
            // ignore storage restrictions
        }
        return "system"
    })
    const [sysDark, setSysDark] = useState<boolean>(systemPrefersDark)

    useEffect(() => {
        const mq = window.matchMedia("(prefers-color-scheme: dark)")
        const onChange = (e: MediaQueryListEvent) => setSysDark(e.matches)
        mq.addEventListener("change", onChange)
        return () => mq.removeEventListener("change", onChange)
    }, [])

    const resolved: "light" | "dark" = theme === "system" ? (sysDark ? "dark" : "light") : theme

    useEffect(() => {
        document.documentElement.classList.toggle("dark", resolved === "dark")
    }, [resolved])

    const setTheme = (next: ThemeMode) => {
        setThemeState(next)
        try {
            localStorage.setItem(STORAGE_KEY, next)
        } catch {
            // ignore storage restrictions
        }
    }

    return <ThemeContext.Provider value={{ theme, resolved, setTheme }}>{children}</ThemeContext.Provider>
}

export function useTheme(): ThemeContextValue {
    const ctx = useContext(ThemeContext)
    if (!ctx) throw new Error("useTheme must be used within ThemeProvider")
    return ctx
}
