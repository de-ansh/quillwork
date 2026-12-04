import { useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { BookmarkPlus, CalendarClock, PenLine, Sparkles } from "lucide-react"
import Notice from "@/components/Notice"
import { Button } from "@/components/ui/button"
import { Input, Textarea } from "@/components/ui/input"
import { api, errorMessage, type Post } from "@/lib/api"

/** Write a draft now (default next slot or custom date/time), queue ideas, or ask Gemini for ideas. */
export default function IdeaComposer() {
    const qc = useQueryClient()
    const [idea, setIdea] = useState("")
    const [customSlot, setCustomSlot] = useState("")
    const [pickDate, setPickDate] = useState(false)
    const [suggestions, setSuggestions] = useState<string[]>([])
    const [msg, setMsg] = useState<{ tone: "ok" | "error"; text: string } | null>(null)
    const refresh = () => ["posts", "ideas", "calendar"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }))
    const fail = (e: unknown) => setMsg({ tone: "error", text: errorMessage(e) })

    const draft = useMutation({
        mutationFn: async (text: string) =>
            (await api.post<Post>("/ideas/draft", { idea: text, ...(customSlot ? { local_slot: customSlot } : {}) })).data,
        onSuccess: (_, text) => {
            setMsg({
                tone: "ok",
                text: customSlot
                    ? "Draft written and scheduled for your chosen date & time."
                    : "Draft written and added to your Review queue.",
            })
            if (text === idea.trim()) setIdea("")
            setCustomSlot("")
            setPickDate(false)
            setSuggestions((s) => s.filter((x) => x !== text))
            refresh()
        },
        onError: fail,
    })
    const queue = useMutation({
        mutationFn: async (text: string) => (await api.post<{ queued: number }>("/ideas", { text })).data,
        onSuccess: (r, text) => {
            setMsg({ tone: "ok", text: `Saved ${r.queued} idea${r.queued > 1 ? "s" : ""} for upcoming slots.` })
            if (text === idea) setIdea("")
            setSuggestions((s) => s.filter((x) => x !== text))
            refresh()
        },
        onError: fail,
    })
    const suggest = useMutation({
        mutationFn: async () => (await api.post<{ ideas: string[] }>("/ideas/suggest")).data.ideas,
        onSuccess: (ideas) => {
            setSuggestions(ideas)
            setMsg(null)
        },
        onError: fail,
    })
    const busy = draft.isPending || queue.isPending || suggest.isPending

    return (
        <div className="space-y-3.5 p-5">
            <Textarea
                aria-label="New idea"
                rows={3}
                value={idea}
                onChange={(e) => setIdea(e.target.value)}
                placeholder="Share a moment, lesson, opinion, or URL to draft from. Save for later accepts one idea per line."
                className="bg-background"
            />
            {pickDate && <div className="flex flex-wrap items-center gap-2">
                <label htmlFor="composer-slot" className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                    <CalendarClock className="h-3.5 w-3.5" aria-hidden />
                    <span>Schedule override:</span>
                </label>
                <Input
                    id="composer-slot"
                    type="datetime-local"
                    value={customSlot}
                    onChange={(e) => setCustomSlot(e.target.value)}
                    aria-label="Optional custom date and time"
                    className="h-9 w-auto bg-background text-xs"
                />
                <Button type="button" size="sm" variant="ghost" onClick={() => { setCustomSlot(""); setPickDate(false) }}>
                    Use next free slot
                </Button>
            </div>}
            <div className="flex flex-wrap items-center gap-2">
                <Button disabled={busy || !idea.trim()} onClick={() => draft.mutate(idea.trim())}>
                    <PenLine className="h-3.5 w-3.5" aria-hidden />
                    {draft.isPending ? "Writing…" : customSlot ? "Write & schedule" : "Write draft"}
                </Button>
                <Button variant="outline" disabled={busy || !idea.trim()} onClick={() => queue.mutate(idea)}>
                    <BookmarkPlus className="h-3.5 w-3.5" aria-hidden />
                    Save for later
                </Button>
                {!pickDate && (
                    <Button type="button" variant="ghost" onClick={() => setPickDate(true)}>
                        <CalendarClock className="h-3.5 w-3.5" aria-hidden />
                        Pick a date
                    </Button>
                )}
                <Button variant="outline" disabled={busy} onClick={() => suggest.mutate()}>
                    <Sparkles className="h-3.5 w-3.5 text-gold" aria-hidden />
                    {suggest.isPending ? "Thinking…" : "Suggest ideas"}
                </Button>
            </div>
            {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
            {suggestions.length > 0 && (
                <div className="space-y-2 pt-1">
                    <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Suggested angles</p>
                    <ul className="divide-y rounded-lg border bg-background" aria-label="Suggested ideas">
                        {suggestions.map((s) => (
                            <li key={s} className="flex flex-wrap items-center gap-2.5 p-3 text-sm transition-colors hover:bg-muted/30">
                                <span className="min-w-[12rem] flex-1 leading-snug">{s}</span>
                                <div className="flex items-center gap-1.5">
                                    <Button size="sm" disabled={busy} onClick={() => draft.mutate(s)}>
                                        Write draft
                                    </Button>
                                    <Button size="sm" variant="outline" disabled={busy} onClick={() => queue.mutate(s)}>
                                        Save
                                    </Button>
                                </div>
                            </li>
                        ))}
                    </ul>
                </div>
            )}
        </div>
    )
}
