import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Trash2 } from "lucide-react"
import Notice from "@/components/Notice"
import PageHeader from "@/components/PageHeader"
import Panel, { PanelMessage, PanelSkeleton } from "@/components/Panel"
import GeminiKeyForm from "@/components/setup/GeminiKeyForm"
import LinkedInConnect from "@/components/setup/LinkedInConnect"
import ProfileForm from "@/components/setup/ProfileForm"
import ScheduleForm from "@/components/setup/ScheduleForm"
import SlackForm from "@/components/setup/SlackForm"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { api, errorMessage, signInUrl } from "@/lib/api"
import { useMe, useProfile, useUpdateAccount } from "@/lib/queries"

function LearnedFeedback() {
    const qc = useQueryClient()
    const { data, isLoading } = useQuery({
        queryKey: ["feedback"],
        queryFn: async () => (await api.get<{ id: number; text: string }[]>("/feedback")).data,
    })
    const forget = useMutation({
        mutationFn: (id: number) => api.delete(`/feedback/${id}`),
        onSuccess: () => qc.invalidateQueries({ queryKey: ["feedback"] }),
    })
    if (isLoading) return <PanelSkeleton rows={2} />
    if (!data?.length) return <PanelMessage>No feedback yet. Notes you give on Regenerate are remembered here.</PanelMessage>
    return (
        <ul className="divide-y">
            {data.map((f) => (
                <li key={f.id} className="flex items-center gap-3 px-5 py-3 text-sm">
                    <span className="flex-1 text-foreground">{f.text}</span>
                    <Button
                        size="sm"
                        variant="ghost"
                        disabled={forget.isPending}
                        onClick={() => forget.mutate(f.id)}
                        className="text-muted-foreground hover:text-destructive"
                    >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden /> Forget
                    </Button>
                </li>
            ))}
        </ul>
    )
}

function DangerZone() {
    const [open, setOpen] = useState(false)
    const [error, setError] = useState("")
    const everywhere = useMutation({
        mutationFn: () => api.post("/auth/signout-everywhere"),
        onSuccess: () => window.location.assign("/signin"),
    })
    const del = useMutation({
        mutationFn: () => api.delete("/account"),
        onSuccess: () => window.location.assign("/signin"),
        onError: (e) => setError(errorMessage(e)),
    })
    return (
        <div className="flex flex-wrap items-center justify-between gap-3 p-5">
            <p className="text-xs text-muted-foreground">
                Revoke all active browser sessions or permanently delete your account and encrypted tokens.
            </p>
            <div className="flex flex-wrap gap-2">
                <Button variant="outline" disabled={everywhere.isPending} onClick={() => everywhere.mutate()}>
                    Sign out everywhere
                </Button>
                <Button variant="destructive" onClick={() => setOpen(true)}>
                    Delete account
                </Button>
            </div>
            <Dialog open={open} onOpenChange={setOpen}>
                <DialogContent>
                    <DialogHeader>
                        <DialogTitle>Delete your Quillwork account?</DialogTitle>
                        <DialogDescription>
                            This permanently deletes your posts, drafts, ideas, profile, learned feedback, LinkedIn connection, Slack settings, and Gemini key.
                            Posts already on LinkedIn stay there. This can't be undone.
                        </DialogDescription>
                    </DialogHeader>
                    {error && <Notice tone="error">{error}</Notice>}
                    <DialogFooter>
                        <Button variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
                        <Button variant="destructive" disabled={del.isPending} onClick={() => del.mutate()}>
                            {del.isPending ? "Deleting…" : "Delete everything"}
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>
        </div>
    )
}

function EmailAlerts() {
    const { data: me } = useMe()
    const update = useUpdateAccount()
    if (!me) return null
    const note = !me.email_alerts_available ? "Email isn't set up on this server yet."
        : !me.email ? "Your account has no email address: sign in with Google once to add one." : null
    return (
        <label className="mx-4 mt-2 flex items-start gap-3 rounded-lg border bg-muted/25 p-3 text-sm">
            <input type="checkbox" checked={me.email_alerts} disabled={update.isPending || !!note}
                onChange={(e) => update.mutate({ email_alerts: e.target.checked })} className="mt-0.5 h-4 w-4 rounded border-input accent-primary" />
            <span className="space-y-0.5">
                <span className="block font-medium text-foreground">Email alerts</span>
                <span className="block text-xs text-muted-foreground">
                    {note ?? `To ${me.email}: a draft is ready to approve, a post failed to publish, or LinkedIn needs reconnecting.`}
                </span>
            </span>
        </label>
    )
}

