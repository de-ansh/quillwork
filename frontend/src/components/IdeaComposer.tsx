import { useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import Notice from "@/components/Notice"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/input"
import { api, errorMessage, type Post } from "@/lib/api"

/** Write a draft now, queue ideas for later slots, or ask Gemini for ideas. A link in an idea is read and drafted from. */
export default function IdeaComposer() {
    const qc = useQueryClient()
    const [idea, setIdea] = useState("")
    const [suggestions, setSuggestions] = useState<string[]>([])
    const [msg, setMsg] = useState<{ tone: "ok" | "error"; text: string } | null>(null)
    const refresh = () => ["posts", "ideas", "calendar"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }))
    const fail = (e: unknown) => setMsg({ tone: "error", text: errorMessage(e) })

    const draft = useMutation({
        mutationFn: async (text: string) => (await api.post<Post>("/ideas/draft", { idea: text })).data,
        onSuccess: (_, text) => { setMsg({ tone: "ok", text: "Draft written: it's in Needs you below." }); if (text === idea.trim()) setIdea(""); setSuggestions((s) => s.filter((x) => x !== text)); refresh() },
        onError: fail,
    })
    const queue = useMutation({
        mutationFn: async (text: string) => (await api.post<{ queued: number }>("/ideas", { text })).data,
        onSuccess: (r, text) => { setMsg({ tone: "ok", text: `Saved ${r.queued} idea${r.queued > 1 ? "s" : ""} for upcoming slots.` }); if (text === idea) setIdea(""); setSuggestions((s) => s.filter((x) => x !== text)); refresh() },
        onError: fail,
    })
    const suggest = useMutation({
        mutationFn: async () => (await api.post<{ ideas: string[] }>("/ideas/suggest")).data.ideas,
        onSuccess: (ideas) => { setSuggestions(ideas); setMsg(null) },
        onError: fail,
    })
    const busy = draft.isPending || queue.isPending || suggest.isPending

    return (
        <div className="space-y-3 p-4 pt-2">
            <Textarea aria-label="New idea" rows={2} value={idea} onChange={(e) => setIdea(e.target.value)}
                placeholder="A moment, lesson, opinion, or a link to write about. Save for later takes one idea per line." />
            <div className="flex flex-wrap gap-2">
                <Button disabled={busy || !idea.trim()} onClick={() => draft.mutate(idea.trim())}>{draft.isPending ? "Writing…" : "Write draft"}</Button>
                <Button variant="outline" disabled={busy || !idea.trim()} onClick={() => queue.mutate(idea)}>Save for later</Button>
                <Button variant="outline" disabled={busy} onClick={() => suggest.mutate()}>{suggest.isPending ? "Thinking…" : "Suggest ideas"}</Button>
            </div>
            {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
            {suggestions.length > 0 && (
                <ul className="divide-y rounded-md border" aria-label="Suggested ideas">
                    {suggestions.map((s) => (
                        <li key={s} className="flex flex-wrap items-center gap-2 p-3 text-sm">
                            <span className="min-w-[12rem] flex-1">{s}</span>
                            <Button size="sm" disabled={busy} onClick={() => draft.mutate(s)}>Write draft</Button>
                            <Button size="sm" variant="outline" disabled={busy} onClick={() => queue.mutate(s)}>Save</Button>
                        </li>
                    ))}
                </ul>
            )}
        </div>
    )
}
