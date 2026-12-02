import { useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import Notice from "@/components/Notice"
import { Button } from "@/components/ui/button"
import { Field, Input } from "@/components/ui/input"
import { api, errorMessage, type Me } from "@/lib/api"

export default function SlackForm({ me }: { me: Me }) {
    const qc = useQueryClient()
    const [botToken, setBotToken] = useState("")
    const [signingSecret, setSigningSecret] = useState("")
    const [slackUserId, setSlackUserId] = useState(me.slack_user_id ?? "")
    const [msg, setMsg] = useState<{ tone: "ok" | "error"; text: string } | null>(null)

    const save = useMutation({
        mutationFn: async () => (await api.put<Me>("/account/slack", {
            bot_token: botToken.trim() || null,
            signing_secret: signingSecret.trim() || null,
            slack_user_id: slackUserId.trim(),
        })).data,
        onSuccess: (updated) => {
            setBotToken("")
            setSigningSecret("")
            setSlackUserId(updated.slack_user_id ?? "")
            qc.setQueryData(["me"], updated)
            setMsg({ tone: "ok", text: "Slack settings saved. Tokens are stored encrypted and never shown again." })
        },
        onError: (e) => setMsg({ tone: "error", text: errorMessage(e) }),
    })

    const remove = useMutation({
        mutationFn: () => api.delete("/account/slack"),
        onSuccess: () => {
            setBotToken("")
            setSigningSecret("")
            setSlackUserId("")
            qc.invalidateQueries({ queryKey: ["me"] })
            setMsg({ tone: "ok", text: "Slack disconnected." })
        },
        onError: (e) => setMsg({ tone: "error", text: errorMessage(e) }),
    })

    const canSubmit = slackUserId.trim().length >= 7 && (me.slack_connected || (botToken.trim().length >= 20 && signingSecret.trim().length >= 16))

    return (
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
            <p className="text-sm text-muted-foreground">
                Receive drafts in Slack DM, click Approve / Regenerate / Skip, or message Quillwork directly to save ideas,{" "}
                <code className="font-mono text-xs">draft &lt;idea&gt;</code>, or reply in a draft thread to rewrite it.
            </p>
            {me.slack_connected && (
                <div className="space-y-2 rounded-md border bg-muted/30 p-3 text-sm">
                    <p>
                        Connected as <b className="font-mono">{me.slack_user_id}</b> · Bot token{" "}
                        <b className="font-mono">…{me.slack_token_hint}</b> · Signing secret{" "}
                        <b className="font-mono">…{me.slack_secret_hint}</b>
                    </p>
                    {me.slack_actions_url && (
                        <Field id="slack-actions-url" label="Interactivity Request URL">
                            <Input id="slack-actions-url" readOnly value={me.slack_actions_url} onFocus={(e) => e.currentTarget.select()} className="font-mono text-xs" />
                        </Field>
                    )}
                    {me.slack_events_url && (
                        <Field id="slack-events-url" label="Event Subscriptions Request URL">
                            <Input id="slack-events-url" readOnly value={me.slack_events_url} onFocus={(e) => e.currentTarget.select()} className="font-mono text-xs" />
                        </Field>
                    )}
                </div>
            )}
            <Field id="slack-bot-token" label={me.slack_connected ? "Replace Bot User OAuth Token" : "Bot User OAuth Token"} hint="Starts with xoxb-">
                <Input id="slack-bot-token" type="password" autoComplete="off" spellCheck={false} placeholder="xoxb-…"
                    value={botToken} onChange={(e) => setBotToken(e.target.value)} required={!me.slack_connected} />
            </Field>
            <Field id="slack-signing-secret" label={me.slack_connected ? "Replace Signing Secret" : "Signing Secret"}>
                <Input id="slack-signing-secret" type="password" autoComplete="off" spellCheck={false} placeholder="Slack app signing secret"
                    value={signingSecret} onChange={(e) => setSigningSecret(e.target.value)} required={!me.slack_connected} />
            </Field>
            <Field id="slack-user-id" label="Your Slack Member ID" hint="Slack profile -> More -> Copy member ID">
                <Input id="slack-user-id" autoComplete="off" spellCheck={false} placeholder="U0123ABCD"
                    value={slackUserId} onChange={(e) => setSlackUserId(e.target.value)} required />
            </Field>
            <div className="flex flex-wrap gap-2">
                <Button type="submit" disabled={save.isPending || !canSubmit}>{save.isPending ? "Saving…" : "Save Slack settings"}</Button>
                {me.slack_connected && <Button type="button" variant="outline" disabled={remove.isPending} onClick={() => remove.mutate()}>Disconnect Slack</Button>}
            </div>
            {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
        </form>
    )
}
