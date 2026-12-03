import { Navigate, useNavigate } from "react-router-dom"
import { useQueryClient } from "@tanstack/react-query"
import { Check, LogOut } from "lucide-react"
import Logo from "@/components/Logo"
import Panel, { PanelSkeleton } from "@/components/Panel"
import ThemeToggle from "@/components/ThemeToggle"
import GeminiKeyForm from "@/components/setup/GeminiKeyForm"
import LinkedInConnect from "@/components/setup/LinkedInConnect"
import ProfileForm from "@/components/setup/ProfileForm"
import ScheduleForm from "@/components/setup/ScheduleForm"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import { missingSetup, useMe, useProfile } from "@/lib/queries"
import { cn } from "@/lib/utils"

const STEPS = [
    { key: "linkedin", title: "Connect LinkedIn", desc: "Authorize posting to your LinkedIn profile." },
    { key: "gemini", title: "Add Gemini key", desc: "Connect your encrypted Google Gemini API key." },
    { key: "profile", title: "Voice & topics", desc: "Teach Quillwork your tone, audience, and topics." },
    { key: "schedule", title: "Publishing schedule", desc: "Pick your local timezone, days, and post times." },
] as const

/** Onboarding: guided 4-step workspace setup before entering the studio. */
export default function Welcome() {
    const navigate = useNavigate()
    const qc = useQueryClient()
    const { data: me } = useMe()
    const { data: profile, refetch } = useProfile()
    if (!me) return null
    if (!profile) {
        return (
            <main className="mx-auto max-w-3xl p-6">
                <PanelSkeleton rows={6} />
            </main>
        )
    }

    const missing = missingSetup(me, profile)
    const current = STEPS.find((s) => missing[s.key])
    if (!current) return <Navigate to="/" replace />

    const completedCount = STEPS.filter((s) => !missing[s.key]).length
    const progressPct = Math.round((completedCount / STEPS.length) * 100)
    const after = () => {
        refetch()
        if (current.key === "schedule") navigate("/")
    }
    const signOut = async () => {
        await api.post("/auth/signout")
        qc.clear()
        window.location.assign("/signin")
    }

    return (
        <div className="min-h-screen bg-background">
            <header className="border-b bg-card/85 backdrop-blur-md">
                <div className="mx-auto flex h-14 max-w-4xl items-center justify-between px-4 sm:px-6">
                    <div className="flex items-center gap-2.5">
                        <Logo className="h-7 w-7" />
                        <span className="text-sm font-semibold tracking-tight">Quillwork</span>
                        <span className="rounded bg-gold/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-gold">
                            Setup
                        </span>
                    </div>
                    <div className="flex items-center gap-2">
                        <ThemeToggle />
                        <Button variant="ghost" size="sm" onClick={signOut}>
                            <LogOut className="h-3.5 w-3.5" aria-hidden /> Sign out
                        </Button>
                    </div>
                </div>
            </header>

            <main className="mx-auto max-w-3xl space-y-6 px-4 py-8 sm:px-6 sm:py-12">
                <div className="space-y-3">
                    <div className="flex flex-wrap items-end justify-between gap-2">
                        <div>
                            <p className="text-[11px] font-semibold uppercase tracking-wider text-gold">Workspace Onboarding</p>
                            <h1 className="text-2xl font-semibold tracking-tight">
                                Welcome{me.name ? `, ${me.name.split(" ")[0]}` : ""}
                            </h1>
                            <p className="text-sm text-muted-foreground">Complete these four steps to start automated drafting.</p>
                        </div>
                        <span className="text-xs font-medium tabular-nums text-muted-foreground">
                            {completedCount} of {STEPS.length} complete
                        </span>
                    </div>
                    <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                        <div className="h-full rounded-full bg-gold transition-all duration-300" style={{ width: `${progressPct}%` }} />
                    </div>
                </div>

                <ol className="grid grid-cols-2 gap-2.5 sm:grid-cols-4" aria-label="Setup steps">
                    {STEPS.map((s, i) => {
                        const done = !missing[s.key]
                        const active = s.key === current.key
                        return (
                            <li
                                key={s.key}
                                aria-current={active ? "step" : undefined}
                                className={cn(
                                    "flex items-center gap-2.5 rounded-xl border bg-card px-3 py-2.5 text-xs transition-colors",
                                    active && "border-gold ring-1 ring-gold/30",
                                    done && "text-muted-foreground",
                                )}
                            >
                                <span
                                    className={cn(
                                        "flex h-5 w-5 shrink-0 items-center justify-center rounded-full border text-[11px] font-semibold",
                                        done && "border-success bg-success text-white",
                                        active && !done && "border-gold bg-gold/15 text-gold",
                                    )}
                                >
                                    {done ? <Check className="h-3 w-3" aria-label="done" /> : i + 1}
                                </span>
                                <span className={cn("font-medium", active && "text-foreground")}>{s.title}</span>
                            </li>
                        )
                    })}
                </ol>

                <Panel id="step" title={current.title} description={current.desc}>
                    <div className="p-5">
                        {current.key === "linkedin" && <LinkedInConnect me={me} next="/welcome" />}
                        {current.key === "gemini" && <GeminiKeyForm me={me} onSaved={after} />}
                        {current.key === "profile" && <ProfileForm profile={profile} onSaved={after} submitLabel="Save and continue" />}
                        {current.key === "schedule" && <ScheduleForm me={me} profile={profile} onSaved={after} submitLabel="Finish setup" />}
                    </div>
                </Panel>
            </main>
        </div>
    )
}
