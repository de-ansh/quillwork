import { Button } from "@/components/ui/button"
import { signInUrl, type Me } from "@/lib/api"

/** Whole days until the LinkedIn token expires (outside render: reading the clock isn't pure). */
function daysLeft(iso: string | null): number | null {
    return iso ? Math.floor((new Date(iso).getTime() - Date.now()) / 86_400_000) : null
}

/** Connecting is a LinkedIn sign-in: it also links the account, so posting works from then on. */
export default function LinkedInConnect({ me, next }: { me: Me; next: string }) {
    const days = daysLeft(me.linkedin_expires_at)
    return (
        <div className="space-y-3">
            {me.linkedin_connected ? (
                <p className="text-sm">
                    Connected as <b>{me.linkedin_name}</b>.
                    <span className="text-muted-foreground"> LinkedIn asks you to reconnect every 60 days{days !== null && `: ${days} days left`}.</span>
                </p>
            ) : (
                <p className="text-sm text-muted-foreground">
                    {me.linkedin_name ? "Your LinkedIn connection has expired." : "Quillwork posts to your LinkedIn profile only after you approve each post."}
                </p>
            )}
            <Button asChild variant={me.linkedin_connected ? "outline" : "default"}>
                <a href={signInUrl("linkedin", next)}>{me.linkedin_connected ? "Reconnect LinkedIn" : "Connect LinkedIn"}</a>
            </Button>
        </div>
    )
}