export default function Settings() {
    const { data: me } = useMe()
    const { data: profile } = useProfile()
    if (!me) return null

    const sections = [
        { id: "linkedin", label: "LinkedIn" },
        { id: "gemini", label: "Gemini API key" },
        { id: "slack", label: "Slack integration" },
        { id: "profile", label: "Editorial profile" },
        { id: "schedule", label: "Schedule" },
        { id: "learned", label: "Learned feedback" },
        { id: "account", label: "Account & security" },
    ]

    return (
        <div className="space-y-6">
            <PageHeader
                eyebrow="Workspace Configuration"
                title="Settings"
                description="Manage integrations, encrypted API credentials, editorial voice instructions, and publishing cadence."
            />

            <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
                <nav aria-label="Settings sections" className="hidden space-y-1 lg:sticky lg:top-20 lg:col-span-3 lg:block">
                    {sections.map((s) => (
                        <a
                            key={s.id}
                            href={`#${s.id}`}
                            className="block rounded-lg px-3 py-2 text-sm font-medium text-muted-foreground transition-colors hover:bg-card hover:text-foreground"
                        >
                            {s.label}
                        </a>
                    ))}
                </nav>

                <div className="space-y-5 lg:col-span-9">
                    <Panel
                        id="linkedin"
                        title="LinkedIn"
                        description="OAuth connection used for publishing approved posts."
                        badge={<Badge variant={me.linkedin_connected ? "secondary" : "destructive"}>{me.linkedin_connected ? "Connected" : "Required"}</Badge>}
                    >
                        <div className="p-5"><LinkedInConnect me={me} next="/settings" /></div>
                    </Panel>

                    <Panel
                        id="gemini"
                        title="Gemini API key"
                        description="Stored Fernet-encrypted at rest with your workspace encryption key."
                        badge={<Badge variant={me.has_gemini_key ? "secondary" : "destructive"}>{me.has_gemini_key ? "Encrypted" : "Required"}</Badge>}
                    >
                        <div className="p-5"><GeminiKeyForm me={me} /></div>
                    </Panel>

                    <Panel
                        id="slack"
                        title="Slack integration"
                        description="Optional DM workflow for approvals, thread rewrites, and idea capture."
                        badge={<Badge variant={me.slack_connected ? "secondary" : "outline"}>{me.slack_connected ? "Active" : "Optional"}</Badge>}
                    >
                        <div className="p-5"><SlackForm me={me} /></div>
                    </Panel>

                    <Panel
                        id="profile"
                        title="Editorial profile"
                        description="Context, voice, formatting rules, and topics that shape every generated draft."
                    >
                        <div className="p-5">{profile ? <ProfileForm profile={profile} /> : <PanelSkeleton rows={4} />}</div>
                    </Panel>

                    <Panel
                        id="schedule"
                        title="Publishing schedule"
                        description="Local wall-clock days, times, and draft lead window."
                    >
                        <div className="p-5">{profile ? <ScheduleForm me={me} profile={profile} /> : <PanelSkeleton rows={3} />}</div>
                    </Panel>

                    <Panel
                        id="learned"
                        title="Learned from you"
                        description="Feedback you gave on Regenerate. The newest 5 preferences shape every future draft."
                    >
                        <LearnedFeedback />
                    </Panel>

                    <Panel
                        id="account"
                        title="Account & security"
                        description={`${me.email ?? "No email on file"} · Google ${me.google_connected ? "connected" : "not connected"}`}
                        action={
                            !me.google_connected && (
                                <Button asChild size="sm" variant="outline">
                                    <a href={signInUrl("google", "/settings")}>Connect Google</a>
                                </Button>
                            )
                        }
                    >
                        <EmailAlerts />
                        <DangerZone />
                    </Panel>
                </div>
            </div>
        </div>
    )
}
