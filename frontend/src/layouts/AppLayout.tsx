import { NavLink, Navigate, Outlet, useLocation } from "react-router-dom"
import { useQueryClient } from "@tanstack/react-query"
import Logo from "@/components/Logo"
import { PanelSkeleton } from "@/components/Panel"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import { missingSetup, useMe, useProfile } from "@/lib/queries"
import { cn } from "@/lib/utils"

const NAV = [{ to: "/", label: "Posts" }, { to: "/settings", label: "Settings" }]

/** Signed-in pages: sends signed-out visitors to sign-in and unfinished accounts to onboarding. */
export default function AppLayout() {
    const location = useLocation()
    const qc = useQueryClient()
    const me = useMe()
    const profile = useProfile(!!me.data)
    if (me.isLoading || (me.data && profile.isLoading)) return <div className="mx-auto max-w-4xl p-4"><PanelSkeleton rows={6} /></div>
    if (!me.data) return <Navigate to={`/signin?next=${encodeURIComponent(location.pathname + location.search)}`} replace />
    const missing = missingSetup(me.data, profile.data)
    if (Object.values(missing).some(Boolean) && location.pathname !== "/settings") return <Navigate to="/welcome" replace />
    const signOut = async () => { await api.post("/auth/signout"); qc.clear(); window.location.assign("/signin") }
    return (
        <div className="mx-auto max-w-4xl px-4 pb-16">
            <header className="flex items-center gap-3 py-4">
                <Logo />
                <b className="hidden text-lg tracking-tight sm:block">Quillwork</b>
                <nav className="ml-auto flex items-center gap-1" aria-label="Main">
                    {NAV.map((n) => (
                        <NavLink key={n.to} to={n.to} end
                            className={({ isActive }) => cn("rounded-md px-3 py-1.5 text-sm text-muted-foreground hover:text-foreground", isActive && "bg-card text-foreground border")}>
                            {n.label}
                        </NavLink>
                    ))}
                    <Button variant="ghost" size="sm" onClick={signOut}>Sign out</Button>
                </nav>
            </header>
            <Outlet />
        </div>
    )
}
