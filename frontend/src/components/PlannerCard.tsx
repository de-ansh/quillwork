import Notice from "@/components/Notice"
import StatusChip from "@/components/StatusChip"
import { Button } from "@/components/ui/button"
import { errorMessage, PLACEHOLDER, type Post } from "@/lib/api"
import { usePostAction } from "@/lib/queries"

/** A post in the week grid: enough to judge it, approve it, or open it for editing. */
export default function PlannerCard({ post, time, label, onOpen }: { post: Post; time: string; label: string; onOpen: () => void }) {
    const action = usePostAction(post.id)
    const placeholder = post.text?.match(PLACEHOLDER)?.[0]
    return (
        <article className="overflow-hidden rounded-lg border bg-background shadow-subtle">
            <div className="space-y-2 p-2.5">
                <div className="flex flex-wrap items-center justify-between gap-1">
                    <StatusChip status={post.status} />
                    <span className="font-semibold tabular-nums">{time}</span>
                </div>
                <p className="line-clamp-5 whitespace-pre-line break-words leading-relaxed">{post.text || label}</p>
                {placeholder && <p className="break-words font-medium text-gold">Fill in {placeholder}</p>}
            </div>
            {post.image_url && <img src={post.image_url} alt="" loading="lazy" className="aspect-[4/3] w-full object-cover" />}
            <div className="space-y-1.5 p-2.5">
                <Button size="sm" variant="outline" className="w-full" onClick={onOpen} aria-label={`Open post at ${time}`}>
                    {post.status === "published" ? "View" : "Edit"}
                </Button>
                {post.status === "draft" && (
                    <Button size="sm" className="w-full" disabled={action.isPending || !!placeholder} onClick={() => action.mutate({ action: "approve" })}>
                        {action.isPending ? "Approving…" : "Approve"}
                    </Button>
                )}
                {action.isError && <Notice tone="error">{errorMessage(action.error)}</Notice>}
            </div>
        </article>
    )
}
