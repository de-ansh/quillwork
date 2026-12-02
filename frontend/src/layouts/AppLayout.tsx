import { NavLink, Navigate, Outlet, useLocation } from "react-router-dom"
import { useQueryClient } from "@tanstack/react-query"
import Logo from "@/components/Logo"
import { PanelSkeleton } from "@/components/Panel"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import { missingSetup, useMe, useProfile } from "@/lib/queries"
import { cn } from "@/lib/utils"

const NAV = [{ to: "/", label: "Posts" }, { to: "/ideas", label: "Ideas" }, { to: "/calendar", label: "Calendar" }, { to: "/settings", label: "Settings" }]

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
            <header className="flex flex-wrap items-center gap-x-3 gap-y-2 py-4">
                <Logo className="h-8 w-8 shrink-0" />
                <b className="text-lg tracking-tight">Quillwork</b>
                {/* phones: logo and Sign out on top, the links on their own row; wider screens: one row */}
                <nav className="order-last -mx-1 flex w-full gap-1 overflow-x-auto sm:order-none sm:ml-auto sm:w-auto" aria-label="Main">
                    {NAV.map((n) => (
                        <NavLink key={n.to} to={n.to} end
                            className={({ isActive }) => cn("shrink-0 rounded-md px-3 py-1.5 text-sm text-muted-foreground hover:text-foreground", isActive && "bg-card text-foreground border")}>
                            {n.label}
                        </NavLink>
                    ))}
                </nav>
                <Button variant="ghost" size="sm" className="ml-auto shrink-0 sm:ml-0" onClick={signOut}>Sign out</Button>
            </header>
            <Outlet />
        </div>
    )
}
