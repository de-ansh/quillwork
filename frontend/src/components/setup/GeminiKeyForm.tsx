import { useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import Notice from "@/components/Notice"
import { Button } from "@/components/ui/button"
import { Field, Input } from "@/components/ui/input"
import { api, errorMessage, type Me } from "@/lib/api"

export default function GeminiKeyForm({ me, onSaved }: { me: Me; onSaved?: () => void }) {
    const qc = useQueryClient()
    const [key, setKey] = useState("")
    const [msg, setMsg] = useState<{ tone: "ok" | "error"; text: string } | null>(null)
    const done = (text: string) => { setKey(""); setMsg({ tone: "ok", text }); qc.invalidateQueries({ queryKey: ["me"] }); onSaved?.() }
    const save = useMutation({
        mutationFn: () => api.put("/account/gemini-key", { key: key.trim() }),
        onSuccess: () => done("Key saved. It is stored encrypted and never shown again."),
        onError: (e) => setMsg({ tone: "error", text: errorMessage(e) }),
    })
    const remove = useMutation({
        mutationFn: () => api.delete("/account/gemini-key"),
        onSuccess: () => done(me.has_shared_gemini_key ? "Key removed. Falling back to the shared server key." : "Key removed. Drafting stops until you add one."),
        onError: (e) => setMsg({ tone: "error", text: errorMessage(e) }),
    })
    return (
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
            <p className="text-sm text-muted-foreground">
                Quillwork writes with your own Google Gemini key, so you control the cost. Create one free at{" "}
                <a className="underline" href="https://aistudio.google.com/apikey" target="_blank" rel="noreferrer">aistudio.google.com/apikey</a>.
            </p>
            {me.has_gemini_key && <p className="text-sm">Current key ends in <b className="font-mono">…{me.gemini_key_hint}</b>.</p>}
            {!me.has_gemini_key && me.has_shared_gemini_key && (
                <p className="text-sm text-muted-foreground">Using the shared server Gemini key. Add your own key below if you want to override it.</p>
            )}
            <Field id="gemini-key" label={me.has_gemini_key ? "Replace key" : "Gemini API key"}>
                <Input id="gemini-key" type="password" autoComplete="off" spellCheck={false} placeholder="AIza…"
                    value={key} onChange={(e) => setKey(e.target.value)} minLength={20} required />
            </Field>
            <div className="flex flex-wrap gap-2">
                <Button type="submit" disabled={save.isPending || key.trim().length < 20}>{save.isPending ? "Saving…" : "Save key"}</Button>
                {me.has_gemini_key && <Button type="button" variant="outline" disabled={remove.isPending} onClick={() => remove.mutate()}>Remove key</Button>}
            </div>
            {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
        </form>
    )
}
