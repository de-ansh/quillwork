import { Navigate, useNavigate } from "react-router-dom"
import { Check } from "lucide-react"
import Panel, { PanelSkeleton } from "@/components/Panel"
import GeminiKeyForm from "@/components/setup/GeminiKeyForm"
import LinkedInConnect from "@/components/setup/LinkedInConnect"
import ProfileForm from "@/components/setup/ProfileForm"
import ScheduleForm from "@/components/setup/ScheduleForm"
import { missingSetup, useMe, useProfile } from "@/lib/queries"
import { cn } from "@/lib/utils"

const STEPS = [
    { key: "linkedin", title: "Connect LinkedIn" },
    { key: "gemini", title: "Add your Gemini key" },
    { key: "profile", title: "Tell Quillwork about you" },
    { key: "schedule", title: "Pick your schedule" },
] as const

/** Onboarding: one step at a time, in order, until Quillwork has everything it needs to draft and post. */
export default function Welcome() {
    const navigate = useNavigate()
    const { data: me } = useMe()
    const { data: profile, refetch } = useProfile()
    if (!me) return null
    if (!profile) return <main className="mx-auto max-w-2xl p-4"><PanelSkeleton rows={6} /></main>
    const missing = missingSetup(me, profile)
    const current = STEPS.find((s) => missing[s.key])
    if (!current) return <Navigate to="/" replace />
    const after = () => { refetch(); if (current.key === "schedule") navigate("/") }
    return (
        <main className="mx-auto max-w-2xl space-y-6 p-4 py-10">
            <header className="space-y-1">
                <h1 className="text-2xl font-semibold tracking-tight">Welcome{me.name ? `, ${me.name.split(" ")[0]}` : ""}</h1>
                <p className="text-sm text-muted-foreground">Four steps and Quillwork can write your first draft.</p>
            </header>
            <ol className="grid grid-cols-2 gap-2 sm:grid-cols-4" aria-label="Setup steps">
                {STEPS.map((s, i) => {
                    const done = !missing[s.key]
                    return (
                        <li key={s.key} aria-current={s.key === current.key ? "step" : undefined}
                            className={cn("flex items-center gap-2 rounded-md border px-3 py-2 text-xs", s.key === current.key && "border-gold", done && "text-muted-foreground")}>
                            <span className={cn("flex h-5 w-5 shrink-0 items-center justify-center rounded-full border text-[11px]", done && "border-success bg-success text-white")}>
                                {done ? <Check className="h-3 w-3" aria-label="done" /> : i + 1}
                            </span>
                            {s.title}
                        </li>
                    )
                })}
            </ol>
            <Panel id="step" title={current.title}>
                <div className="p-4">
                    {current.key === "linkedin" && <LinkedInConnect me={me} next="/welcome" />}
                    {current.key === "gemini" && <GeminiKeyForm me={me} onSaved={after} />}
                    {current.key === "profile" && <ProfileForm profile={profile} onSaved={after} submitLabel="Save and continue" />}
                    {current.key === "schedule" && <ScheduleForm me={me} profile={profile} onSaved={after} submitLabel="Finish setup" />}
                </div>
            </Panel>
        </main>
    )
}
