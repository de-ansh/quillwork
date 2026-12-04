import { useState } from "react"
import { CalendarClock, Eye, ExternalLink, ImagePlus, MessageSquare, PenLine, RefreshCw, Send, Share2, Sparkles, ThumbsUp, Trash2 } from "lucide-react"
import ConfirmButton from "@/components/ConfirmButton"
import Notice from "@/components/Notice"
import StatusChip from "@/components/StatusChip"
import { Button } from "@/components/ui/button"
import { Input, Textarea } from "@/components/ui/input"
import { errorMessage, formatSlot, PLACEHOLDER, toLocalInputValue, type Post, type PostAction } from "@/lib/api"
import { usePostAction } from "@/lib/queries"
import { cn } from "@/lib/utils"

const MAX = 3000

function authorInitials(name: string): string {
    const parts = name.trim().split(/\s+/)
    return parts.length > 1 ? (parts[0][0] + parts[1][0]).toUpperCase() : name.slice(0, 2).toUpperCase() || "LI"
}

/** One post card. Keyed by id and text by parent so server regeneration resets local edits cleanly. */
export default function PostCard({ post, timeZone, authorName = "Your Profile" }: { post: Post; timeZone: string; authorName?: string }) {
    const [text, setText] = useState(post.text ?? "")
    const [feedback, setFeedback] = useState("")
    const [xText, setXText] = useState(post.x_text ?? "")
    const [mode, setMode] = useState<"edit" | "preview">("edit")
    const [rescheduling, setRescheduling] = useState(false)
    const [scheduleInput, setScheduleInput] = useState(() => toLocalInputValue(post.slot, timeZone))
    const [msg, setMsg] = useState<{ tone: "ok" | "error"; text: string } | null>(null)
    const action = usePostAction(post.id)
    const editable = ["draft", "approved", "failed"].includes(post.status)
    const canReschedule = post.status !== "published"
    const placeholder = text.match(PLACEHOLDER)?.[0]
    const tooLong = text.length > MAX
    const busy = action.isPending ? action.variables?.action : undefined

    const run = (a: PostAction, extra: { feedback?: string; x_text?: string; local_slot?: string } = {}) => {
        setMsg(null)
        action.mutate(
            { action: a, ...(editable && a !== "reschedule" ? { text } : {}), ...extra },
            {
                onSuccess: (r) => {
                    setMsg({ tone: r.post.status === "failed" ? "error" : "ok", text: r.message })
                    if (a === "regenerate") setFeedback("")
                    if (a === "x") setXText(r.post.x_text ?? "")
                    if (a === "reschedule") setRescheduling(false)
                },
                onError: (e) => setMsg({ tone: "error", text: errorMessage(e) }),
            },
        )
    }

    return (
        <article id={`post-${post.id}`} className="scroll-mt-20 overflow-hidden rounded-xl border bg-card shadow-subtle transition-shadow hover:shadow-sm">
            <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border/60 bg-muted/25 px-5 py-3">
                <div className="flex min-w-0 flex-wrap items-center gap-2.5">
                    <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-foreground">
                        <CalendarClock className="h-4 w-4 text-muted-foreground" aria-hidden />
                        {formatSlot(post.slot, timeZone)}
                    </span>
                    <StatusChip status={post.status} />
                    {(post.idea || post.topic) && (
                        <span className="max-w-md truncate rounded-md border bg-background px-2 py-0.5 text-xs text-muted-foreground">
                            {post.idea ? `Idea: ${post.idea}` : `Topic: ${post.topic}`}
                        </span>
                    )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                    {canReschedule && (
                        <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() => {
                                setScheduleInput(toLocalInputValue(post.slot, timeZone))
                                setRescheduling((v) => !v)
                            }}
                        >
                            <CalendarClock className="h-3.5 w-3.5" aria-hidden />
                            {rescheduling ? "Close" : "Change date"}
                        </Button>
                    )}
                    {editable && (
                        <div role="group" aria-label="Post view mode" className="inline-flex rounded-lg border bg-background p-0.5">
                            <button
                                type="button"
                                onClick={() => setMode("edit")}
                                aria-pressed={mode === "edit"}
                                className={cn(
                                    "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                                    mode === "edit" ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
                                )}
                            >
                                <PenLine className="h-3 w-3" aria-hidden /> Edit
                            </button>
                            <button
                                type="button"
                                onClick={() => setMode("preview")}
                                aria-pressed={mode === "preview"}
                                className={cn(
                                    "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                                    mode === "preview" ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
                                )}
                            >
                                <Eye className="h-3 w-3" aria-hidden /> LinkedIn preview
                            </button>
                        </div>
                    )}
                </div>
            </header>

            <div className="space-y-4 p-5">
                {rescheduling && canReschedule && (
                    <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-muted/30 p-3">
                        <label htmlFor={`slot-${post.id}`} className="text-xs font-medium text-foreground">
                            Schedule date & time ({timeZone})
                        </label>
                        <Input
                            id={`slot-${post.id}`}
                            type="datetime-local"
                            value={scheduleInput}
                            onChange={(e) => setScheduleInput(e.target.value)}
                            className="h-9 w-auto bg-background text-xs"
                        />
                        <Button
                            type="button"
                            size="sm"
                            disabled={!!busy || !scheduleInput}
                            onClick={() => run("reschedule", { local_slot: scheduleInput })}
                        >
                            {busy === "reschedule" ? "Saving…" : "Save schedule"}
                        </Button>
                    </div>
                )}
                {post.error && <Notice tone="error">{post.error}</Notice>}

                {editable && mode === "edit" ? (
                    <div className="space-y-1.5">
                        <Textarea
                            aria-label="Post text"
                            rows={Math.min(16, Math.max(6, text.split("\n").length + 1))}
                            value={text}
                            onChange={(e) => setText(e.target.value)}
                            className="resize-y bg-background text-sm leading-relaxed"
                        />
                        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                            {placeholder ? (
                                <span className="font-medium text-gold">Fill in {placeholder} before approving or posting.</span>
                            ) : (
                                <span className="text-muted-foreground">Plain text · LinkedIn-safe formatting</span>
                            )}
                            <span className={cn("tabular-nums text-muted-foreground", tooLong && "font-semibold text-destructive")}>
                                {text.length} / {MAX}
                            </span>
                        </div>
                    </div>
                ) : (
                    <div className="rounded-xl border bg-background p-4">
                        <div className="mb-3 flex items-center gap-3">
                            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground">
                                {authorInitials(authorName)}
                            </div>
                            <div className="min-w-0">
                                <p className="truncate text-sm font-semibold text-foreground">{authorName}</p>
                                <p className="text-xs text-muted-foreground">LinkedIn Post · {formatSlot(post.slot, timeZone)}</p>
                            </div>
                        </div>
                        <p className="whitespace-pre-wrap text-sm leading-relaxed text-foreground">{editable ? text : post.text}</p>
                        {post.image_url && (
                            <img
                                src={post.image_url}
                                alt="Illustration for this post"
                                loading="lazy"
                                className="mt-3 max-h-96 w-full max-w-[460px] rounded-lg border object-cover"
                            />
                        )}
                        <div className="mt-4 flex items-center gap-6 border-t pt-2.5 text-xs font-medium text-muted-foreground">
                            <span className="inline-flex items-center gap-1.5"><ThumbsUp className="h-3.5 w-3.5" aria-hidden /> Like</span>
                            <span className="inline-flex items-center gap-1.5"><MessageSquare className="h-3.5 w-3.5" aria-hidden /> Comment</span>
                            <span className="inline-flex items-center gap-1.5"><Share2 className="h-3.5 w-3.5" aria-hidden /> Repost</span>
                        </div>
                    </div>
                )}

                {editable && mode === "edit" && post.image_url && (
                    <div className="overflow-hidden rounded-lg border bg-muted/20 p-2">
                        <img
                            src={post.image_url}
                            alt="Illustration for this post"
                            loading="lazy"
                            className="max-h-80 w-auto max-w-full rounded-md"
                        />
                    </div>
                )}

                {editable && (
                    <div className="space-y-3 rounded-lg border bg-muted/25 p-3">
                        <div className="flex flex-col gap-2 sm:flex-row">
                            <Input
                                aria-label="Feedback for Regenerate"
                                placeholder="Feedback for Regenerate (e.g. shorter, stronger hook, add concrete story)"
                                value={feedback}
                                onChange={(e) => setFeedback(e.target.value)}
                                className="bg-background"
                            />
                            <Button variant="outline" disabled={!!busy} onClick={() => run("regenerate", { feedback })} className="shrink-0">
                                <RefreshCw className={cn("h-3.5 w-3.5", busy === "regenerate" && "animate-spin")} aria-hidden />
                                {busy === "regenerate" ? "Writing…" : "Regenerate"}
                            </Button>
                        </div>

                        <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto sm:flex-wrap sm:items-center">
                                {post.status === "approved" ? (
                                    <Button disabled={!!busy} onClick={() => run("save")}>
                                        {busy === "save" ? "Saving…" : "Save changes"}
                                    </Button>
                                ) : (
                                    <>
                                        <Button disabled={!!busy || !!placeholder || tooLong} onClick={() => run("approve")}>
                                            {busy === "approve" ? "Approving…" : "Approve"}
                                        </Button>
                                        <Button variant="outline" disabled={!!busy} onClick={() => run("save")}>
                                            {busy === "save" ? "Saving…" : "Save edit"}
                                        </Button>
                                    </>
                                )}
                                <Button variant="outline" disabled={!!busy} onClick={() => run(post.has_image ? "image_remove" : "image")}>
                                    {post.has_image ? <Trash2 className="h-3.5 w-3.5" aria-hidden /> : <ImagePlus className="h-3.5 w-3.5" aria-hidden />}
                                    {busy === "image" ? "Drawing…" : post.has_image ? "Remove image" : "Add image"}
                                </Button>
                                {post.has_image && (
                                    <Button variant="outline" disabled={!!busy} onClick={() => run("image")}>
                                        <Sparkles className="h-3.5 w-3.5" aria-hidden />
                                        {busy === "image" ? "Drawing…" : "New image"}
                                    </Button>
                                )}
                            </div>

                            <div className="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto sm:flex-wrap sm:items-center">
                                <ConfirmButton
                                    variant="outline"
                                    disabled={!!busy}
                                    title="Skip this slot?"
                                    description="It won't be posted. You can still write a draft for another slot."
                                    confirmLabel="Skip"
                                    onConfirm={() => run("skip")}
                                >
                                    Skip
                                </ConfirmButton>
                                <ConfirmButton
                                    variant="destructive"
                                    disabled={!!busy || !!placeholder || tooLong}
                                    title="Post to LinkedIn now?"
                                    description="It goes live on your profile immediately, with the text as it is in the box."
                                    confirmLabel="Post now"
                                    onConfirm={() => run("post_now")}
                                >
                                    <Send className="h-3.5 w-3.5" aria-hidden />
                                    {busy === "post_now" ? "Posting…" : "Post now"}
                                </ConfirmButton>
                            </div>
                        </div>
                    </div>
                )}

                {post.status === "published" && post.linkedin_url && (
                    <div>
                        <Button asChild size="sm" variant="outline">
                            <a href={post.linkedin_url} target="_blank" rel="noreferrer">
                                View on LinkedIn <ExternalLink className="h-3.5 w-3.5" aria-hidden />
                            </a>
                        </Button>
                    </div>
                )}

                {post.text && (
                    <div className="space-y-2.5 border-t border-dashed pt-4">
                        {post.x_text || xText ? (
                            <>
                                <div className="flex items-center justify-between">
                                    <label htmlFor={`x-${post.id}`} className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                                        X (Twitter) adaptation
                                    </label>
                                    <span className={cn("text-xs tabular-nums text-muted-foreground", xText.length > 280 && "font-semibold text-destructive")}>
                                        {xText.length} / 280
                                    </span>
                                </div>
                                <Textarea id={`x-${post.id}`} rows={3} value={xText} onChange={(e) => setXText(e.target.value)} className="bg-background text-sm" />
                                <div className="flex flex-wrap items-center gap-2">
                                    <Button asChild size="sm">
                                        <a href={`https://x.com/intent/tweet?text=${encodeURIComponent(xText)}`} target="_blank" rel="noreferrer">
                                            Share on X <ExternalLink className="h-3.5 w-3.5" aria-hidden />
                                        </a>
                                    </Button>
                                    <Button size="sm" variant="outline" disabled={!!busy} onClick={() => run("save_x", { x_text: xText })}>
                                        Save X text
                                    </Button>
                                    <Button size="sm" variant="outline" disabled={!!busy} onClick={() => run("x")}>
                                        {busy === "x" ? "Writing…" : "Rewrite for X"}
                                    </Button>
                                </div>
                            </>
                        ) : (
                            <Button size="sm" variant="outline" disabled={!!busy} onClick={() => run("x")}>
                                <Sparkles className="h-3.5 w-3.5" aria-hidden />
                                {busy === "x" ? "Writing…" : "Make X version"}
                            </Button>
                        )}
                    </div>
                )}

                {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
            </div>
        </article>
    )
}
