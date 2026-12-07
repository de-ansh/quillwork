import { useState } from "react"
import { Link, NavLink, Navigate, Outlet, useLocation } from "react-router-dom"
import { useQueryClient } from "@tanstack/react-query"
import { CalendarDays, FileText, Lightbulb, LogOut, Menu, Plus, Settings2, X } from "lucide-react"
import Logo from "@/components/Logo"
import { PanelSkeleton } from "@/components/Panel"
import ThemeToggle from "@/components/ThemeToggle"
import { Button } from "@/components/ui/button"
import { api, type Me } from "@/lib/api"
import { missingSetup, useIdeas, useMe, usePosts, useProfile } from "@/lib/queries"
import { cn } from "@/lib/utils"

const NAV = [
    { to: "/", label: "Posts", icon: FileText },
    { to: "/ideas", label: "Ideas", icon: Lightbulb },
    { to: "/calendar", label: "Planner", icon: CalendarDays },
    { to: "/settings", label: "Settings", icon: Settings2 },
] as const

function initials(name: string, email: string | null): string {
    const src = (name || email || "U").trim()
    const parts = src.split(/\s+/)
    return parts.length > 1 ? (parts[0][0] + parts[1][0]).toUpperCase() : src.slice(0, 2).toUpperCase()
}

function SidebarContent({
    me,
    todoCount,
    ideaCount,
    onNavigate,
    onSignOut,
}: {
    me: Me
    todoCount?: number
    ideaCount?: number
    onNavigate?: () => void
    onSignOut: () => void
}) {
    const integrations = [
        { label: "LinkedIn", ok: me.linkedin_connected, href: "/settings#linkedin" },
        { label: "Gemini AI", ok: me.has_gemini_key, href: "/settings#gemini" },
        { label: "Slack Bot", ok: me.slack_connected, href: "/settings#slack", optional: true },
    ]
    return (
        <div className="flex h-full flex-col">
            <div className="flex h-14 items-center gap-2.5 border-b px-4">
                <Logo className="h-7 w-7 shrink-0" />
                <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                        <span className="text-sm font-semibold tracking-tight">Quillwork</span>
                        <span className="rounded bg-gold/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-gold">
                            Studio
                        </span>
                    </div>
                </div>
            </div>

            <nav className="flex-1 space-y-1 p-3" aria-label="Main">
                <p className="px-2.5 pb-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">Workspace</p>
                {NAV.map(({ to, label, icon: Icon }) => {
                    const count = to === "/" ? todoCount : to === "/ideas" ? ideaCount : undefined
                    return (
                        <NavLink
                            key={to}
                            to={to}
                            end={to === "/"}
                            onClick={onNavigate}
                            className={({ isActive }) =>
                                cn(
                                    "group flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium transition-colors",
                                    isActive
                                        ? "bg-primary text-primary-foreground shadow-subtle"
                                        : "text-muted-foreground hover:bg-accent hover:text-foreground",
                                )
                            }
                        >
                            {({ isActive }) => (
                                <>
                                    <Icon className="h-4 w-4 shrink-0" aria-hidden />
                                    <span className="flex-1">{label}</span>
                                    {count !== undefined && count > 0 && (
                                        <span
                                            className={cn(
                                                "rounded-full px-1.5 py-0.5 text-[11px] font-semibold tabular-nums",
                                                isActive ? "bg-primary-foreground/20 text-primary-foreground" : "bg-muted text-foreground",
                                            )}
                                        >
                                            {count}
                                        </span>
                                    )}
                                </>
                            )}
                        </NavLink>
                    )
                })}
            </nav>

            <div className="space-y-3 border-t p-3">
                <div className="rounded-lg border bg-background/60 p-2.5">
                    <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">Connections</p>
                    <ul className="space-y-1.5">
                        {integrations.map((item) => (
                            <li key={item.label}>
                                <Link
                                    to={item.href}
                                    onClick={onNavigate}
                                    className="flex items-center justify-between rounded px-1.5 py-1 text-xs transition-colors hover:bg-accent"
                                >
                                    <span className="flex items-center gap-2">
                                        <span
                                            className={cn(
                                                "h-2 w-2 rounded-full",
                                                item.ok ? "bg-success" : item.optional ? "bg-muted-foreground/40" : "bg-destructive",
                                            )}
                                            aria-hidden
                                        />
                                        <span className="font-medium text-foreground">{item.label}</span>
                                    </span>
                                    <span className="text-[11px] text-muted-foreground">
                                        {item.ok ? "Active" : item.optional ? "Off" : "Setup"}
                                    </span>
                                </Link>
                            </li>
                        ))}
                    </ul>
                </div>

                <div className="flex items-center gap-2.5 rounded-lg border bg-background/60 px-2.5 py-2">
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground">
                        {initials(me.name, me.email)}
                    </div>
                    <div className="min-w-0 flex-1">
                        <p className="truncate text-xs font-semibold text-foreground">{me.name || me.email || "Account"}</p>
                        <p className="truncate text-[11px] text-muted-foreground">{me.timezone}</p>
                    </div>
                    <Button variant="ghost" size="icon" className="h-8 w-8 shrink-0" onClick={onSignOut} aria-label="Sign out" title="Sign out">
                        <LogOut className="h-4 w-4" aria-hidden />
                    </Button>
                </div>
            </div>
        </div>
    )
}

