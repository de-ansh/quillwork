import { Navigate, useSearchParams } from "react-router-dom"
import Logo from "@/components/Logo"
import Notice from "@/components/Notice"
import { Button } from "@/components/ui/button"
import { signInUrl } from "@/lib/api"
import { useMe } from "@/lib/queries"

export default function SignIn() {
    const [params] = useSearchParams()
    const next = params.get("next") || "/"
    const error = params.get("error")
    const { data: me } = useMe()
    if (me) return <Navigate to={next} replace />
    return (
        <main className="flex min-h-screen items-center justify-center p-4">
            <div className="w-full max-w-sm space-y-6 rounded-xl border bg-card p-6">
                <div className="flex items-center gap-3">
                    <Logo />
                    <div>
                        <h1 className="text-xl font-semibold tracking-tight">Sign in to Quillwork</h1>
                        <p className="text-sm text-muted-foreground">Your ideas, written in your voice, posted on your schedule.</p>
                    </div>
                </div>
                {error && <Notice tone="error">{error}</Notice>}
                <div className="space-y-2">
                    <Button asChild className="w-full"><a href={signInUrl("linkedin", next)}>Continue with LinkedIn</a></Button>
                    <Button asChild variant="outline" className="w-full"><a href={signInUrl("google", next)}>Continue with Google</a></Button>
                </div>
                <p className="text-xs text-muted-foreground">
                    LinkedIn also connects posting. Quillwork never posts anything you haven't approved.{" "}
                    <a className="underline" href="https://de-ansh.github.io/quillwork/privacy.html">Privacy</a>
                </p>
            </div>
        </main>
    )
}
