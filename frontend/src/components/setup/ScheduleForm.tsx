import { useMemo, useState } from "react"
import Notice from "@/components/Notice"
import { Button } from "@/components/ui/button"
import { Field, Input } from "@/components/ui/input"
import { DAYS, errorMessage, type Me, type Profile } from "@/lib/api"
import { useSaveProfile, useUpdateAccount } from "@/lib/queries"
import { cn } from "@/lib/utils"

const browserZone = Intl.DateTimeFormat().resolvedOptions().timeZone

/** When to post, in the user's own time zone. New accounts start on UTC, so the browser's zone is offered first. */
export default function ScheduleForm({ me, profile, onSaved, submitLabel = "Save schedule" }: { me: Me; profile: Profile; onSaved?: () => void; submitLabel?: string }) {
    const zones = useMemo(() => Intl.supportedValuesOf("timeZone"), [])
    const [days, setDays] = useState<string[]>(profile.days)
    const [times, setTimes] = useState(profile.times.join(", "))
    const [ahead, setAhead] = useState(profile.draft_hours_ahead)
    const [autoSuggest, setAutoSuggest] = useState(profile.auto_suggest_ideas)
    const [zone, setZone] = useState(me.timezone === "UTC" && !profile.days.length ? browserZone : me.timezone)
    const [msg, setMsg] = useState<{ tone: "ok" | "error"; text: string } | null>(null)
    const saveProfile = useSaveProfile()
    const saveAccount = useUpdateAccount()
    const busy = saveProfile.isPending || saveAccount.isPending
    const toggle = (d: string) => setDays(days.includes(d) ? days.filter((x) => x !== d) : [...days, d])
    const submit = async (e: React.FormEvent) => {
        e.preventDefault()
        try {
            await saveAccount.mutateAsync({ timezone: zone })
            await saveProfile.mutateAsync({ ...profile, days, times: times.split(",").map((t) => t.trim()).filter(Boolean), draft_hours_ahead: ahead, auto_suggest_ideas: autoSuggest })
            setMsg({ tone: "ok", text: "Schedule saved" })
            onSaved?.()
        } catch (err) {
            setMsg({ tone: "error", text: errorMessage(err) })
        }
    }
    return (
        <form className="space-y-4" onSubmit={submit}>
            <fieldset className="space-y-1.5">
                <legend className="text-sm font-medium">Posting days</legend>
                <div className="flex flex-wrap gap-2">
                    {DAYS.map((d) => (
                        <button key={d} type="button" aria-pressed={days.includes(d)} onClick={() => toggle(d)}
                            className={cn("rounded-full border px-4 py-1.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                                days.includes(d) ? "border-primary bg-primary text-primary-foreground" : "hover:bg-accent")}>{d}</button>
                    ))}
                </div>
            </fieldset>
            <div className="grid gap-4 sm:grid-cols-2">
                <Field id="times" label="Times" hint="24h, comma separated">
                    <Input id="times" value={times} onChange={(e) => setTimes(e.target.value)} placeholder="09:00, 18:00" required />
                </Field>
                <Field id="ahead" label="Draft ahead" hint="hours before each slot">
                    <Input id="ahead" type="number" min={1} max={168} value={ahead} onChange={(e) => setAhead(Number(e.target.value))} required />
                </Field>
            </div>
            <Field id="zone" label="Time zone" hint={zone === browserZone ? "this device's zone" : undefined}>
                <select id="zone" value={zone} onChange={(e) => setZone(e.target.value)}
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                    {zones.map((z) => <option key={z} value={z}>{z}</option>)}
                </select>
            </Field>
            <label className="flex items-start gap-2.5 rounded-lg border bg-background p-3 text-sm">
                <input
                    type="checkbox"
                    checked={autoSuggest}
                    onChange={(e) => setAutoSuggest(e.target.checked)}
                    className="mt-0.5 h-4 w-4 rounded border-input accent-primary"
                />
                <span className="space-y-0.5">
                    <span className="block font-medium text-foreground">Auto-replenish idea queue</span>
                    <span className="block text-xs text-muted-foreground">
                        When your idea queue is empty, automatically ask Gemini for 5 new post ideas from your profile and topics.
                    </span>
                </span>
            </label>
            <Button type="submit" disabled={busy || days.length === 0}>{busy ? "Saving…" : submitLabel}</Button>
            {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
        </form>
    )
}