/** Signed-in enterprise shell: left sidebar, utility header, mobile drawer, and setup guard. */
export default function AppLayout() {
    const location = useLocation()
    const qc = useQueryClient()
    const [mobileOpen, setMobileOpen] = useState(false)
    const me = useMe()
    const profile = useProfile(!!me.data)
    const todo = usePosts("todo")
    const ideas = useIdeas()

    if (me.isLoading || (me.data && profile.isLoading)) {
        return (
            <div className="flex min-h-screen bg-background">
                <div className="hidden w-64 border-r bg-card lg:block" />
                <div className="mx-auto w-full max-w-6xl p-6">
                    <PanelSkeleton rows={6} />
                </div>
            </div>
        )
    }
    if (!me.data) return <Navigate to={`/signin?next=${encodeURIComponent(location.pathname + location.search)}`} replace />
    const missing = missingSetup(me.data, profile.data)
    if (Object.values(missing).some(Boolean) && location.pathname !== "/settings") return <Navigate to="/welcome" replace />

    const signOut = async () => {
        await api.post("/auth/signout")
        qc.clear()
        window.location.assign("/signin")
    }

    const currentPage = NAV.find((n) => (n.to === "/" ? location.pathname === "/" : location.pathname.startsWith(n.to)))?.label ?? "Workspace"

    return (
        <div className="flex min-h-screen bg-background text-foreground">
            <aside className="sidebar sticky top-0 hidden h-screen w-64 shrink-0 border-r lg:block">
                <SidebarContent
                    me={me.data}
                    todoCount={todo.data?.length}
                    ideaCount={ideas.data?.length}
                    onSignOut={signOut}
                />
            </aside>

            {mobileOpen && (
                <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
                    <div className="fixed inset-0 bg-black/50 backdrop-blur-xs" onClick={() => setMobileOpen(false)} />
                    <div className="sidebar relative z-10 flex h-full w-72 flex-col border-r shadow-elevated">
                        <button
                            type="button"
                            aria-label="Close navigation"
                            onClick={() => setMobileOpen(false)}
                            className="absolute right-3 top-3.5 rounded-md p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground"
                        >
                            <X className="h-4 w-4" aria-hidden />
                        </button>
                        <SidebarContent
                            me={me.data}
                            todoCount={todo.data?.length}
                            ideaCount={ideas.data?.length}
                            onNavigate={() => setMobileOpen(false)}
                            onSignOut={signOut}
                        />
                    </div>
                </div>
            )}

            <div className="flex min-w-0 flex-1 flex-col">
                <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b bg-card/85 px-4 backdrop-blur-md sm:px-6">
                    <Button
                        variant="ghost"
                        size="icon"
                        className="lg:hidden"
                        onClick={() => setMobileOpen(true)}
                        aria-label="Open navigation"
                    >
                        <Menu className="h-5 w-5" aria-hidden />
                    </Button>
                    <div className="flex min-w-0 items-center gap-2 text-sm">
                        <Logo className="h-5 w-5 shrink-0 lg:hidden" />
                        <span className="font-semibold text-foreground lg:hidden">Quillwork</span>
                        <span className="text-muted-foreground/60 lg:hidden">/</span>
                        <span className="truncate font-medium text-muted-foreground">{currentPage}</span>
                    </div>
                    <div className="ml-auto flex items-center gap-2.5">
                        <Button asChild size="sm" variant="outline" className="hidden sm:inline-flex">
                            <Link to="/#new-idea">
                                <Plus className="h-3.5 w-3.5" aria-hidden /> New draft
                            </Link>
                        </Button>
                        <ThemeToggle />
                    </div>
                </header>

                <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
                    <Outlet />
                </main>
            </div>
        </div>
    )
}
