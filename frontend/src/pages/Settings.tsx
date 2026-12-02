import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import PageHeader from "@/components/PageHeader"
import Panel, { PanelMessage, PanelSkeleton } from "@/components/Panel"
import Notice from "@/components/Notice"
import GeminiKeyForm from "@/components/setup/GeminiKeyForm"
import LinkedInConnect from "@/components/setup/LinkedInConnect"
import ProfileForm from "@/components/setup/ProfileForm"
import ScheduleForm from "@/components/setup/ScheduleForm"
import SlackForm from "@/components/setup/SlackForm"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { api, errorMessage, signInUrl } from "@/lib/api"
import { useMe, useProfile } from "@/lib/queries"

function LearnedFeedback() {
    const qc = useQueryClient()
    const { data, isLoading } = useQuery({ queryKey: ["feedback"], queryFn: async () => (await api.get<{ id: number; text: string }[]>("/feedback")).data })
    const forget = useMutation({ mutationFn: (id: number) => api.delete(`/feedback/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["feedback"] }) })
    if (isLoading) return <PanelSkeleton rows={2} />
    if (!data?.length) return <PanelMessage>No feedback yet. What you write when you regenerate a draft is remembered here.</PanelMessage>
    return (
        <ul className="divide-y px-4 pb-2">
            {data.map((f) => (
                <li key={f.id} className="flex items-center gap-3 py-2 text-sm">
                    <span className="flex-1">{f.text}</span>
                    <Button size="sm" variant="ghost" disabled={forget.isPending} onClick={() => forget.mutate(f.id)}>Forget</Button>
                </li>
            ))}
        </ul>
    )
}

function DangerZone() {
    const [open, setOpen] = useState(false)
    const [error, setError] = useState("")
    const everywhere = useMutation({ mutationFn: () => api.post("/auth/signout-everywhere"), onSuccess: () => window.location.assign("/signin") })
    const del = useMutation({
        mutationFn: () => api.delete("/account"),
        onSuccess: () => window.location.assign("/signin"),
        onError: (e) => setError(errorMessage(e)),
    })
    return (
        <div className="flex flex-wrap gap-2 p-4 pt-2">
            <Button variant="outline" disabled={everywhere.isPending} onClick={() => everywhere.mutate()}>Sign out everywhere</Button>
            <Button variant="destructive" onClick={() => setOpen(true)}>Delete account</Button>
            <Dialog open={open} onOpenChange={setOpen}>
                <DialogContent>
                    <DialogHeader>
                        <DialogTitle>Delete your Quillwork account?</DialogTitle>
                        <DialogDescription>
                            This permanently deletes your posts, drafts, ideas, profile, learned feedback, LinkedIn connection and Gemini key.
                            Posts already on LinkedIn stay there. This can't be undone.
                        </DialogDescription>
                    </DialogHeader>
                    {error && <Notice tone="error">{error}</Notice>}
                    <DialogFooter>
                        <Button variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
                        <Button variant="destructive" disabled={del.isPending} onClick={() => del.mutate()}>{del.isPending ? "Deleting…" : "Delete everything"}</Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>
        </div>
    )
}

export default function Settings() {
    const { data: me } = useMe()
    const { data: profile } = useProfile()
    if (!me) return null
    return (
        <div className="space-y-4">
            <PageHeader title="Settings" description="What Quillwork knows about you, when it posts, and your account." />
            <Panel id="linkedin" title="LinkedIn"><div className="p-4 pt-2"><LinkedInConnect me={me} next="/settings" /></div></Panel>
            <Panel id="gemini" title="Gemini API key"><div className="p-4 pt-2"><GeminiKeyForm me={me} /></div></Panel>
            <Panel id="slack" title="Slack"><div className="p-4 pt-2"><SlackForm me={me} /></div></Panel>
            <Panel id="profile" title="Your profile" description="What the AI knows about you. The more specific, the better the drafts.">
                <div className="p-4 pt-2">{profile ? <ProfileForm profile={profile} /> : <PanelSkeleton rows={4} />}</div>
            </Panel>
            <Panel id="schedule" title="Schedule">
                <div className="p-4 pt-2">{profile ? <ScheduleForm me={me} profile={profile} /> : <PanelSkeleton rows={3} />}</div>
            </Panel>
            <Panel id="learned" title="Learned from you" description="Feedback you gave on Regenerate. The newest 5 shape every draft."><LearnedFeedback /></Panel>
            <Panel id="account" title="Account" description={`${me.email ?? "No email on file"} · Google ${me.google_connected ? "connected" : "not connected"}`}
                action={!me.google_connected && <Button asChild size="sm" variant="outline"><a href={signInUrl("google", "/settings")}>Connect Google</a></Button>}>
                <DangerZone />
            </Panel>
        </div>
    )
}
