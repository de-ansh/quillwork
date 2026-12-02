import { useState } from "react"
import { ExternalLink } from "lucide-react"
import ConfirmButton from "@/components/ConfirmButton"
import Notice from "@/components/Notice"
import StatusChip from "@/components/StatusChip"
import { Button } from "@/components/ui/button"
import { Input, Textarea } from "@/components/ui/input"
import { errorMessage, formatSlot, PLACEHOLDER, type Post, type PostAction } from "@/lib/api"
import { usePostAction } from "@/lib/queries"
import { cn } from "@/lib/utils"

const MAX = 3000

/** One post. Parents key it by id and text, so a server-side change (regenerate) resets the local edits. */
export default function PostCard({ post, timeZone }: { post: Post; timeZone: string }) {
    const [text, setText] = useState(post.text ?? "")
    const [feedback, setFeedback] = useState("")
    const [xText, setXText] = useState(post.x_text ?? "")
    const [msg, setMsg] = useState<{ tone: "ok" | "error"; text: string } | null>(null)
    const action = usePostAction(post.id)
    const editable = ["draft", "approved", "failed"].includes(post.status)
    const placeholder = text.match(PLACEHOLDER)?.[0]
    const tooLong = text.length > MAX
    const busy = action.isPending ? action.variables?.action : undefined

    const run = (a: PostAction, extra: { feedback?: string; x_text?: string } = {}) => {
        setMsg(null)
        action.mutate({ action: a, ...(editable ? { text } : {}), ...extra }, {
            onSuccess: (r) => {
                setMsg({ tone: r.post.status === "failed" ? "error" : "ok", text: r.message })
                if (a === "regenerate") setFeedback("")
                if (a === "x") setXText(r.post.x_text ?? "")
            },
            onError: (e) => setMsg({ tone: "error", text: errorMessage(e) }),
        })
    }

    return (
        <article id={`post-${post.id}`} className="scroll-mt-4 space-y-3 rounded-xl border bg-card p-4">
            <header className="flex flex-wrap items-center gap-2">
                <span className="font-semibold">{formatSlot(post.slot, timeZone)}</span>
                <StatusChip status={post.status} />
                {(post.idea || post.topic) && <span className="truncate text-sm text-muted-foreground">{post.idea ? `Idea: ${post.idea}` : `Topic: ${post.topic}`}</span>}
            </header>
            {post.error && <Notice tone="error">{post.error}</Notice>}

            {editable ? (
                <div className="space-y-1">
                    <Textarea aria-label="Post text" rows={Math.min(18, Math.max(6, text.split("\n").length + 1))} value={text} onChange={(e) => setText(e.target.value)} />
                    <div className="flex flex-wrap items-center gap-x-3 text-xs">
                        {placeholder && <span className="text-gold">Fill in {placeholder} before approving.</span>}
                        <span className={cn("ml-auto tabular-nums text-muted-foreground", text.length > MAX && "font-semibold text-destructive")}>{text.length} / {MAX}</span>
                    </div>
                </div>
            ) : (
                <p className="whitespace-pre-wrap text-sm leading-relaxed">{post.text}</p>
            )}

            {post.image_url && <img src={post.image_url} alt="Illustration for this post" loading="lazy" className="max-w-[min(100%,420px)] rounded-lg border" />}

            {editable && (
                <>
                    <Input aria-label="Feedback for Regenerate" placeholder="Feedback for Regenerate, e.g. shorter, more personal, add a story"
                        value={feedback} onChange={(e) => setFeedback(e.target.value)} />
                    <div className="flex flex-wrap gap-2">
                        {post.status === "approved"
                            ? <Button disabled={!!busy} onClick={() => run("save")}>{busy === "save" ? "Saving…" : "Save"}</Button>
                            : <>
                                <Button disabled={!!busy || !!placeholder || tooLong} onClick={() => run("approve")}>{busy === "approve" ? "Approving…" : "Approve"}</Button>
                                <Button variant="outline" disabled={!!busy} onClick={() => run("save")}>Save edit</Button>
                            </>}
                        <Button variant="outline" disabled={!!busy} onClick={() => run("regenerate", { feedback })}>{busy === "regenerate" ? "Writing…" : "Regenerate"}</Button>
                        <Button variant="outline" disabled={!!busy} onClick={() => run(post.has_image ? "image_remove" : "image")}>
                            {busy === "image" ? "Drawing…" : post.has_image ? "Remove image" : "Add image"}
                        </Button>
                        {post.has_image && <Button variant="outline" disabled={!!busy} onClick={() => run("image")}>{busy === "image" ? "Drawing…" : "New image"}</Button>}
                        <ConfirmButton variant="outline" disabled={!!busy} title="Skip this slot?" description="It won't be posted. You can still write a draft for another slot."
                            confirmLabel="Skip" onConfirm={() => run("skip")}>Skip</ConfirmButton>
                        <ConfirmButton variant="destructive" disabled={!!busy || !!placeholder || tooLong} title="Post to LinkedIn now?"
                            description="It goes live on your profile immediately, with the text as it is in the box." confirmLabel="Post now" onConfirm={() => run("post_now")}>
                            {busy === "post_now" ? "Posting…" : "Post now"}
                        </ConfirmButton>
                    </div>
                </>
            )}

            {post.status === "published" && post.linkedin_url && (
                <a className="inline-flex items-center gap-1 text-sm underline" href={post.linkedin_url} target="_blank" rel="noreferrer">
                    View on LinkedIn <ExternalLink className="h-3.5 w-3.5" aria-hidden />
                </a>
            )}

            {post.text && (
                <div className="space-y-2 border-t border-dashed pt-3">
                    {post.x_text || xText ? (
                        <>
                            <label htmlFor={`x-${post.id}`} className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">X version</label>
                            <Textarea id={`x-${post.id}`} rows={3} value={xText} onChange={(e) => setXText(e.target.value)} />
                            <div className="flex flex-wrap items-center gap-2">
                                <Button asChild size="sm"><a href={`https://x.com/intent/tweet?text=${encodeURIComponent(xText)}`} target="_blank" rel="noreferrer">Share on X</a></Button>
                                <Button size="sm" variant="outline" disabled={!!busy} onClick={() => run("save_x", { x_text: xText })}>Save X text</Button>
                                <Button size="sm" variant="outline" disabled={!!busy} onClick={() => run("x")}>{busy === "x" ? "Writing…" : "Rewrite for X"}</Button>
                                <span className={cn("ml-auto text-xs tabular-nums text-muted-foreground", xText.length > 280 && "font-semibold text-destructive")}>{xText.length} / 280</span>
                            </div>
                        </>
                    ) : (
                        <Button size="sm" variant="outline" disabled={!!busy} onClick={() => run("x")}>{busy === "x" ? "Writing…" : "Make X version"}</Button>
                    )}
                </div>
            )}
            {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
        </article>
    )
}
